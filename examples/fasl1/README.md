# Example: reference chapter (11 pages)

`book.json` with a vector "banner" running head, the chapter opener (`chapter.svg`, page 1), and
figure 1-1 redrawn as SVG (`fig1-1.svg`, page 7). The layout values, the stroke weights (`embolden`) and
`auto_indent: false` are pinned to reproduce the reference PDF exactly; remove `embolden` and
`auto_indent` when reusing it for another book so both are measured on its scan. The book's text (`text.txt`) is not included (copyright).

To reuse: copy these files into a work folder after `prep`, adjust `input` and the header coordinates.
