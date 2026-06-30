# Lessons Learnt — iPhone Photo Organizer Project
*June 2026*

---

## What We Built

Two Python scripts to sort a 10-year accumulation of iPhone photos and videos:

| Script | Purpose |
|---|---|
| `photo_sort.py` | Main organizer — renames, filters and sorts all media |
| `fix_duplicates.py` | One-time utility — fixes existing DUPLICATES folders |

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
Reading `img.info['xmp']` revealed:
```xml
<exif:UserComment>
  <rdf:li xml:lang="x-default">Screenshot</rdf:li>
</exif:UserComment>
```

**Solution:**  
Updated `is_screenshot()` to read `img.info['xmp']` via Pillow and do a simple case-insensitive string search for `"screenshot"` in the raw XMP XML. No XML parsing needed — if the word appears anywhere in the XMP, it is found. EXIF-based detection kept as fallback for HEIC/JPEG, filename as final fallback.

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
| `filename(1).jpg` | **Identical** byte content (same file from multiple source folders) | `DUPLICATES\` folder only |

Created `dashed_unique_path()` for name collisions in the main folder. `numbered_path()` retained with parenthesis style for DUPLICATES.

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

8. **XMP is a raw XML string — no parser needed.** Searching for a keyword like `"screenshot"` in the raw XMP bytes is simpler, faster, and more robust than parsing the XML tree.

---

## Files Produced

| File | Description |
|---|---|
| `photo_sort.py` | Main script |
| `fix_duplicates.py` | DUPLICATES folder repair utility |
| `README.txt` | Full usage documentation |
| `lessons-learnt.md` | This file |
| `requirements.txt` | `pip install` list |
