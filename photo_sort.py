#!/usr/bin/env python3
"""
photo_sort.py — iPhone Photo/Video Organizer

Renames every photo/video to:  YYYY-MM-DD HH-MM-SS.ext
Organises into:                DEST / YYYY / MM /
Duplicates (same content):     DEST / DUPLICATES / YYYY-MM-DD HH-MM-SS(1).ext

Apple filter (images only):
  Images whose EXIF Make or LensMake contains "Apple" → Z:\\ARCHIWUM_IPHONE
  Images with no Apple maker tag (screenshots, web downloads, …) → Z:\\ARCHIWUM_IPHONE_OTHER
  Videos are never filtered — all go to Z:\\ARCHIWUM_IPHONE

Source:          Z:\\ARCHIWUM_IPHONE_BUCKET
Destination:     Z:\\ARCHIWUM_IPHONE
Non-Apple imgs:  Z:\\ARCHIWUM_IPHONE_OTHER

Usage:
    python photo_sort.py                   # dry run — preview, no files touched
    python photo_sort.py --execute         # copy files to destination
    python photo_sort.py --execute --move  # move files (removes originals)

Install dependencies:
    pip install Pillow exifread pillow-heif hachoir

    Pillow      — EXIF from JPEG/PNG/TIFF
    exifread    — broader EXIF support, faster
    pillow-heif — EXIF from HEIC/HEIF (iPhone default since iOS 11)
    hachoir     — creation date from MOV/MP4 video files
"""

import os
import sys
import shutil
import hashlib
import re
import argparse
import logging
import traceback
import warnings
from collections import defaultdict
from pathlib import Path
from datetime import datetime

# ── Configuration ──────────────────────────────────────────────────────────────

SOURCE_DIR       = Path(r"Z:\ARCHIWUM_IPHONE_BUCKET")
DEST_DIR         = Path(r"Z:\ARCHIWUM_IPHONE_PHOTOS")
OTHER_DIR        = Path(r"Z:\ARCHIWUM_IPHONE_OTHER")
VIDEOS_DIR       = Path(r"Z:\ARCHIWUM_IPHONE_VIDEOS")
SCREENSHOTS_DIR  = Path(r"Z:\ARCHIWUM_IPHONE_SCREENSHOTS")

IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.heic', '.heif', '.tiff', '.tif', '.bmp', '.gif', '.webp', '.dng'}
VIDEO_EXTS = {'.mov', '.mp4', '.m4v', '.avi', '.mkv', '.3gp', '.3g2', '.wmv'}
ALL_EXTS   = IMAGE_EXTS | VIDEO_EXTS

# ── Optional library detection ─────────────────────────────────────────────────

HAS_PIL = HAS_EXIFREAD = HAS_HEIF = HAS_HACHOIR = False

try:
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None   # suppress DecompressionBombWarning for large panoramas
    HAS_PIL = True
except ImportError:
    pass

try:
    import exifread as _exifread_mod
    HAS_EXIFREAD = True
except ImportError:
    pass

try:
    import pillow_heif
    if HAS_PIL:
        pillow_heif.register_heif_opener()
    HAS_HEIF = True
except ImportError:
    pass

try:
    from hachoir.parser import createParser
    from hachoir.metadata import extractMetadata
    import hachoir.core.config as _hcfg
    _hcfg.quiet = True
    HAS_HACHOIR = True
except ImportError:
    pass

# ── Date parsing helpers ───────────────────────────────────────────────────────

_EXIF_FMTS = ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S")

def _parse_dt(s: str):
    s = str(s).strip().split('\x00')[0]   # strip null bytes sometimes in EXIF
    for fmt in _EXIF_FMTS:
        try:
            dt = datetime.strptime(s, fmt)
            if 1990 <= dt.year <= 2035:
                return dt
        except ValueError:
            pass
    return None


def _date_exifread(path: Path):
    if not HAS_EXIFREAD:
        return None
    try:
        with open(path, 'rb') as fh:
            tags = _exifread_mod.process_file(fh, details=False, stop_tag='EXIF DateTimeOriginal')
        for key in ('EXIF DateTimeOriginal', 'EXIF DateTimeDigitized', 'Image DateTime'):
            if key in tags:
                dt = _parse_dt(tags[key])
                if dt:
                    return dt
    except Exception:
        pass
    return None


def _date_pil(path: Path):
    if not HAS_PIL:
        return None
    try:
        with Image.open(path) as img:
            exif = img.getexif()
        # 36867=DateTimeOriginal, 36868=DateTimeDigitized, 306=DateTime
        for tag_id in (36867, 36868, 306):
            if tag_id in exif:
                dt = _parse_dt(exif[tag_id])
                if dt:
                    return dt
    except Exception:
        pass
    return None


def _date_hachoir(path: Path):
    if not HAS_HACHOIR:
        return None
    try:
        parser = createParser(str(path))
        if not parser:
            return None
        with parser:
            meta = extractMetadata(parser)
        if not meta:
            return None
        for field in ('creation_date', 'date_time_original', 'last_modification'):
            try:
                val = meta.get(field)
                if val and hasattr(val, 'year') and val.year > 1990:
                    return val.replace(tzinfo=None)
            except Exception:
                pass
    except Exception:
        pass
    return None


# Filename date patterns, most-specific first
_FN_PATTERNS = [
    # IMG_20250418_220248  /  VID_20250418_220248  /  PANO_ …
    re.compile(r'(?:IMG|VID|PANO|BURST|SLOW|SLO|MVI|MOV)_?(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})', re.I),
    # Screenshot_20250418-220248
    re.compile(r'Screenshot_(\d{4})(\d{2})(\d{2})-(\d{2})(\d{2})(\d{2})', re.I),
    # 20250418_220248
    re.compile(r'(?<!\d)(\d{4})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})(?!\d)'),
    # 2025-04-18 22-02-48  or  2025-04-18_22-02-48
    re.compile(r'(\d{4})-(\d{2})-(\d{2})[ _](\d{2})-(\d{2})-(\d{2})'),
    # Dropbox: 2024-11-07 12.19.48  (dots as time separator)
    re.compile(r'(\d{4})-(\d{2})-(\d{2}) (\d{2})\.(\d{2})\.(\d{2})'),
    # WhatsApp: IMG-20250418-WA0012  (date only)
    re.compile(r'(?:IMG|VID)-(\d{4})(\d{2})(\d{2})-WA\d+', re.I),
    # Date only: 2025-04-18
    re.compile(r'(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)'),
]


def _date_filename(path: Path):
    name = path.stem
    for pat in _FN_PATTERNS:
        m = pat.search(name)
        if not m:
            continue
        g = m.groups()
        try:
            if len(g) >= 6:
                y, mo, d, h, mi, s = int(g[0]), int(g[1]), int(g[2]), int(g[3]), int(g[4]), int(g[5])
            elif len(g) >= 3:
                y, mo, d = int(g[0]), int(g[1]), int(g[2])
                h, mi, s = 0, 0, 0
            else:
                continue
            if 1990 <= y <= 2035 and 1 <= mo <= 12 and 1 <= d <= 31:
                return datetime(y, mo, d, h, mi, s)
        except (ValueError, TypeError):
            continue
    return None


def get_file_date(path: Path) -> tuple[datetime, str]:
    """Return (datetime, source_label). source_label describes which method succeeded."""
    ext = path.suffix.lower()

    if ext in IMAGE_EXTS:
        dt = _date_exifread(path) or _date_pil(path)
        if dt:
            return dt, 'exif'

    if ext in VIDEO_EXTS:
        dt = _date_hachoir(path)
        if dt:
            return dt, 'video-meta'

    dt = _date_filename(path)
    if dt:
        return dt, 'filename'

    mtime = os.path.getmtime(path)
    return datetime.fromtimestamp(mtime), 'mtime'


# ── Apple camera filter ────────────────────────────────────────────────────────

def get_maker(path: Path) -> str | None:
    """Return the EXIF Make or LensMake string, or None if unreadable."""
    if HAS_EXIFREAD:
        try:
            with open(path, 'rb') as fh:
                # No stop_tag — LensMake lives deep in the EXIF IFD
                tags = _exifread_mod.process_file(fh, details=False)
            for key in ('Image Make', 'EXIF LensMake'):
                if key in tags:
                    val = str(tags[key]).strip()
                    if val:
                        return val
        except Exception:
            pass

    if HAS_PIL:
        try:
            with Image.open(path) as img:
                exif = img.getexif()
            # 271 = Make,  42035 = LensMake
            for tag_id in (271, 42035):
                if tag_id in exif:
                    val = str(exif[tag_id]).strip()
                    if val:
                        return val
        except Exception:
            pass

    return None


def is_apple_camera(path: Path) -> bool:
    """
    True  → file should go to the main ARCHIWUM_IPHONE_PHOTOS destination.
    False → image has no Apple maker tag → goes to ARCHIWUM_IPHONE_OTHER.

    Videos are always True (they carry no Make tag but are assumed to be ours).
    Images with no readable EXIF are False (screenshots, web downloads, etc.).
    """
    if path.suffix.lower() in VIDEO_EXTS:
        return True
    maker = get_maker(path)
    return maker is not None and 'apple' in maker.lower()


def is_screenshot(path: Path) -> bool:
    """True if the image is a screenshot, detected via XMP, EXIF comment, or filename."""
    if path.suffix.lower() in VIDEO_EXTS:
        return False

    # ── 1. XMP + EXIF in one Pillow pass ─────────────────────────────────────
    # XMP is the primary carrier on PNG files processed by Lightroom/iOS —
    # "Screenshot" lives in exif:UserComment inside the XMP block.
    if HAS_PIL:
        try:
            with Image.open(path) as img:
                info = img.info
                exif = img.getexif()

            # XMP raw string search (works for PNG, HEIC, JPEG with XMP)
            xmp = info.get('xmp') or info.get('XML:com.adobe.xmp') or b''
            if isinstance(xmp, bytes):
                xmp = xmp.decode('utf-8', errors='replace')
            if 'screenshot' in xmp.lower():
                return True

            # EXIF UserComment (37510) and ImageDescription (270)
            for tag_id in (37510, 270):
                if tag_id in exif:
                    val = exif[tag_id]
                    if isinstance(val, bytes):
                        val = val[8:].decode('utf-8', errors='ignore').strip('\x00')
                    if 'screenshot' in str(val).lower():
                        return True
        except Exception:
            pass

    # ── 2. exifread fallback ──────────────────────────────────────────────────
    if HAS_EXIFREAD:
        try:
            with open(path, 'rb') as fh:
                tags = _exifread_mod.process_file(fh, details=False)
            for key in ('EXIF UserComment', 'Image ImageDescription'):
                if key in tags and 'screenshot' in str(tags[key]).lower():
                    return True
        except Exception:
            pass

    # ── 3. Filename fallback ──────────────────────────────────────────────────
    return 'screenshot' in path.stem.lower()


# ── File utilities ─────────────────────────────────────────────────────────────

def file_md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        while chunk := fh.read(131072):
            h.update(chunk)
    return h.hexdigest()


def unique_path(base: Path) -> Path:
    """Return base unchanged if it doesn't exist, else base(1), base(2), …"""
    if not base.exists():
        return base
    stem, ext, parent = base.stem, base.suffix, base.parent
    n = 1
    while True:
        candidate = parent / f"{stem}({n}){ext}"
        if not candidate.exists():
            return candidate
        n += 1


def numbered_path(parent: Path, stem: str, ext: str) -> Path:
    """Return parent/stem(1).ext, stem(2).ext … — always numbered, never bare.
    Used for duplicates so no file in DUPLICATES shares a base name with the main tree."""
    n = 1
    while True:
        candidate = parent / f"{stem}({n}){ext}"
        if not candidate.exists():
            return candidate
        n += 1


def dashed_unique_path(base: Path) -> Path:
    """Return base unchanged if it doesn't exist, else base-1, base-2, …
    Used for same-timestamp different-content files (burst shots, edited versions)
    so they are visually distinct from DUPLICATES which use the (n) suffix."""
    if not base.exists():
        return base
    stem, ext, parent = base.stem, base.suffix, base.parent
    n = 1
    while True:
        candidate = parent / f"{stem}-{n}{ext}"
        if not candidate.exists():
            return candidate
        n += 1


# ── Core processing ────────────────────────────────────────────────────────────

def collect_files(source: Path) -> list[Path]:
    files = []
    for root, dirs, names in os.walk(source):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        for name in names:
            p = Path(root) / name
            if p.suffix.lower() in ALL_EXTS:
                files.append(p)
    return files


def process(source: Path, dest: Path, other: Path, videos: Path, screenshots: Path, *,
            dry_run: bool, move: bool, log: logging.Logger) -> tuple[dict, dict]:
    op = shutil.move if move else shutil.copy2

    # md5 → first destination path (to detect duplicates across all roots)
    seen: dict[str, Path] = {}
    stats: dict    = defaultdict(int)
    by_source: dict = defaultdict(int)

    all_files = collect_files(source)
    total = len(all_files)
    width = len(str(total))
    log.info("Found %d media files in %s", total, source)

    for idx, src in enumerate(all_files, 1):
        print(f"\r  [{idx:{width}d}/{total}] {src.name[:55]:<55}", end='', flush=True)

        try:
            dt, src_label = get_file_date(src)
            by_source[src_label] += 1

            ext      = src.suffix.lower()
            new_name = dt.strftime('%Y-%m-%d %H-%M-%S') + ext

            # ── Routing ────────────────────────────────────────────────────────
            is_video = ext in VIDEO_EXTS
            apple    = is_apple_camera(src)   # always True for videos
            if is_video:
                root, destination_label = videos, 'VIDEOS'
            elif is_screenshot(src):
                root, destination_label = screenshots, 'SCREENSHOTS'
            elif apple:
                root, destination_label = dest, 'IPHONE'
            else:
                root, destination_label = other, 'OTHER'

            dup_dir = root / "DUPLICATES"
            # Screenshots: year folder only — no month subfolder
            if destination_label == 'SCREENSHOTS':
                target_dir = root / str(dt.year)
            else:
                target_dir = root / str(dt.year) / f"{dt.month:02d}"
            target = target_dir / new_name

            digest = file_md5(src)

            if digest in seen:
                # Same content already processed → duplicate.
                # Always number from (1) so no bare name in DUPLICATES matches main tree.
                stem, ext_only = Path(new_name).stem, Path(new_name).suffix
                dup_path = numbered_path(dup_dir, stem, ext_only)
                log.info("DUP  [%s]  %s  →  %s/DUPLICATES/%s  (first copy: %s)",
                         src_label, src.name, destination_label,
                         dup_path.name, seen[digest].name)
                stats['duplicates'] += 1
                if not dry_run:
                    dup_dir.mkdir(parents=True, exist_ok=True)
                    op(str(src), str(dup_path))
            elif target.exists() and abs(src.stat().st_size - target.stat().st_size) <= 2048:
                # Near-duplicate: same timestamp, different MD5 but within 2 kB.
                # Metadata-stripped copy of the same image — send to DUPLICATES.
                # Not added to `seen` so the digest remains unregistered.
                stem_nd, ext_nd = Path(new_name).stem, Path(new_name).suffix
                dup_path = numbered_path(dup_dir, stem_nd, ext_nd)
                log.info("NEAR-DUP  [%s]  %s  →  %s/DUPLICATES/%s",
                         src_label, src.name, destination_label, dup_path.name)
                stats['duplicates'] += 1
                if not dry_run:
                    dup_dir.mkdir(parents=True, exist_ok=True)
                    op(str(src), str(dup_path))
            else:
                seen[digest] = target
                # Handle name collision (different content, same second — burst shots)
                target = dashed_unique_path(target)
                log.info("%s  [%s]  %s  →  [%s] %s",
                         'MOVE' if move else 'COPY', src_label,
                         src.name, destination_label, target.relative_to(root))
                if not dry_run:
                    target_dir.mkdir(parents=True, exist_ok=True)
                    op(str(src), str(target))
                if is_video:
                    stats['videos'] += 1
                elif destination_label == 'SCREENSHOTS':
                    stats['screenshots'] += 1
                elif apple:
                    stats['photos'] += 1
                else:
                    stats['other'] += 1

        except Exception as exc:
            print()  # newline so the error doesn't overwrite the progress line
            log.error("ERROR  %s : %s\n%s", src, exc, traceback.format_exc().rstrip())
            stats['errors'] += 1

    print()   # newline after progress bar
    return dict(stats), dict(by_source)


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--execute', action='store_true',
                    help='Actually perform operations (default: dry run)')
    ap.add_argument('--move', action='store_true',
                    help='Move files instead of copying (only with --execute)')
    ap.add_argument('--source', type=Path, default=SOURCE_DIR,
                    metavar='DIR', help=f'Source dir (default: {SOURCE_DIR})')
    ap.add_argument('--dest', type=Path, default=DEST_DIR,
                    metavar='DIR', help=f'Apple photos/videos destination (default: {DEST_DIR})')
    ap.add_argument('--other', type=Path, default=OTHER_DIR,
                    metavar='DIR', help=f'Non-Apple images destination (default: {OTHER_DIR})')
    ap.add_argument('--videos', type=Path, default=VIDEOS_DIR,
                    metavar='DIR', help=f'Videos destination (default: {VIDEOS_DIR})')
    ap.add_argument('--screenshots', type=Path, default=SCREENSHOTS_DIR,
                    metavar='DIR', help=f'Screenshots destination (default: {SCREENSHOTS_DIR})')
    ap.add_argument('--log-file', type=Path, default=Path('photo_sort.log'),
                    metavar='FILE', help='Log file (default: photo_sort.log)')
    ap.add_argument('-v', '--verbose', action='store_true',
                    help='Show all file operations on console (always logged)')
    args = ap.parse_args()

    dry_run = not args.execute

    # Logging: everything goes to the log file; console shows warnings+ unless -v
    log = logging.getLogger('photo_sort')
    log.setLevel(logging.DEBUG)
    fmt = logging.Formatter('%(asctime)s  %(levelname)-7s  %(message)s', datefmt='%H:%M:%S')

    fh = logging.FileHandler(args.log_file, encoding='utf-8')
    fh.setFormatter(fmt)
    fh.setLevel(logging.DEBUG)
    log.addHandler(fh)

    ch = logging.StreamHandler(sys.stdout)
    ch.setFormatter(fmt)
    ch.setLevel(logging.DEBUG if args.verbose else logging.WARNING)
    log.addHandler(ch)

    # Route all Python warnings (e.g. from PIL) to the log file,
    # and silence exifread's own logger which prints directly via logging.
    logging.captureWarnings(True)
    warnings.filterwarnings('ignore')
    logging.getLogger('exifread').setLevel(logging.CRITICAL)

    # ── Banner ─────────────────────────────────────────────────────────────────
    W = 65
    sep = '─' * W
    def row(label, value=''):
        print(f"  {label:<10} {value}")

    print(sep)
    print("  iPhone Photo/Video Organizer")
    print(sep)
    row("Source    :", args.source)
    row("Photos →  :", args.dest)
    row("Videos →  :", args.videos)
    row("Screens → :", args.screenshots)
    row("Others →  :", args.other)
    row("Mode      :", 'DRY RUN (no files changed)' if dry_run else ('MOVE' if args.move else 'COPY'))
    print()
    row("Pillow     :", '✓ EXIF from JPEG/PNG/TIFF' if HAS_PIL else '✗ not installed')
    row("exifread   :", '✓ EXIF (fast)' if HAS_EXIFREAD else '✗ not installed')
    row("pillow-heif:", '✓ EXIF from HEIC' if HAS_HEIF else '✗ not installed  ← HEIC dates may be wrong')
    row("hachoir    :", '✓ video creation date' if HAS_HACHOIR else '✗ not installed  ← video dates via filename/mtime')
    print(sep)

    if dry_run:
        print("  *** DRY RUN — use --execute to apply changes ***")
        print(sep)

    if not args.source.exists():
        sys.exit(f"\nERROR: source directory not found: {args.source}")

    print()
    stats, by_source = process(
        args.source, args.dest, args.other, args.videos, args.screenshots,
        dry_run=dry_run,
        move=(args.move and not dry_run),
        log=log,
    )

    # ── Summary ────────────────────────────────────────────────────────────────
    total_files = (stats.get('photos', 0) + stats.get('videos', 0)
                   + stats.get('screenshots', 0) + stats.get('other', 0)
                   + stats.get('duplicates', 0))
    print()
    print(sep)
    print("  SUMMARY")
    print(sep)
    row("Total files :", total_files)
    print()
    row("Apple photos  →", f"{stats.get('photos', 0):>6}  files  →  {args.dest}")
    row("Videos        →", f"{stats.get('videos', 0):>6}  files  →  {args.videos}")
    row("Screenshots   →", f"{stats.get('screenshots', 0):>6}  files  →  {args.screenshots}")
    row("Other imgs    →", f"{stats.get('other', 0):>6}  files  →  {args.other}")
    row("Duplicates    →", f"{stats.get('duplicates', 0):>6}  files  →  .../DUPLICATES/")
    row("Errors        →", f"{stats.get('errors', 0):>6}")
    print()
    print("  Date extracted from:")
    for label, count in sorted(by_source.items(), key=lambda x: -x[1]):
        print(f"    {label:<12}  {count:>6} files")
    print()
    row("Log file  :", args.log_file.resolve())
    print(sep)
    if dry_run:
        print("  *** DRY RUN — use --execute to apply changes ***")
        print(sep)


if __name__ == '__main__':
    main()
