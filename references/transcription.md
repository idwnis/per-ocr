# text.txt format

One section per page, in page order:

```
@<page>
<box> <kind> <text>
```

`<box>` is the blue number in front of the line on `tNN.png`. Every box needs a line: mark boxes that are not
printed text with `skip` (header bars — drawn as vectors from `book.json → header` —, pen marks, stains), so
`build` can warn about boxes you forgot. Boxes inside a figure cropped with `F# img` and specks need nothing.
Note each page's printed page number once, to set `header.page_offset`. Lines starting with `#` are comments.

## Line kinds

| kind | meaning | how it is placed |
|---|---|---|
| `j` | full justified body line | right margin → left margin, word spacing then scaleX |
| `i` | full line with first-line indent | indent → left margin |
| `r` | last/short body line (ragged) | from right margin, natural width |
| `ir` | short indented line (one-line paragraph, list item) | from indent |
| `S` | sub-heading (bold body font) | from right margin |
| `H` | heading on a grey band | from right margin |
| `B` | heading with the square bullet | from right margin |
| `f` | Persian footnote | at its box |
| `L` | Latin (LTR) footnote / line | at its box, Times New Roman |
| `x` | free line placed exactly in its box: running head, page number, centred title, caption | at its box |
| `X` | same, bold | at its box |
| `t` | contents row: `<box> t <title> ~~ <page number>` (also lists of figures) | title and number where the scan has them; dot leader redrawn |
| `T` | same, bold (chapter rows) | same |
| `img` | crop this box from the scan (formula, logo, signature, ornament) | at its box |
| `skip` | not printed text on purpose (header bar, pen mark, stain, text an overlay draws); no text after it | not rendered |

Non-line elements: `F<n> img` crops figure region F<n> (green on the sheet); `R<n> rule` draws rule
R<n> (orange) as a level vector line — use it for footnote separators, not for pen underlines or the running
head's own lines. `build` warns when a rule sits just above a footnote and has no `R<n> rule`.

## Inline markup
- `[[Latin text]]` Latin run inside a Persian line (Times New Roman, isolated LTR): `است [[(Selznik, 1966, p. 352)]].`
- `^۱^` superscript (footnote reference).
- `{gap}` fixed space after a list number: `۱-{gap}سطح سازمانی: ...`
- **2+ spaces** in an `x`, `X`, `L` or `f` line split it into pieces, each placed at its own spot in the scan
  (running head and page number, several footnotes on one line): `0 x ۸۶   مدیریت منابع انسانی پیشرفته`,
  `24 L 1. Torrington   2. devolution`. Write the pieces in reading order (RTL: rightmost first).
- Bullets: write `•` for any round bullet (●, small grey dot); it is drawn in the Latin face because
  B Nazanin has no bullet glyph.
- Signs B Nazanin lacks: type what is printed (`□`, `▫`, long dashes `–` `—`); they are taken from the Latin face.
- `{b}...{/b}` bold words inside a body line (whole bold lines: use `S`).
- `{u}...{/u}` underline; only rendered when `remove_handwriting` is false (pen underlines).

## Accuracy notes
- Write Persian characters: ی (U+06CC) and ک (U+06A9), Persian digits ۰–۹, ZWNJ (U+200C) where the print
  shows a half-space (می‌شود، سازمان‌ها، به‌طوری). Keep the book's own spacing and spelling.
- Multi-level numbers are written parent first in logical order: subsection 1 of section 2 is `۲-۱-`.
  On the page it can look reversed; decide from the section structure, not from the visual order.
  The suspect check cannot see swapped digits.
- Repeated words are easy to skip («افراد در سازمان در قالب»): the suspect check usually catches it.
- Punctuation at a line end (، vs .) is small at sheet resolution: zoom when the sentence is ambiguous.
- Kinds: a line that reaches both margins is `j`/`i` even if it ends a paragraph. Indents (paragraph starts,
  bullet items) are corrected by `build` (`layout.auto_indent`), so `j` vs `i` needs no zooming.
- `هٔ` may be typed with U+0654; it is written as `ۀ` when the font lacks U+0654 (same text when searched).
