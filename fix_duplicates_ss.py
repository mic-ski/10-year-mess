#!/usr/bin/env python3
"""
fix_duplicates_ss.py — Move non-screenshot files out of SCREENSHOTS folders.

Scans Z:\\ARCHIWUM_IPHONE_SCREENSHOTS\\<YYYY>\\ subfolders and moves any image
file that does NOT contain the word "Screenshot" in its EXIF UserComment to
Z:\\ARCHIWUM_IPHONE_SCREENSHOTS\\NO_COMMENT\\ with a (n) suffix.

The NO_COMMENT folder is independent of DUPLICATES — naming only checks for
conflicts within NO_COMMENT itself.

─────────────────────────────────────────────────────────────────────────────
ROOT CAUSE (why these files ended up here)
─────────────────────────────────────────────────────────────────────────────
photo_sort.py routes files to SCREENSHOTS via is_screenshot(), which detects
the screenshot marker via XMP or EXIF UserComment. Some copies of screenshots
(e.g. shared via AirDrop or Messages) retain the XMP "Screenshot" tag but
lose the EXIF UserComment block, making them ~2 kB smaller. They pass
is_screenshot() via XMP and land in the year folder alongside the originals
with a dash/(n) suffix. They are not caught as duplicates because their MD5
differs from the full-metadata original.

This script corrects that: it checks ONLY EXIF UserComment and moves every
file that lacks "Screenshot" there to NO_COMMENT.

Usage:
    python fix_duplicates_ss.py              # dry run — preview, no changes
    python fix_duplicates_ss.py --execute    # actually move files
    python fix_duplicates_ss.py --execute --screenshots-dir "Z:\\other\\path"
"""

import re
import sys
import shutil
import argparse
from pathlib import Path

# ── Optional libraries (same as photo_sort.py) ────────────────────────────────

HAS_PIL = HAS_EXIFREAD = False

try:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    HAS_PIL = True
except ImportError:
    pass

try:
    import exifread as _exifread_mod
    HAS_EXIFREAD = True
except ImportError:
    pass

# ── Configuration ─────────────────────────────────────────────────────────────

SCREENSHOTS_DIR = Path(r"Z:\ARCHIWUM_IPHONE_SCREENSHOTS")

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.tiff', '.tif',
              '.bmp', '.gif', '.webp', '.dng'}

# ── Metadata-only screenshot check ────────────────────────────────────────────

_XMP_USER_COMMENT = re.compile(
    # Only the rdf:Alt/rdf:li structure is shown by Windows Explorer as "Comments".
    # The flat <exif:UserComment>Screenshot</exif:UserComment> form is ignored by Windows.
    r'<exif:UserComment>\s*<rdf:Alt>\s*<rdf:li[^>]*>\s*Screenshot\s*</rdf:li>',
    re.IGNORECASE | re.DOTALL,
)

def has_screenshot_metadata(path: Path) -> bool:
    """True if XMP contains <exif:UserComment>Screenshot</exif:UserComment>.

    Windows Explorer's Details > Comments reads this specific XMP element.
    Searching the whole XMP for 'screenshot' causes false positives (the word
    can appear in namespace URIs or embedded file paths)."""

    if HAS_PIL:
        try:
            with Image.open(path) as img:
                info = img.info

            xmp = info.get('xmp') or info.get('XML:com.adobe.xmp') or b''
            if isinstance(xmp, bytes):
                xmp = xmp.decode('utf-8', errors='replace')
            if _XMP_USER_COMMENT.search(xmp):
                return True
        except Exception:
            pass

    return False


# ── Naming helpers ────────────────────────────────────────────────────────────

def numbered_path(parent: Path, stem: str, ext: str) -> Path:
    """Return parent/stem(1).ext, stem(2).ext … — always numbered, never bare."""
    n = 1
    while True:
        candidate = parent / f"{stem}({n}){ext}"
        if not candidate.exists():
            return candidate
        n += 1


def bare_stem(name: str) -> str:
    """Strip a trailing (n) suffix from a stem, e.g. '2025-01-01 09-39-50(1)' → '2025-01-01 09-39-50'."""
    import re
    return re.sub(r'\(\d+\)$', '', name)


# ── Main ──────────────────────────────────────────────────────────────────────

def debug_file(path: Path) -> None:
    """Print all readable metadata for a single file so we can see what's there."""
    print(f'\n  File: {path}\n')

    if HAS_PIL:
        try:
            from PIL import Image
            with Image.open(path) as img:
                info = img.info
                exif = img.getexif()

            print('  [Pillow] img.info keys:')
            for k, v in info.items():
                snippet = repr(v)[:120] if not isinstance(v, bytes) else repr(v[:80])
                print(f'    {k!r:30s} = {snippet}')

            # Show full XMP and highlight lines that contain 'screenshot'
            xmp = info.get('xmp') or info.get('XML:com.adobe.xmp') or b''
            if isinstance(xmp, bytes):
                xmp = xmp.decode('utf-8', errors='replace')
            if xmp:
                lines = xmp.splitlines()
                print('\n  [XMP] lines containing "UserComment" (±2 context):')
                shown = set()
                for i, ln in enumerate(lines):
                    if 'usercomment' in ln.lower():
                        for j in range(max(0, i-2), min(len(lines), i+3)):
                            if j not in shown:
                                print(f'    {lines[j].strip()}')
                                shown.add(j)
                if not shown:
                    print('    (none)')
                print('\n  [XMP] lines containing "screenshot":')
                matches = [ln for ln in lines if 'screenshot' in ln.lower()]
                if matches:
                    for ln in matches:
                        print(f'    {ln.strip()}')
                else:
                    print('    (none)')

            print('\n  [Pillow] EXIF tags:')
            if exif:
                for tag_id, val in exif.items():
                    snippet = repr(val)[:120] if not isinstance(val, bytes) else repr(val[:80])
                    print(f'    tag {tag_id:6d}  = {snippet}')
            else:
                print('    (empty)')
        except Exception as e:
            print(f'    Pillow error: {e}')

    if HAS_EXIFREAD:
        try:
            with open(path, 'rb') as fh:
                tags = _exifread_mod.process_file(fh, details=False)
            print('\n  [exifread] tags:')
            if tags:
                for k, v in tags.items():
                    print(f'    {k!r:40s} = {str(v)[:100]!r}')
            else:
                print('    (none found)')
        except Exception as e:
            print(f'    exifread error: {e}')

    print(f'\n  has_screenshot_metadata() → {has_screenshot_metadata(path)}\n')


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--execute', action='store_true',
                    help='Actually move files (default: dry run)')
    ap.add_argument('--screenshots-dir', type=Path, default=SCREENSHOTS_DIR,
                    metavar='DIR',
                    help=f'Screenshots root dir (default: {SCREENSHOTS_DIR})')
    ap.add_argument('--debug', type=Path, metavar='FILE',
                    help='Dump all readable metadata for FILE and exit (for diagnosis)')
    args = ap.parse_args()

    if args.debug:
        debug_file(args.debug)
        return

    dry_run = not args.execute
    root    = args.screenshots_dir
    dup_dir = root / 'NO_COMMENT'

    W = 65
    sep = '─' * W
    print(sep)
    print('  fix_duplicates_ss.py — Move non-screenshot files to NO_COMMENT')
    print(sep)
    print(f'  Root       : {root}')
    print(f'  Move to    : {dup_dir}  (NO_COMMENT)')
    print(f'  Criterion  : XMP <exif:UserComment> must equal "Screenshot"')
    print(f'  Pillow     : {"✓" if HAS_PIL else "✗ not installed"}')
    print(f'  exifread   : {"✓" if HAS_EXIFREAD else "✗ not installed"}')
    if dry_run:
        print('  *** DRY RUN — use --execute to apply changes ***')
    print(sep)

    if not root.exists():
        sys.exit(f'\nERROR: directory not found: {root}')

    if not HAS_PIL and not HAS_EXIFREAD:
        sys.exit('\nERROR: neither Pillow nor exifread is installed.\n'
                 '       pip install Pillow exifread')

    # Collect candidates (all image files under YYYY/ subfolders, skip DUPLICATES)
    to_move: list[Path] = []
    checked = 0

    for year_dir in sorted(root.iterdir()):
        if not year_dir.is_dir() or year_dir.name.upper() in ('DUPLICATES', 'NO_COMMENT'):
            continue
        for f in sorted(year_dir.rglob('*')):
            if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
                continue
            checked += 1
            print(f'\r  Scanning {checked} files…', end='', flush=True)
            if not has_screenshot_metadata(f):
                to_move.append(f)

    print(f'\r  Scanned {checked} files — {len(to_move)} without Screenshot metadata\n')

    if not to_move:
        print('  Nothing to move.')
        print(sep)
        return

    moved = 0
    errors = 0

    for src in to_move:
        # Use the bare stem (strip any existing (n) suffix before renaming)
        stem = bare_stem(src.stem)
        ext  = src.suffix.lower()
        dst  = numbered_path(dup_dir, stem, ext)
        rel  = src.relative_to(root)
        label = 'DRY RUN' if dry_run else 'MOVE   '
        print(f'  {label}  {str(rel):<50}  →  NO_COMMENT/{dst.name}')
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
