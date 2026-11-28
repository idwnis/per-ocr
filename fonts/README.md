# fonts/

Put `.ttf` / `.otf` files here (subfolders are fine). per-ocr searches this folder before the system font
folders, so fonts placed here work without installing them.

Used by default (names can be changed in `book.json → fonts`):

| role | file |
|---|---|
| body text | `B-NAZANIN.TTF` |
| Latin text | `Times New Roman.ttf` (or installed system font) |
| headers / figures | `Vazirmatn-Medium.ttf`, `Vazirmatn-Bold.ttf` |

For a book set in another face, add it here and set e.g. `"fonts": {"body": "B Lotus_0.ttf"}`.

`index.json` lists every font here (family, weight, Persian/Latin coverage, duplicate designs). It is
rebuilt automatically when files change, or with `perocr.py fonts`. `perocr.py font <work>` uses it to
find which of these fonts a scanned book was set in.

Before committing a font to this public repo, check that its license allows redistribution.
