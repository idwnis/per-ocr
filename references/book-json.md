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
 "embolden": {"body": 0.0068, "head": 0.0175, "latin": 0},   // outline growth (em); latin 0 = font as is
 "lines": {"scale": "auto", "block": 41, "c": 22, "right_margin": 0.945},
 "layout": {"indent": "auto", "run_gap": "auto", "full_line": "auto", "wide_box": "auto",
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

Weights depend on the scan as much as on the book: a dark, high-resolution scan needed body 0.016,
head 0.026, latin 0.03. `build` regenerates the emboldened fonts by itself whenever `fonts` or
`embolden` change. To choose, compare one line of the scan with renders at 2–4 values.

## Options
- `remove_scanner_badge` (default true): false copies the scanner app's badge image and its text
  (e.g. "CamScanner") to the same place on each page.
- `remove_handwriting` (default true): rebuilt text never contains pen marks; inside image crops the
  `handwriting` boxes are whitened. false pastes each `handwriting` box from the scan (multiply blend)
  and renders `{u}` underlines. Keep boxes tight, they also contain printed ink.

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
forces it. `titles` overrides the running title per page (new chapter). Give `"pages": {"2": [y_centre,
ornament_edge_or_null, number_x, title_x, ornament_x_odd]}` only to pin values by hand
(examples/fasl1 does, to reproduce its reference exactly). Measured against those hand-tuned values:
edge ±5px, number ±6px, title ±3px (one page 11px), bar height ±4px.
Don't transcribe the header's line boxes. Books with another running-head design: transcribe it as
`x` lines + `R# rule`, or crop it with `F# img`.

## Layout knobs (rarely needed)
- `box_override` `"page:box": {"x0":…, "x1":…}` — trim a line box that swallowed a pen mark or speck.
- `lines.right_margin` — components right of this fraction of the width are ignored (marginal notes);
  set `null` for books whose text reaches the right edge of the scan. Re-run `prep` after changing `lines`.
- `layout.*` "auto" values come from the book (indent = median indent, run_gap = 1.34 × line pitch,
  full_line = 0.574 × column width, wide_box = 0.402 × column width). Pin them to reproduce a past result.
