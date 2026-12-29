#!/usr/bin/env python3
"""Patch Spotify Desktop installations on Linux."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import zipfile


SCRIPT_DIR = Path(__file__).resolve().parent.parent
PATCHES_FILE = SCRIPT_DIR / "patches" / "patches.json"


def find_spotify_paths():
    home = Path.home()
    candidates = [
        Path("/usr/share/spotify/Apps/xpui.spa"),
        Path("/opt/spotify/Apps/xpui.spa"),
        Path("/var/lib/flatpak/app/com.spotify.Client/current/active/files/share/spotify/Apps/xpui.spa"),
        home / ".local/share/flatpak/app/com.spotify.Client/current/active/files/share/spotify/Apps/xpui.spa",
        home / ".var/app/com.spotify.Client/data/spotify/Apps/xpui.spa",
        home / ".var/app/com.spotify.Client/config/spotify/Apps/xpui.spa",
        Path("/snap/spotify/current/usr/share/spotify/Apps/xpui.spa"),
    ]
    return [path for path in candidates if path.is_file()]


def backup_path(spa_path):
    return spa_path.with_name(spa_path.name + ".spotx-backup")


def restore(spa_path):
    backup = backup_path(spa_path)
    if not backup.is_file():
        raise RuntimeError("No SpotX backup found: {}".format(backup))
    shutil.copy2(backup, spa_path)
    print("Restored original Spotify files from {}".format(backup))


def python_replacement(value):
    """Translate the PowerShell/JavaScript-style $n replacement syntax."""
    if not isinstance(value, str):
        return value
    return re.sub(r"\$(\d+)", r"\\\1", value)


def patch_content(content, patches):
    changed = False
    matches = 0

    for section_name in ("free", "others", "VariousJs"):
        section = patches.get(section_name, {})
        if not isinstance(section, dict):
            continue
        for patch_name, patch in section.items():
            if not isinstance(patch, dict):
                continue
            pattern_value = patch.get("match")
            replace_value = patch.get("replace")
            if pattern_value is None or replace_value is None:
                continue

            patterns = pattern_value if isinstance(pattern_value, list) else [pattern_value]
            replacements = replace_value if isinstance(replace_value, list) else [replace_value]
            for index, pattern in enumerate(patterns):
                if not isinstance(pattern, str):
                    continue
                replacement = replacements[index] if index < len(replacements) else ""
                replacement = python_replacement(replacement)
                try:
                    content, count = re.subn(pattern, replacement, content)
                except re.error:
                    continue
                if count:
                    matches += count
                    changed = True

    if changed:
        marker = "\n/* Patched by SpotX for Linux */\n"
        if "Patched by SpotX for Linux" not in content:
            content += marker
    return content, matches


def patch_spa(spa_path, patches, dry_run=False):
    if not zipfile.is_zipfile(spa_path):
        raise RuntimeError("{} is not a valid Spotify SPA archive".format(spa_path))

    backup = backup_path(spa_path)
    entries = ("xpui.js", "xpui.css", "index.html")
    total_matches = 0
    changed_entries = []

    with zipfile.ZipFile(spa_path, "r") as source:
        available = set(source.namelist())
        replacements = {}
        for name in entries:
            if name not in available:
                continue
            data = source.read(name)
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError:
                continue
            new_content, matches = patch_content(content, patches)
            if matches:
                replacements[name] = new_content.encode("utf-8")
                total_matches += matches
                changed_entries.append(name)

    if dry_run:
        print("Dry run: {} patch(es) would match in {}".format(total_matches, spa_path))
        return
    if not replacements:
        print("No supported Spotify patches matched {}. The backup was kept unchanged.".format(spa_path))
        return

    if not backup.is_file():
        shutil.copy2(spa_path, backup)
        print("Created backup: {}".format(backup))

    fd, temp_name = tempfile.mkstemp(prefix="xpui-", suffix=".spa", dir=str(spa_path.parent))
    os.close(fd)
    temp_path = Path(temp_name)

    try:
        with zipfile.ZipFile(spa_path, "r") as source, zipfile.ZipFile(
            temp_path, "w"
        ) as destination:
            for item in source.infolist():
                data = replacements.get(item.filename, source.read(item.filename))
                destination.writestr(item, data)
        shutil.copymode(spa_path, temp_path)
        os.replace(temp_path, spa_path)
    finally:
        if temp_path.exists():
            temp_path.unlink()

    print(
        "Patched {} patch(es) in: {}".format(total_matches, ", ".join(changed_entries))
    )


def main():
    parser = argparse.ArgumentParser(
        description="Install or restore SpotX patches for Spotify on Linux"
    )
    parser.add_argument(
        "--path",
        help="Path to xpui.spa (auto-detected by default)",
    )
    parser.add_argument(
        "--restore",
        action="store_true",
        help="Restore Spotify from the SpotX backup",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report matches without modifying Spotify",
    )
    args = parser.parse_args()

    if args.path:
        spa_paths = [Path(args.path).expanduser()]
    else:
        spa_paths = find_spotify_paths()

    spa_paths = [path for path in spa_paths if path.is_file()]
    if not spa_paths:
        raise RuntimeError(
            "Spotify xpui.spa was not found. Use --path /path/to/xpui.spa "
            "or reinstall the official Spotify Desktop client."
        )

    if not PATCHES_FILE.is_file():
        raise RuntimeError("Patch configuration not found: {}".format(PATCHES_FILE))

    with PATCHES_FILE.open("r", encoding="utf-8") as handle:
        patches = json.load(handle)

    for spa_path in spa_paths:
        if args.restore:
            restore(spa_path)
        else:
            patch_spa(spa_path, patches, args.dry_run)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, json.JSONDecodeError) as error:
        print("Error: {}".format(error), file=sys.stderr)
        sys.exit(1)
