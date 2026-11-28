# fonts/

**No fonts are included in this repository**: most Persian fonts may not be redistributed. Get them
yourself (see below) and either install them or put them here. Everything in this folder except this
README is ignored by git, so fonts you add stay local.

Put `.ttf` / `.otf` files here (subfolders are fine). per-ocr searches this folder before the system font
folders, so fonts placed here work without installing them.

Used by default (names can be changed in `book.json → fonts`):

| role | file |
|---|---|
| body text | `B-NAZANIN.TTF` (fallback `BNazanin.ttf`) |
| Latin text | `Times New Roman.ttf` (or installed system font) |
| headers / figures | `Vazirmatn-Medium.ttf`, `Vazirmatn-Bold.ttf` |

Where to get them:
- **Vazirmatn** — free (SIL Open Font License): https://github.com/rastikerdar/vazirmatn/releases
- **Times New Roman** — ships with macOS and Windows; on Linux any installed copy is found.
- **B Nazanin** — its license does not clearly allow redistribution, so it is not shipped here; install
  it from a copy you are entitled to use.

For a book set in another face, add it here and set e.g. `"fonts": {"body": "B Lotus_0.ttf"}`.

`index.json` lists every font here (family, weight, Persian/Latin coverage, duplicate designs). It is
rebuilt with `perocr.py fonts`.
