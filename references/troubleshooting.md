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
- Never use `-webkit-text-stroke` for weight: the text gets stored twice. Weight comes from `embolden.py`.
- A line drawn too wide/narrow: its box probably includes a pen mark or speck → `box_override`, or a
  wrong kind (`r` vs `j`).
- Different glyph size on another book: `prep` prints `glyph scale`; all detection thresholds scale with it.
  If lines merge or split badly, set `lines.scale` by hand (e.g. 1.3) and re-run `prep`.
- Rules (`R#`) are drawn level at the deskewed height of their centre.

## Typeface detection (`font`)
- Renders up to 14 plain j/i lines (and S/H/B lines for headings) in each distinct Persian design of
  `fonts/index.json` (renamed copies share a glyph hash and are tested once), right-aligned at the box width,
  and scores blurred-ink correlation with the deskewed scan line. Stage 1: all designs, 6 lines; stage 2: top 6.
- Weight: outline growth whose ink ratio (render / Otsu-binarised scan) reaches 0.373, the ratio of the
  hand-tuned reference (B Nazanin + 0.0068 em). Scan blur shifts it; if strokes look thin/heavy in
  `compare`, set `embolden.body` by hand (0.004–0.012 typical).
- Reference book: body → B Nazanin at 0.0068 em (same as hand-tuned); headings → B Nazanin Bold.
  Margin to the runner-up (B Mitra) was 0.03; a margin under 0.01 means "look at it".
- A font that fails to load in Chrome is isolated and skipped.

## Text layer
- Chrome writes Arabic presentation forms into ToUnicode; `finish.py` maps them back with NFKC
  (`ToUnicode fixed N` in the build summary). macOS Preview/PDFKit extracts correct text; PyMuPDF
  reorders «لا» (known PyMuPDF limitation, not a bug in the PDF).

## Checking
- `suspects` = lines whose column-ink correlation with the scan is ≥0.25 below the page median, or whose
  scaleX deviates strongly from the style median. Measured: 11 of 12 injected word errors found, 2–3
  false alarms in 237 lines. A bold line in the scan rendered regular is also flagged (use `{b}`/`S`).
- `diff` compares `previous.pdf` (saved automatically by each build) with the new output.
