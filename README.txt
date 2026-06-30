================================================================================
  iPhone Photo/Video Organizer — photo_sort.py
================================================================================

WHAT IT DOES
------------
Scans Z:\ARCHIWUM_IPHONE_BUCKET recursively and for every photo/video it:

  1. Reads the date the photo was taken (from EXIF, XMP, filename, or file date)
  2. Renames the file to:  YYYY-MM-DD HH-MM-SS.ext
                  example: 2025-04-18 22-02-48.jpg

  3. Routes the file to one of four destinations:

     Z:\ARCHIWUM_IPHONE_PHOTOS\YYYY\MM\
         Apple camera photos (EXIF Make = "Apple") + DNG RAW files

     Z:\ARCHIWUM_IPHONE_VIDEOS\YYYY\MM\
         All video files (MOV, MP4, etc.) regardless of origin

     Z:\ARCHIWUM_IPHONE_SCREENSHOTS\YYYY\
         Screenshots detected via XMP exif:UserComment = "Screenshot"
         (year folder only, no month subfolder)

     Z:\ARCHIWUM_IPHONE_OTHER\YYYY\MM\
         Everything else — non-Apple images, downloaded JPGs, received images

  4. Detects duplicate files and routes them to a DUPLICATES\ subfolder:

     Exact duplicates (same MD5 hash) — byte-identical copies found anywhere
     in the source. Always numbered:
         2025-04-18 22-02-48(1).jpg
         2025-04-18 22-02-48(2).jpg  ...

     Near-duplicates (same timestamp, different MD5, size within 2 kB) —
     metadata-stripped copies of the same image that differ only in their
     embedded EXIF/XMP payload. Also routed to DUPLICATES\ with a numbered
     suffix, keeping the version with the richer metadata in the main folder.

  5. Two files with the same timestamp but genuinely different content (e.g.
     original + edited version, size difference > 2 kB) are kept as separate
     files with a dash suffix in the normal year/month folder:
         2025-04-18 22-02-48.jpg
         2025-04-18 22-02-48-1.jpg


ROUTING PRIORITY (top to bottom)
---------------------------------
  1. Video file?                          → ARCHIWUM_IPHONE_VIDEOS
  2. Screenshot in XMP exif:UserComment?  → ARCHIWUM_IPHONE_SCREENSHOTS  (year only)
  3. Apple Make tag in EXIF?              → ARCHIWUM_IPHONE_PHOTOS
  4. Anything else                        → ARCHIWUM_IPHONE_OTHER


REQUIREMENTS
------------
Python 3.10 or newer.
Install Python from https://www.python.org/downloads/ if not already installed.

Install the required libraries by running this once in a terminal:

    pip install Pillow exifread pillow-heif hachoir

  Pillow       reads EXIF/XMP from JPEG / PNG / TIFF / DNG
  exifread     faster / broader EXIF support
  pillow-heif  reads EXIF from HEIC files (iPhone default since iOS 11) — important!
  hachoir      reads creation date from MOV / MP4 video files


HOW TO RUN
-----------
Open a terminal (PowerShell or Command Prompt) and navigate to this folder:

    cd C:\VSCODE\260629-photo-sort

ALWAYS start with a dry run first — it shows exactly what would happen
without touching any file:

    python photo_sort.py

Read the output and check photo_sort.log for the full file-by-file plan.
The log shows which date source was used for each file (EXIF / filename / mtime).

When satisfied, run for real. This COPIES files (originals are kept):

    python photo_sort.py --execute

Once verified and you no longer need the originals:

    python photo_sort.py --execute --move


COMMAND REFERENCE
------------------
  python photo_sort.py                    Dry run — preview only, no changes
  python photo_sort.py --execute          Copy files to destinations
  python photo_sort.py --execute --move   Move files (removes from source)
  python photo_sort.py -v                 Verbose: print every file on screen
                                          (full detail always in photo_sort.log)

Optional overrides (defaults are baked into the script):
  --source DIR       Source folder       (default: Z:\ARCHIWUM_IPHONE_BUCKET)
  --dest   DIR       Photos destination  (default: Z:\ARCHIWUM_IPHONE_PHOTOS)
  --videos DIR       Videos destination  (default: Z:\ARCHIWUM_IPHONE_VIDEOS)
  --screenshots DIR  Screenshots dest.   (default: Z:\ARCHIWUM_IPHONE_SCREENSHOTS)
  --other DIR        Other destination   (default: Z:\ARCHIWUM_IPHONE_OTHER)
  --log-file FILE    Log file path       (default: photo_sort.log in this folder)


RECOMMENDED WORKFLOW
--------------------
  Step 1.  pip install Pillow exifread pillow-heif hachoir   (once only)

  Step 2.  python photo_sort.py
           Read the summary — check counts look sensible.
           Open photo_sort.log to spot-check a few entries.

  Step 3.  python photo_sort.py --execute
           Files are COPIED. Source is untouched.

  Step 4.  Browse the four destination folders and spot-check filenames.
           Check the DUPLICATES\ subfolder in each destination.

  Step 5.  When happy, optionally delete the source or run with --move.


OUTPUT STRUCTURE
----------------
  Z:\ARCHIWUM_IPHONE_PHOTOS\
    2023\
      07\
        2023-07-14 18-32-05.heic
        2023-07-14 18-32-05-1.heic    <- edited version, same timestamp, different content
        2023-07-14 18-32-07.dng       <- RAW file
    DUPLICATES\
      2023-07-14 18-32-05(1).heic     <- byte-identical copy found in another source folder

  Z:\ARCHIWUM_IPHONE_VIDEOS\
    2023\
      07\
        2023-07-14 20-11-00.mov
        2023-07-14 20-11-00-1.mov     <- trimmed version of same video, different content
    DUPLICATES\
      ...

  Z:\ARCHIWUM_IPHONE_SCREENSHOTS\
    2023\
      2023-07-14 09-00-00.png         <- no month subfolder for screenshots
    DUPLICATES\
      2023-07-14 09-00-00(1).png      <- near-duplicate (metadata-stripped copy)

  Z:\ARCHIWUM_IPHONE_OTHER\
    2023\
      07\
        2023-07-14 19-00-00.jpg       <- downloaded / received image
    DUPLICATES\
      ...


DATE EXTRACTION — HOW IT WORKS
-------------------------------
The script tries these sources in order, using the first one that succeeds:

  1. EXIF DateTimeOriginal  — the moment the shutter fired (most accurate)
  2. XMP metadata           — used by Lightroom and iOS for PNG files
  3. Video creation date    — embedded in MOV/MP4 by the camera app
  4. Filename pattern       — e.g. IMG_20250418_220248, 2024-11-07 12.19.48, ...
  5. File modification time — last resort; least reliable, flagged in the log

The "Date extracted from" section of the summary shows how many files
fell back to each method.


APPLE FILTER — HOW IT WORKS
----------------------------
For image files (JPG, HEIC, PNG, TIFF, DNG, ...):
  The script reads the EXIF "Make" tag (camera manufacturer).
  If it contains "Apple" → ARCHIWUM_IPHONE_PHOTOS.
  If missing or anything else → ARCHIWUM_IPHONE_OTHER.

For video files (MOV, MP4, ...):
  No filter — all videos go to ARCHIWUM_IPHONE_VIDEOS.
  (iPhones do not embed a Make tag in video files.)

For screenshots:
  Detected via the XMP exif:UserComment field containing "Screenshot" in the
  structured rdf:Alt/rdf:li format — exactly what Windows Explorer shows as
  "Comments" in the file's Details tab. Screenshots go to
  ARCHIWUM_IPHONE_SCREENSHOTS regardless of the Make tag.


SUFFIX CONVENTIONS
------------------
Two different suffixes are used so you can tell at a glance what you are looking at:

  filename-1.jpg      Dash suffix — same timestamp, DIFFERENT content (> 2 kB apart).
                      Original + edited/trimmed version of the same photo or video.
                      Both files live in the normal YYYY\MM\ folder.

  filename(1).jpg     Parenthesis suffix — duplicate content.
                      Either byte-identical (same MD5) or a near-duplicate
                      (same timestamp, size within 2 kB — metadata-stripped copy).
                      Always lives in the DUPLICATES\ subfolder.


NOTES
-----
- The script never deletes files unless you use --execute --move.
- Running it twice on the same source is safe — already-copied files
  will be detected as duplicates on the second run.
- photo_sort.log is overwritten each run. Rename it if you want to keep it.
- If a photo has no seconds in its timestamp, the time becomes HH-MM-00.

================================================================================
