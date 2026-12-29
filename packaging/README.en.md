# DocExtract · 智文识别

[简体中文](README.md) · Windows x64 · 0.7.0 preview

DocExtract manages PDF files and images on your PC. It extracts usable PDF text first and runs local PP-OCRv5 models on scanned pages. Compare lines with the original, review low-confidence results, correct the text and export selected pages to TXT or Word. CSV includes only confirmed fields.

**Validation status** Real scanned pages were tested in the development environment. The portable runtime loaded and imported an image. A Visual Studio telemetry alert interrupted the portable OCR test. Its origin and payload are unconfirmed. Use non-sensitive samples only. Full offline operation and clean-machine compatibility have yet to be verified.

## Windows preview

Extract the complete archive into a writable folder and double-click 智文识别.exe. Keep all folders alongside the launcher. It uses Windows .NET Framework 4.x and includes a Python 3.12 runtime.

1. Import PNG, JPEG or PDF files. Press Ctrl+R to recognize text. Limits are 1 GiB per file and 2,000 pages per PDF.
2. Press F4 to review a line, Ctrl+Shift+A to select a region and Ctrl+S to save corrections. Check OCR output before relying on it.
3. Use Ctrl+E to export outside the internal data directory. Create a full ZIP backup from the File menu before upgrading. The database, copies and backups are unencrypted.

## Run from source

Use Windows x64 and Python 3.12. The pinned dependency list describes the development environment. Clean installation is pending verification. Supply trusted copies of PP-OCRv5_mobile_det and PP-OCRv5_mobile_rec in matching subdirectories of models/official_models. Both require inference.json, inference.yml and inference.pdiparams. Models are excluded from the source repository. The app does not download them automatically.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\启动智文识别.cmd
```

Create .tmp, set TEMP and TMP to that directory and PYTHONPATH to src. Run the project interpreter with -m unittest discover -s tests/unit. See packaging/portable.py and packaging/archive.py for build steps. Local package metadata is listed in docs/third_party.md.
