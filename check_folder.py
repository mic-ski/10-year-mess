"""
check_folder.py — Summarize file counts by extension in a folder (recursively).
Useful for verifying a folder is safe to delete.

Usage:
    python check_folder.py
    python check_folder.py --folder Z:\some\other\folder
    python check_folder.py --log my_check.log
"""

import argparse
import logging
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

DEFAULT_FOLDER = Path(r"Z:\ARCHIWUM_IPHONE_BUCKET")
DEFAULT_LOG    = Path("check_folder.log")

IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".heic", ".heif", ".dng", ".raw",
    ".tiff", ".tif", ".bmp", ".gif", ".webp", ".cr2", ".nef",
}
VIDEO_EXTS = {
    ".mov", ".mp4", ".m4v", ".avi", ".mkv", ".wmv", ".3gp", ".mts",
}


def categorize(ext: str) -> str:
    e = ext.lower()
    if e in IMAGE_EXTS:
        return "Image"
    if e in VIDEO_EXTS:
        return "Video"
    return "Other"


def scan_folder(folder: Path) -> tuple[int, dict[str, int]]:
    """Return (total_files, {EXT: count}) for every file under folder."""
    ext_counts: dict[str, int] = defaultdict(int)
    total = 0
    for f in folder.rglob("*"):
        if f.is_file():
            total += 1
            ext = f.suffix.upper() if f.suffix else "(no ext)"
            ext_counts[ext] += 1
    return total, dict(ext_counts)


def build_report(folder: Path, total: int, ext_counts: dict[str, int]) -> list[str]:
    lines: list[str] = []
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    lines.append("=" * 60)
    lines.append(f"Folder check  —  {ts}")
    lines.append(f"Folder : {folder}")
    lines.append(f"Total files : {total:,}")
    lines.append("=" * 60)

    if total == 0:
        lines.append("(folder is empty or does not exist)")
        return lines

    # Group by category then sort extensions alphabetically
    groups: dict[str, dict[str, int]] = {"Image": {}, "Video": {}, "Other": {}}
    for ext, count in ext_counts.items():
        cat = categorize(ext)
        groups[cat][ext] = count

    for cat in ("Image", "Video", "Other"):
        exts = groups[cat]
        if not exts:
            continue
        cat_total = sum(exts.values())
        lines.append(f"\n[{cat}]  ({cat_total:,} files)")
        lines.append(f"  {'Extension':<14}  {'Count':>8}  {'Share':>7}")
        lines.append(f"  {'-'*14}  {'-'*8}  {'-'*7}")
        for ext in sorted(exts):
            pct = exts[ext] / total * 100
            lines.append(f"  {ext:<14}  {exts[ext]:>8,}  {pct:>6.1f}%")

    lines.append("")
    lines.append("=" * 60)
    return lines


def main():
    parser = argparse.ArgumentParser(description="Summarize files in a folder by extension.")
    parser.add_argument(
        "--folder",
        type=Path,
        default=DEFAULT_FOLDER,
        help=f"Folder to scan (default: {DEFAULT_FOLDER})",
    )
    parser.add_argument(
        "--log",
        type=Path,
        default=DEFAULT_LOG,
        help=f"Log file path (default: {DEFAULT_LOG})",
    )
    args = parser.parse_args()

    # Configure logging to file + stdout
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[
            logging.FileHandler(args.log, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    log = logging.getLogger()

    folder: Path = args.folder
    if not folder.exists():
        log.error(f"ERROR: folder does not exist: {folder}")
        sys.exit(1)

    log.info(f"Scanning {folder} …")
    total, ext_counts = scan_folder(folder)

    for line in build_report(folder, total, ext_counts):
        log.info(line)

    log.info(f"\nReport saved to: {args.log.resolve()}")


if __name__ == "__main__":
    main()
