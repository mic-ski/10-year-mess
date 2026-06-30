#!/usr/bin/env python3
"""
fix_duplicates.py — Fix bare-named files in DUPLICATES folders.

Files in a DUPLICATES folder that have no (n) suffix get one added:

  Alone (single duplicate):
      2025-04-18 22-02-48.jpg  →  2025-04-18 22-02-48(1).jpg

  With existing numbered siblings:
      2025-04-18 22-02-48.jpg       ← bare, gets fixed
      2025-04-18 22-02-48(1).jpg    ← already ok, left alone
      2025-04-18 22-02-48(2).jpg    ← already ok, left alone
      →  bare file becomes  2025-04-18 22-02-48(3).jpg

Usage:
    python fix_duplicates.py              # dry run — preview only, no changes
    python fix_duplicates.py --execute    # actually rename
"""

import re
import sys
import argparse
from pathlib import Path
from collections import defaultdict

# ── Folders to scan ────────────────────────────────────────────────────────────

DUPLICATES_DIRS = [
    Path(r"Z:\ARCHIWUM_IPHONE_PHOTOS\DUPLICATES"),
    Path(r"Z:\ARCHIWUM_IPHONE_OTHER\DUPLICATES"),
    Path(r"Z:\ARCHIWUM_IPHONE_VIDEOS\DUPLICATES"),
    Path(r"Z:\ARCHIWUM_IPHONE_SCREENSHOTS\DUPLICATES"),
]

# ── Helpers ────────────────────────────────────────────────────────────────────

# Matches filenames like  photo(2).jpg  — captures stem, number, extension
_NUMBERED = re.compile(r'^(.*)\((\d+)\)(\.[^.]+)$')


def parse_name(filename: str) -> tuple[str, int | None, str]:
    """
    Split a filename into (base_stem, number, ext).
    '2025-04-18 22-02-48(2).jpg'  →  ('2025-04-18 22-02-48', 2, '.jpg')
    '2025-04-18 22-02-48.jpg'     →  ('2025-04-18 22-02-48', None, '.jpg')
    """
    m = _NUMBERED.match(filename)
    if m:
        return m.group(1), int(m.group(2)), m.group(3)
    p = Path(filename)
    return p.stem, None, p.suffix.lower()


# ── Per-directory processing ───────────────────────────────────────────────────

def fix_dir(dup_dir: Path, dry_run: bool) -> tuple[int, int]:
    """
    Scan one DUPLICATES directory and fix bare-named files.
    Returns (files_renamed, files_already_ok).
    """
    if not dup_dir.exists():
        print(f"  SKIP  (directory not found): {dup_dir}")
        return 0, 0

    # Group by (base_stem, ext) — each group is one logical file name
    groups: dict[tuple, list[tuple[int | None, Path]]] = defaultdict(list)
    for f in sorted(dup_dir.iterdir()):
        if not f.is_file():
            continue
        base, num, ext = parse_name(f.name)
        groups[(base, ext)].append((num, f))

    renamed    = 0
    already_ok = 0

    for (base, ext), members in sorted(groups.items()):
        bare     = [(n, p) for n, p in members if n is None]
        numbered = [(n, p) for n, p in members if n is not None]

        if not bare:
            # All members already have (n) — nothing to do
            already_ok += len(members)
            continue

        _, bare_path = bare[0]

        # Determine next available number
        next_n = (max(n for n, _ in numbered) + 1) if numbered else 1

        new_name = f"{base}({next_n}){ext}"
        new_path = dup_dir / new_name

        if new_path.exists():
            # Shouldn't happen if grouped correctly, but guard anyway
            print(f"  WARN  target already exists, skipping: {new_name}")
            continue

        label = 'DRY RUN' if dry_run else 'RENAME '
        print(f"  {label}  {bare_path.name:<55}  →  {new_name}")

        if not dry_run:
            bare_path.rename(new_path)

        renamed += 1

    return renamed, already_ok


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--execute', action='store_true',
                    help='Actually rename files (default: dry run)')
    ap.add_argument('dirs', nargs='*', type=Path,
                    help='DUPLICATES dirs to process (default: all four known dirs)')
    args = ap.parse_args()

    dry_run = not args.execute
    dirs    = args.dirs if args.dirs else DUPLICATES_DIRS

    sep = '─' * 65
    print(sep)
    print('  fix_duplicates.py — Add missing (n) suffix to DUPLICATES files')
    print(sep)
    if dry_run:
        print('  *** DRY RUN — use --execute to apply changes ***')
        print(sep)

    total_renamed = 0
    total_ok      = 0

    for dup_dir in dirs:
        print(f'\n{dup_dir}')
        renamed, ok = fix_dir(dup_dir, dry_run)
        total_renamed += renamed
        total_ok      += ok
        if renamed == 0 and ok == 0 and dup_dir.exists():
            print('  (empty)')
        elif renamed == 0 and dup_dir.exists():
            print('  (all files already numbered — nothing to fix)')

    print()
    print(sep)
    print(f'  Renamed    : {total_renamed}')
    print(f'  Already OK : {total_ok}')
    print(sep)
    if dry_run and total_renamed > 0:
        print('  *** DRY RUN — use --execute to apply changes ***')
        print(sep)


if __name__ == '__main__':
    main()
