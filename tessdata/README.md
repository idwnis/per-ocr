# tessdata

Optional. Put Tesseract's Persian model here for the OCR cross-check in `build`:

```bash
curl -L -o fas.traineddata https://github.com/tesseract-ocr/tessdata_best/raw/main/fas.traineddata
```

Git ignores everything in this folder except this file. A `fas.traineddata` in the `TESSDATA_PREFIX`
folder or in the system tessdata folder (`tesseract --list-langs` shows `fas`) works too.
The `tesseract` program itself: `brew install tesseract` (macOS) or `apt install tesseract-ocr` (Linux).
