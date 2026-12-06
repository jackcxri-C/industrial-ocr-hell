# Data Ethics, Privacy & Scene Compliance Policy

`Industrial-OCR-Hell` is engineered from day one to ensure zero leakage of personal privacy, geolocation metadata, upstream third-party confidential data, or private factory secrets.

## 1. Strict Public & Non-Confidential Scene Sourcing
All real-world photographs included in `data/images/` (`v0.1` release: `hell_0001` – `hell_0012`) originate exclusively from:
- Publicly released, non-confidential industrial abatement cabinets, pneumatic actuators, stainless dampers, and piping sub-assemblies from the maintainer's open MATC equipment catalog (audited at 1:1 resolution to exclude third-party OEM brands, certificates, and customer plant scenes).
- Publicly accessible municipal/outdoor infrastructure (e.g., roadside water meters, public fire hydrants, utility cabinets).
- Intentionally authored synthetic/mock handwritten inspection logs created on blank paper specifically for benchmarking.

**Strictly Prohibited**:
- Photographs taken inside restricted customer facilities or employer production lines without explicit public-release authorization.
- Plates displaying personal names, phone numbers, private addresses, QR codes tied to private accounts, third-party confidential certificates, or proprietary process recipes.

## 2. Mandatory Pixel-Level EXIF & GPS Scrubbing (`tools/ingest.py`)
Raw camera and phone images routinely embed sensitive EXIF tags, including exact GPS coordinates (`GPSInfo`), capture timestamps, lens serials, and device models.

1. **Gitignored Raw Dropzone**: Uncleaned originals are placed only in `data/raw_drop/`, which is blocked by `.gitignore` so raw files are never committed.
2. **Pixel-Buffer Re-encoding**: `tools/ingest.py` applies `ImageOps.exif_transpose()` to preserve visual orientation, resizes the longest edge to `<= 1600px`, copies raw `RGB` pixel bytes into a brand-new `PIL.Image` buffer (`Image.frombytes`), and re-encodes a clean JPEG (`hell_XXXX.jpg`) with **zero EXIF, GPS, XMP, or ICC metadata**.
3. **Automated Verification**: `tests/test_pipeline.py` injects synthetic GPS coordinates into raw test images and asserts that `Image.open(...).getexif()` is completely empty after ingestion.

## 3. Takedown & Reporting
If you believe any sample in this repository inadvertently contains sensitive information, please open an issue specifying the `hell_XXXX` ID so it can be audited and removed immediately.
