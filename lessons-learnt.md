# Lessons Learnt — iPhone Photo Organizer Project
*June 2026*

---

## What We Built

One Python script to sort a 10-year accumulation of iPhone photos and videos:

| Script | Purpose |
|---|---|
| `photo_sort.py` | Main organizer — renames, filters, sorts, and deduplicates all media |

**Source:** `Z:\ARCHIWUM_IPHONE_BUCKET` (~109,000 files)

**Four sorted destinations:**

| Folder | Contents |
|---|---|
| `Z:\ARCHIWUM_IPHONE_PHOTOS` | Apple camera photos + DNG RAW files |
| `Z:\ARCHIWUM_IPHONE_VIDEOS` | All video files |
| `Z:\ARCHIWUM_IPHONE_SCREENSHOTS` | Screenshots (year folder only, no month) |
| `Z:\ARCHIWUM_IPHONE_OTHER` | Non-Apple images (downloaded, received, etc.) |

**Naming convention:** `YYYY-MM-DD HH-MM-SS.ext`  
**Folder structure:** `YYYY\MM\` (screenshots: `YYYY\` only)

---

## Issues Encountered

### Issue 1 — DecompressionBombWarning flooding the terminal

**Symptom:**  
PIL printed warnings mid-line, overwriting the progress display:
```
Image size (153518328 pixels) exceeds limit of 89478485 pixels,
could be decompression bomb DOS attack.
```

**Cause:**  
Pillow has a built-in pixel-count safety limit. Large iPhone panoramas and high-resolution screenshots exceeded it. The warning used Python's `warnings` module and printed directly to the console.

**Solution:**  
```python
Image.MAX_IMAGE_PIXELS = None  # disable the limit entirely
logging.captureWarnings(True)
warnings.filterwarnings('ignore')
```
Safe here because we only read EXIF headers, never decompress full pixel data into memory. Any remaining library warnings are routed to the log file only.

---

### Issue 2 — exifread printing "PNG file does not have exif data" noise

**Symptom:**  
exifread printed an informational message to the console for every PNG file, cluttering the output.

**Cause:**  
exifread uses Python's `logging` module (not the `warnings` module) for its messages, so `warnings.filterwarnings` had no effect on it.

**Solution:**  
```python
logging.getLogger('exifread').setLevel(logging.CRITICAL)
```

---

### Issue 3 — PNG screenshots not detected, going to ARCHIWUM_IPHONE_OTHER

**Symptom:**  
iPhone screenshots saved as PNG were landing in `ARCHIWUM_IPHONE_OTHER` instead of `ARCHIWUM_IPHONE_SCREENSHOTS`.

**Cause (two-part):**  
- PNG files on iPhones carry no standard EXIF Make tag, so `is_apple_camera()` correctly returned `False` — PNGs are not camera shots.
- The screenshot detection function read EXIF `UserComment` and `ImageDescription`, but PNG files processed through Lightroom store "Screenshot" inside **XMP metadata** (`exif:UserComment` inside an XML block), not in the binary EXIF block. Standard EXIF readers missed it entirely.

**Investigation:**  
Inspected a real PNG file from the archive using Pillow:
```python
img.info.keys()
# → ['xmp', 'XML:com.adobe.xmp', 'icc_profile', 'exif']
```
Reading `img.info['xmp']` revealed the XMP XML block containing:
```xml
<exif:UserComment>
  <rdf:Alt>
    <rdf:li xml:lang="x-default">Screenshot</rdf:li>
  </rdf:Alt>
</exif:UserComment>
```

**Solution:**  
Updated `is_screenshot()` to read `img.info['xmp']` via Pillow and search for the specific `rdf:Alt/rdf:li` structure using a regex. EXIF-based detection kept as fallback for HEIC/JPEG, filename as final fallback.

**First attempt (wrong):**  
Initially handled PNG as a special case by checking only the filename for "Screenshot". This failed because files had been renamed by third-party services and no longer had "Screenshot" in the name.

---

### Issue 4 — Dropbox-format filenames not recognised

**Symptom:**  
Files named like `2024-11-07 12.19.48.jpg` (dots as time separator instead of dashes) had no EXIF and fell back to file modification time for dating.

**Cause:**  
The filename pattern list did not include the Dropbox naming convention which uses dots between hours, minutes and seconds.

**Solution:**  
Added regex pattern:
```python
re.compile(r'(\d{4})-(\d{2})-(\d{2}) (\d{2})\.(\d{2})\.(\d{2})')
```
The dots are properly escaped so they cannot match unintended characters.

---

### Issue 5 — First duplicate file had no (n) suffix

**Symptom:**  
When a file had exactly one duplicate, the DUPLICATES folder contained a bare file `2025-04-18 22-02-48.jpg` with no suffix — the same base name existed in both the main `YYYY\MM\` folder and the `DUPLICATES\` folder.

**Cause:**  
`unique_path(dup_dir / new_name)` only appends `(1)` if the target already exists. Since DUPLICATES starts empty, the first duplicate always got the bare name.

**Solution:**  
Added `numbered_path()` helper that always starts from `(1)`, never uses the bare name. Used exclusively for files going to DUPLICATES.

---

### Issue 6 — Edited versions and true duplicates looked identical

**Symptom:**  
Both edited versions of a file (different content, same timestamp) and true duplicates (identical content, found in multiple source folders) used the same `(1)`, `(2)` numbering style, making it impossible to distinguish them at a glance.

**Cause:**  
`unique_path()` used parenthesis suffix `(1)` for both cases.

**Solution:**  
Introduced two distinct suffix conventions:

| Suffix | Meaning | Location |
|---|---|---|
| `filename-1.jpg` | Same timestamp, **different** content (original + edited/trimmed) | Normal `YYYY\MM\` folder |
| `filename(1).jpg` | Duplicate content (exact or near) | `DUPLICATES\` folder only |

Created `dashed_unique_path()` for name collisions in the main folder. `numbered_path()` retained with parenthesis style for DUPLICATES.

---

### Issue 7 — Metadata-stripped copies landing in the year folder instead of DUPLICATES

**Symptom:**  
The SCREENSHOTS year folder contained pairs of visually identical files: one with full XMP metadata (~2 kB larger) and one without, the second getting a `-1` or `(1)` suffix instead of going to DUPLICATES.

**Cause:**  
When a screenshot is re-saved via AirDrop, Messages, or Files, iOS or the receiving app strips the XMP block, producing a copy that is byte-different (different MD5) but visually identical. The existing MD5-based duplicate check treated them as genuinely different files (burst/edited pair) and placed both in the year folder.

**Solution:**  
Added a near-duplicate branch between the exact-duplicate check and `dashed_unique_path`:
```python
elif target.exists() and abs(src.stat().st_size - target.stat().st_size) <= 2048:
    # Near-duplicate: same timestamp, different MD5 but within 2 kB → DUPLICATES
```
Near-duplicates go to DUPLICATES with a `(n)` suffix. They are intentionally **not** added to `seen` — no target file is written at that path, so registering the digest there would create a ghost entry that could corrupt future lookups.

---

### Issue 8 — Broad XMP search causing false positives for screenshot detection

**Symptom:**  
After tightening the screenshot check to XMP only, some files without "Screenshot" visible in Windows Explorer's Details > Comments were still passing the check.

**Cause:**  
The initial XMP check was `'screenshot' in xmp.lower()` — a raw string search across the entire XMP block. The word "screenshot" can appear in other XMP fields: namespace URIs, embedded original filenames in tracking metadata (`xmpMM`), or other descriptive fields. Some non-screenshot files had "screenshot" elsewhere in their XMP.

**Investigation:**  
Added a `--debug FILE` mode to dump all XMP lines containing "UserComment" with context. This revealed two different XMP structures:

Good file (Windows shows "Screenshot" in Comments):
```xml
<exif:UserComment>
  <rdf:Alt>
    <rdf:li xml:lang="x-default">Screenshot</rdf:li>
  </rdf:Alt>
</exif:UserComment>
```

Bad file (Windows shows nothing in Comments, but still matched our broad search):
```xml
<exif:UserComment>Screenshot</exif:UserComment>
```
Windows Explorer only renders the structured `rdf:Alt/rdf:li` form as Comments. The flat form is ignored by Windows.

**Solution:**  
Replaced the broad string search with a specific regex:
```python
re.compile(
    r'<exif:UserComment>\s*<rdf:Alt>\s*<rdf:li[^>]*>\s*Screenshot\s*</rdf:li>',
    re.IGNORECASE | re.DOTALL,
)
```
This matches only the structured form that Windows and iOS treat as a valid Comments value.

---

## Design Decisions Worth Remembering

1. **Copy before move.** Default mode is `--execute` (copy), not `--execute --move`. Originals are kept until the user manually verifies the result. Prevents accidental data loss.

2. **Dry run as default.** Running the script without `--execute` shows exactly what would happen. Always run dry first on a large archive.

3. **MD5 hash for duplicate detection, not filename.** The same file can have different names in different source folders. Hashing file content is the only reliable way to detect true duplicates.

4. **Routing priority matters.** Screenshot check runs *before* the Apple maker check. A screenshot taken on an iPhone has an Apple Make tag but should go to SCREENSHOTS, not PHOTOS.  
   Order: `video → screenshot → Apple image → other image`

5. **PNG = never a camera photo on iPhone.** iPhones save camera output as JPEG or HEIC exclusively. A PNG is either a screenshot, a downloaded image, or a received image — never a raw camera shot.

6. **Videos carry no Make tag.** iPhones do not embed a camera Make/Model tag in video files. All videos are assumed to be from the device and go to `ARCHIWUM_IPHONE_VIDEOS` without an Apple filter check.

7. **exifread `stop_tag` kept for dates but not for maker check.** Reading the Make tag requires a full tag scan because `LensMake` lives deep in the EXIF IFD, after `DateTimeOriginal`. Two separate reads are used: one fast (with `stop_tag`) for dates, one full for maker/screenshot detection.

8. **XMP raw string search is not enough — match the specific element.** Searching for a keyword anywhere in XMP is fast but causes false positives. The correct approach is a regex targeting the exact XML element and structure that the OS reads (`<exif:UserComment><rdf:Alt><rdf:li>`).

9. **Near-duplicates need a size threshold, not just MD5.** Metadata-stripped copies of the same image have different MD5s. A ≤ 2 kB size difference is a reliable heuristic to catch these without accidentally grouping genuine burst shots or edited versions (which differ by more).

10. **Don't register near-duplicates in `seen`.** `seen` maps digest → destination path. Near-duplicates go to DUPLICATES, not the target path — adding them to `seen` would create a ghost entry pointing at a file that was never written there.

---

## Files Produced

| File | Description |
|---|---|
| `photo_sort.py` | Main script |
| `README.txt` | Full usage documentation |
| `lessons-learnt.md` | This file |
| `requirements.txt` | `pip install` list |
