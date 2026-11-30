# book.json

`prep` writes a minimal file; everything missing falls back to the defaults below
(`scripts/common.py → DEFAULTS`). Coordinates are **scan pixels** of `pNN.png` (the numbers on the sheets
are scaled by the sheet zoom; use `lines.json` or `zoom` crops to get exact values).

```jsonc
{
 "title": "PDF title metadata",
 "language": "fa",
 "input": "/abs/path/input.pdf",          // used by compare
 "options": {"remove_scanner_badge": true, "remove_handwriting": true},
 "fonts": {"body": ["B-NAZANIN.TTF", "BNazanin.ttf"], "head": null, "latin": "Times New Roman",
           "banner": ["Vazirmatn-Medium.ttf", "Vazirmatn-Bold.ttf"]},
 "embolden": {"body": "auto", "head": "auto", "latin": 0},   // outline growth (em, <0 thins); latin 0 = font as is
 "lines": {"scale": "auto", "block": 41, "c": 22, "right_margin": 0.945},
 "layout": {"indent": "auto", "auto_indent": true, "run_gap": "auto", "full_line": "auto", "wide_box": "auto",
            "word_spacing": [-0.07, 0.22], "rule_width": 1.6, "rule_color": "#333", "text_color": "#111"},
 "header": null,
 "overlays": {"7": ["fig1-1.svg"]},
 "box_override": {"3:15": {"x0": 835}},
 "erase": [[7, 100, 140, 300, 200]],
 "handwriting": [{"page": 3, "box": [400, 1095, 620, 1175], "note": "pen ) after می‌کند; period assumed"}],
 "crop_levels": [70, 215]
}
```

`fonts.body` is a file name or a list (first one found). `fonts.head` is used for kinds S/B/H/X
(null = body face, emboldened by `embolden.head`). Names are searched in `per-ocr/fonts/` and the
system font folders. Change them only for a book set in another face.

Weights depend on the scan as much as on the book (a light scan needed body −0.006, a dark high-resolution
one 0.016). `body: "auto"`: the first build measures the mean stroke thickness (2 × ink area / outline length,
ink threshold halfway between paper and ink) of the `j`/`i` lines in the scan and in the render, sets
`body += (scan − render) / (2 × body px)` (clamped to −0.008…0.03), re-renders until the change is < 0.0015
(at most 2 extra renders) and stores the result in `<work>/weight.json`; later builds reuse it. Delete
weight.json to re-measure (e.g. after changing `fonts.body`). `head: "auto"` = body + 0.0107. A number pins
either weight. `build` regenerates the emboldened fonts by itself whenever `fonts` or `embolden` change.

## Options
- `remove_scanner_badge` (default true): false copies the scanner app's badge image and its text
  (e.g. "CamScanner") to the same place on each page.
- `remove_handwriting` (default true): rebuilt text never contains pen marks; inside image crops the
  `handwriting` boxes are whitened. false pastes each `handwriting` box from the scan (multiply blend)
  and renders `{u}` underlines. Keep boxes tight, they also contain printed ink.
- `check.ocr` (default `"auto"`): Tesseract letter cross-check in `build` when `tesseract` and its `fas` model are installed;
  `true` also prints a note when it is missing, `false` turns it off. Results are cached in `<work>/ocr.json`
  per line box (delete it after changing the scans).

## Figures and decorations
- Simplest: `F<n> img` (or `<box> img`) in text.txt → cleaned crop at the same place. `crop_levels`
  maps [black, white] scan values to [0, 255]; `erase` whitens rectangles inside crops (stains, pen).
- Vector: an SVG fragment file in the work folder listed under `overlays` → inserted into that page's
  SVG layer (scan-pixel coordinates; a nested `<svg x y width height viewBox>` is fine). Classes available:
  `.ch` (Banner bold), `.cap` (caption), `.c1/.c2` (white Banner on dark), font families `Banner`,
  `Body`, `Head`. See `examples/fasl1/fig1-1.svg` and `chapter.svg`.
  Don't transcribe the text boxes covered by a crop or an overlay.

## header (vector running head)
```json
"header": {"style": "banner", "even_title": "فصل سوم: انسان‌گرایان در مدیریت",
           "odd_title": "تئوری‌های سازمان و مدیریت پیشرفته", "page_offset": 121,
           "titles": {"5": "فصل چهارم: ..."}, "skip": [1]}
```
Black bar + ornament + white title + page number (`page + page_offset`, Persian digits). Position,
side (title left = even-type), ornament, number and title x are **measured on each scan**
(`scripts/header.py`); pages without a bar (chapter openers) are left empty automatically, `skip`
forces it. `titles` overrides the running title of single pages.

`page_offset`, `even_title` and `odd_title` are one value, or `{"<first page>": value}` applying from that
page on (pages are PDF page numbers):
```json
"even_title": {"1": "فصل اول؛ کلیات", "36": "فصل دوم؛ ..."},
"page_offset": {"1": 0, "36": 1, "126": 2, "197": 1}
```
Use the offset map when the scan leaves out blank pages (offset goes up) or has a page twice (goes down):
check the printed number at each chapter start and on the last page.

Coordinates by hand are `[y_centre, ornament_edge_or_null, number_x, title_x, ornament_x_odd]`
(null edge = odd-type page). `"pin": {"111": [...]}` fixes single pages the measurement misses or gets wrong;
all other pages are still measured. `"pages": {"2": [...]}` switches measurement off for the whole book
(examples/fasl1 does, to reproduce its reference exactly). Measured against those hand-tuned values:
edge ±5px, number ±6px, title ±3px (one page 11px), bar height ±4px.
Don't transcribe the header's line boxes. Books with another running-head design: transcribe it as
`x` lines + `R# rule`, or crop it with `F# img`.

## Layout knobs (rarely needed)
- `box_override` `"page:box": {"x0":…, "x1":…}` — trim a line box that swallowed a pen mark or speck.
- `lines.right_margin` — ink right of this fraction of the width is ignored (marginal notes) unless it
  continues a line that reaches it; `null` keeps all of it. Re-run `prep` after changing `lines`.
- `layout.auto_indent` (default true): body lines whose right edge sits 0.3–3 line pitches inside the
  page's right margin (fitted over the page, so residual tilt is ignored) become `i`/`ir`; `i`/`ir` lines at
  the margin become `j`/`r`. Each change is listed after `auto-indent:`. Set false to keep kinds as typed.
- `layout.*` "auto" values come from the book (indent = median indent, run_gap = 1.34 × line pitch,
  full_line = 0.574 × column width, wide_box = 0.402 × column width). Pin them to reproduce a past result.
