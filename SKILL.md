---
name: per-ocr
description: Rebuild a scanned Persian (Farsi) book, chapter or document as a clean, searchable vector PDF that keeps the scan's exact layout — same pages, line breaks, line positions, page numbers, headings, footnotes and figures — with the text retyped by OCR, deskewed, and scanner badges / pen marks removed. Use whenever the user has a scanned or photographed Persian/Arabic-script PDF or page images (CamScanner, phone photos, scanner output) and wants OCR, a "text PDF", a retyped/rebuilt/clean copy, searchable or selectable text, or to "convert the scan to text with the same layout" — even if they don't say "OCR" or "per-ocr".
---

# per-ocr

Scan → per-line boxes → you transcribe each page once → scripts rebuild every line in B Nazanin at
its measured position and width → Chrome prints → vector PDF. The scripts are finished and tested;
**run them, don't read or rewrite them**. All of them print a few summary lines only.

```bash
PO=~/.claude/skills/per-ocr/scripts/perocr.py   # run as: python3 -E -P "$PO" ...  (-E -P, not -I: needs user site-packages)
```

## Workflow

1. **Prep** — `python3 -E -P "$PO" prep "<input.pdf|image|folder>" <work>`
   Prints page count, lines per page, figure regions `F#` and rules `R#`. Writes `t01.png…` sheets.
   Fonts (from `per-ocr/fonts/` or the system): body B Nazanin (`B-NAZANIN.TTF`, else `BNazanin.ttf`),
   Latin Times New Roman, headers/figures Vazirmatn Medium/Bold. Needs Google Chrome. It says what is missing.
   Only change `fonts.body` in `book.json` when the user says the book uses another face.

2. **Transcribe** — open each `<work>/tNN.png` **once** and append its section to `<work>/text.txt`.
   Work in batches: read 2–3 sheets in parallel in one message, then write all their `@` sections with one
   Write/Edit. Every tool call re-reads the whole conversation, so the number of calls is the main cost.
   Format, line kinds and markup: `references/transcription.md` (read it before the first page).
   ```
   @3
   15 H تعریف سازمان
   16 i سازمان سیستم اجتماعی است که مرزهای نسبتاً مشخصی دارد و ...
   R0 rule
   ```
   - Copy the book exactly, typos and odd spellings included (e.g. «ژرفا‌اندیشی», «Selznik»). Never correct.
   - Boxes that are not printed text (header bars, pen marks, stains, text drawn by an overlay) get `<box> skip`,
     so the numbering stays visibly in step. Boxes inside a figure you crop (`F# img`) and tiny specks need nothing.
   - Check the box number against the sheet for every line, especially after a skipped box: one slip shifts
     every later line of the page into the wrong box.
   - Unsure about a letter, dot, ZWNJ (نیم‌فاصله), tanvin or digit? Note the box and carry on; at the end of the
     batch run one `python3 -E -P "$PO" zoom <work> <page> <box> <box> 2:<box> ...` — all doubtful lines enlarged in
     ONE image (~150 tokens per line). Don't reopen whole pages.
   - **Handwriting** (underlines, brackets, margin marks): don't transcribe it. When a pen mark may hide
     printed text (e.g. a period under a hand-drawn parenthesis), zoom, write your best guess, and list it
     for the final report. Add each mark to `book.json → handwriting` (page + scan-pixel box + note).

3. **Configure** — edit `<work>/book.json`: `title`, figures, optional vector header/overlays, options.
   Weight is automatic (`embolden.body: "auto"`): the first build measures the stroke thickness of the scan
   against the render, recalibrates (up to 2 extra renders, can go negative = thinner) and keeps it in
   `<work>/weight.json`. Delete that file to re-measure; set a number in `book.json` to pin it.
   Defaults remove the scanner badge and handwriting (`options.remove_scanner_badge`, `options.remove_handwriting`).
   Running heads with the black-bar banner: set `header` (titles + `page_offset`; both can change from a given
   page on, for new chapters and for scans that skip or repeat pages); everything else is measured on the scan
   and drawn as vectors (`header.pin` fixes single pages). Other running heads: `x` lines (+ `R# rule`).
   Contents pages: line kind `t` / `T`, not `x`.
   Non-text elements: `F# img` in text.txt crops them from the scan (cleaned); or draw them as SVG overlays.
   Reference: `references/book-json.md`.

4. **Build** — `python3 -E -P "$PO" build <work>` → `<work>/book_final.pdf` (~5 s for 10 pages). It prints warnings and
   **suspect lines** (word gaps/widths that disagree with the scan: missing, extra or wrong words).
   It also fixes line kinds by itself: `auto-indent` lists j↔i / r↔ir corrections taken from where each
   line starts in the scan; `not in body font` warnings name characters B Nazanin lacks (ه+ٔ is turned into
   ۀ; bullets, □ and long dashes are drawn in the Latin face automatically; anything else needs another
   spelling). A `rule sits just above the footnote` warning means a separator line is missing from text.txt.
   `letters:` warnings name Arabic code points (ي ك ٣ …) or Latin digits in Persian lines: retype them.
   `no text for N boxes` lists boxes you left out: transcribe them or mark them `skip`. `box K is a speck but
   has text` means the box numbers shifted on that page: renumber from that line on.
   **OCR cross-check** (when `tesseract` and its Persian model `fas` are installed): each line is also read by
   Tesseract, and a 1–2 letter disagreement on a word it read confidently adds the line to the suspects as
   `ocr «your word»≠ocr«what it read»` (caught 83–84% of one-letter errors in tests, ~13% of lines flagged when
   the text was right). The OCR is the weaker reader (about 1 in 2 of its lines has an error of its own):
   never copy its text, only look.
   Check all `ocr` suspects with the single `zoom` command that `build` prints; for the others view
   `suspects_N.png` (scan above render per line). Fix `text.txt`, build again (OCR results are cached).
   Still not caught: a wrong multi-level number order — that is why step 2 matters.

5. **Look once** — `python3 -E -P "$PO" compare <work> 1,7 --scale 0.5` for 2–3 representative pages (first page, a page
   with a figure/footnote). After later edits use `python3 -E -P "$PO" diff <work>` (crops of changed regions only)
   instead of re-viewing pages. `python3 -E -P "$PO" proof <work> <page>` gives a full line-by-line sheet if really needed.

6. **Report** to the user: output path, pages, suspects left, every handwriting guess, and anything
   that is still approximate (figures cropped instead of redrawn, fonts substituted).

## Token budget (why the workflow looks like this)
- A sheet at the default 0.55 zoom costs ~600 image tokens; 0.5–0.62 gave 0–1% character errors in tests.
  Re-reading pages, full-page comparisons and full proof sheets are what used to burn tokens.
- Fewer calls beat shorter output: a 4-page test used 32 API calls whose context re-reads were ~97% of the
  tokens. Batch sheets, batch zooms, combine an edit and the rebuild in one message.
- Don't print scripts, `lines.json`, `ocr.json`, font lists or the HTML; the summaries say everything needed.
- When the layout looks wrong, read `references/troubleshooting.md` before experimenting.
