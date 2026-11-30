# Troubleshooting and design notes

Read the section you need; these were each discovered the expensive way.

## Environment
- Run Python as `python3 -E -P`. `-I` hides user site-packages (pymupdf). Needs pymupdf, opencv-python,
  numpy, Pillow, fontTools. Not needed: reportlab, weasyprint, poppler, qpdf.
- Chrome/Chromium/Edge is found automatically (macOS app paths, then `google-chrome`, `chromium` on PATH).
- Fonts are searched in ~/Library/Fonts, /Library/Fonts, system font dirs, ~/.fonts, /usr/share/fonts and
  `per-ocr/fonts/` (subfolders too; the Latin font is loaded from there when not installed). Missing B Nazanin stops `prep`; missing Vazirmatn only affects headers/overlays.
- Tesseract is not used. (Its `fas` model is not installed by default; downloading it needs the user's OK.)

## Layout
- Pages are laid out in scan pixels with a matching `@page` size and scaled to the real page size with
  `show_pdf_page`. Scaling with a CSS transform printed wrong output — don't.
- Font size per style = median of (measured box width / natural text width). Full lines (`j`, `i`, `f`)
  first get word-spacing within [-0.07, 0.22] em, then scaleX. Short lines and headings get scaleX only,
  otherwise word gaps open up.
- Baseline = row of maximum ink inside the box. Deskew: slope of every full line, linear fit of slope vs y,
  every baseline moved to a common x; then line pitch is evened inside each run of body text.
- Measured on a light scan (book of 300 pages, 4 random pages): B Nazanin at +0.0068 rendered far too heavy,
  at 0 still heavy; −0.006 matched by eye and by stroke measurement (scan 1.55 px, render 1.65 px).
  Thinning only removes about half as much as the formula predicts, hence the iterative calibration.
- B Nazanin lacks U+0654 (ٔ) and bullets (U+2022, U+25CF): Chrome drew them from a fallback font (boxes,
  odd sizes). NFC does not compose ه+ٔ (ۀ decomposes to ە+ٔ), so build maps it explicitly.
- Never use `-webkit-text-stroke` for weight: the text gets stored twice. Weight comes from `embolden.py`.
- A line drawn too wide/narrow: its box probably includes a pen mark or speck → `box_override`, or a
  wrong kind (`r` vs `j`).
- Different glyph size on another book: `prep` prints `glyph scale`; all detection thresholds scale with it.
  If lines merge or split badly, set `lines.scale` by hand (e.g. 1.3) and re-run `prep`.
- Rules (`R#`) are drawn level at the deskewed height of their centre.
- A line box ends short of the print on the right: ink beyond `lines.right_margin` is taken back only while
  it continues the line. Very faint ink at a blurred page edge, or a page-edge shadow over the text, still
  cuts it → `box_override` `x1`.
- Line boxes come from `lines.json`, written by `prep`. A work folder prepared before a change to line
  detection keeps its old boxes. Don't re-run `prep` on a transcribed folder without checking that the box
  numbers still match.
- Running head wrong or missing on single pages (curled or blurred bar) → `header.pin`; page numbers off from
  some page on → `header.page_offset` map (see book-json.md).
- Contents rows (`t`/`T`): the leader is the widest hole in the row's text above the dots. `no dot leader
  found` → too few dots or a very short leader; transcribe that row as `x`.

## Tests
- `python3 -E -P tests/test_layout.py` — line detection, running head, contents rows, footnote-rule warning,
  fallback signs, on synthetic pages. Run it after changing `scripts/`.
- `python3 -E -P tests/test_ocrcheck.py` — OCR cross-check comparison rules (and one Tesseract call when it
  is installed).

## Typeface
- Default body face is B Nazanin. Automatic typeface detection was tried (render transcribed lines in all
  518 Persian designs, correlate with the scan) and dropped: on a second scan of the same book a heavy
  display face tied with B Nazanin. Set `fonts.body` by hand when a book uses another face.

## Text layer
- Chrome writes Arabic presentation forms into ToUnicode; `finish.py` maps them back with NFKC
  (`ToUnicode fixed N` in the build summary). macOS Preview/PDFKit extracts correct text; PyMuPDF
  reorders «لا» (known PyMuPDF limitation, not a bug in the PDF).

## Checking
- `suspects` = lines whose column-ink correlation with the scan is ≥0.25 below the page median, or whose
  scaleX deviates strongly from the style median. Measured: 11 of 12 injected word errors found, 2–3
  false alarms in 237 lines. A bold line in the scan rendered regular is also flagged (use `{b}`/`S`).
- `ocr` suspects (scripts/ocrcheck.py): Tesseract (`fas`, one line per image, crop enlarged 2x) reads each
  Persian line box; transcription and OCR are compared as letter streams with spaces, ZWNJ, diacritics,
  punctuation and letter variants folded. Only 1–2 letter substitutions count, and only on words Tesseract
  read with confidence ≥ 70 (`MIN_CONF`). Measured on 17 pages / 319 lines of a 150 dpi book: 83% of random
  wrong letters and 84% of dot confusions caught, 13% of correct lines flagged (confidence ≥ 80: ~74%
  caught, 6% flagged). RapidOCR, used before, caught 29% on that book (no usable reading for 57% of lines).
  Tried and dropped: single extra/missing letters; using the OCR as a first draft (Tesseract got 46% of
  lines wrong, whole lines skipped, poor ZWNJ — Claude would rewrite about half of every page).
  Model: `fas.traineddata` from github.com/tesseract-ocr/tessdata_best in `per-ocr/tessdata/` (or the
  TESSDATA_PREFIX / system tessdata folder). Cache `<work>/ocr.json` from RapidOCR is re-read automatically.
- `letters:` warnings: Arabic yeh/kaf/teh marbuta/tatweel, Arabic-Indic digits or Latin digits in a Persian
  line. They look identical on a sheet but break search; `build` never changes them by itself.
- `diff` compares `previous.pdf` (saved automatically by each build) with the new output.
