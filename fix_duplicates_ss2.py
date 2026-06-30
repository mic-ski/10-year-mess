#!/usr/bin/env python3
"""
fix_duplicates_ss2.py — Remove (n)-suffixed duplicates from SCREENSHOTS year folders.

Scans Z:\\ARCHIWUM_IPHONE_SCREENSHOTS\\<YYYY>\\ subfolders and moves any file
of the form  base(n).ext  where  base.ext  also exists in the same folder to
Z:\\ARCHIWUM_IPHONE_SCREENSHOTS\\DUPLICATES\\ with a (n) suffix.

Both files have proper Screenshot metadata and the same base timestamp name.
The (n) copy landed there because a same-timestamp file already existed when
the sorter ran — it is a true duplicate.

Usage:
    python fix_duplicates_ss2.py              # dry run — preview, no changes
    python fix_duplicates_ss2.py --execute    # actually move files
"""

import re
import sys
import shutil
import argparse
from pathlib import Path

SCREENSHOTS_DIR = Path(r"Z:\ARCHIWUM_IPHONE_SCREENSHOTS")

_NUMBERED = re.compile(r'^(.*)\((\d+)\)(\.[^.]+)$')

SKIP_DIRS = {'DUPLICATES', 'NO_COMMENT'}


def numbered_path(parent: Path, stem: str, ext: str) -> Path:
    n = 1
    while True:
        candidate = parent / f"{stem}({n}){ext}"
        if not candidate.exists():
            return candidate
        n += 1


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--execute', action='store_true',
                    help='Actually move files (default: dry run)')
    ap.add_argument('--screenshots-dir', type=Path, default=SCREENSHOTS_DIR,
                    metavar='DIR',
                    help=f'Screenshots root dir (default: {SCREENSHOTS_DIR})')
    args = ap.parse_args()

    dry_run = not args.execute
    root    = args.screenshots_dir
    dup_dir = root / 'DUPLICATES'

    sep = '─' * 65
    print(sep)
    print('  fix_duplicates_ss2.py — Move (n) duplicates to DUPLICATES')
    print(sep)
    print(f'  Root    : {root}')
    print(f'  Move to : {dup_dir}')
    if dry_run:
        print('  *** DRY RUN — use --execute to apply changes ***')
    print(sep)

    if not root.exists():
        sys.exit(f'\nERROR: directory not found: {root}')

    to_move: list[tuple[Path, Path]] = []  # (src, dst)

    for year_dir in sorted(root.iterdir()):
        if not year_dir.is_dir() or year_dir.name.upper() in SKIP_DIRS:
            continue
        for f in sorted(year_dir.rglob('*')):
            if not f.is_file():
                continue
            m = _NUMBERED.match(f.name)
            if not m:
                continue
            base_stem, _n, ext = m.group(1), m.group(2), m.group(3)
            bare = f.parent / f"{base_stem}{ext}"
            if bare.exists():
                size_diff = abs(f.stat().st_size - bare.stat().st_size)
                if size_diff > 2048:
                    print(f'  SKIP (size diff {size_diff} B > 2 kB)  {f.name}')
                    continue
                dst = numbered_path(dup_dir, base_stem, ext)
                to_move.append((f, dst))

    print(f'\n  Found {len(to_move)} duplicate(s)\n')

    if not to_move:
        print('  Nothing to move.')
        print(sep)
        return

    moved  = 0
    errors = 0

    for src, dst in to_move:
        rel   = src.relative_to(root)
        label = 'DRY RUN' if dry_run else 'MOVE   '
        print(f'  {label}  {str(rel):<50}  →  DUPLICATES/{dst.name}')
        if not dry_run:
            try:
                dup_dir.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))
                moved += 1
            except Exception as exc:
                print(f'  ERROR   {src.name}: {exc}')
                errors += 1
        else:
            moved += 1

    print()
    print(sep)
    print(f'  {"Would move" if dry_run else "Moved"}  : {moved}')
    if errors:
        print(f'  Errors   : {errors}')
    print(sep)
    if dry_run and moved > 0:
        print('  *** DRY RUN — use --execute to apply changes ***')
        print(sep)


if __name__ == '__main__':
    main()
