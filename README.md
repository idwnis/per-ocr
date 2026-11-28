# per-ocr

**A Claude Code skill that turns a scanned Persian book into a searchable PDF and keeps the original page layout.**

per-ocr takes a scan (a CamScanner PDF, phone photos or any image-only PDF). It writes a new vector PDF with real, selectable text. Pages, line breaks and line positions stay where they were. Page numbers, headings, footnotes and figures are kept too. The skew is straightened, and scanner badges and pen marks are removed.

<div dir="rtl">

### خلاصهٔ فارسی

این اسکیل اسکن یک کتاب یا متن فارسی را به PDF متنی و برداری تبدیل می‌کند. صفحه‌ها، شکست سطرها، جای هر سطر، شماره‌صفحه‌ها، تیترها، پانویس‌ها و تصویرها همان می‌مانند. متن قابل انتخاب و جست‌وجوست. کجی اسکن صاف می‌شود. نشان CamScanner و خط‌های دست‌نویس به‌طور پیش‌فرض حذف می‌شوند و هر دو قابل تنظیم‌اند. غلط‌های چاپی کتاب اصلاح نمی‌شوند.

اسکریپت‌ها کادر هر سطر را پیدا می‌کنند. Claude هر صفحه را فقط یک بار از روی یک تصویر کم‌حجم می‌خواند. بعد اسکریپت‌ها هر سطر را با B Nazanin در همان جا و با همان عرض می‌چینند. در آخر سطرهای «مشکوک» پیدا می‌شوند تا فقط همان‌ها دوباره خوانده شوند.

</div>

## How it works

```
scan ──prep──► line boxes + numbered low-res sheets (t01.png …)
                    │
          Claude reads each sheet once ──► text.txt (box, line kind, text)
                    │
      build ──► HTML laid out in scan pixels ──► Chrome print ──► vector downscale
                ──► ToUnicode repair ──► book_final.pdf
                ──► suspect-line check (scan vs render) ──► suspects_1.png
                ──► OCR cross-check (RapidOCR, optional) ──► wrong letters / dots / digits
```

- **Layout from measurement:** each style gets one font size: the median ratio between the measured box width and the natural text width. Full lines are justified with bounded word spacing plus `scaleX`. Baselines come from the ink profile and are deskewed with a per-page slope fit. Line pitch is evened within runs of body text.
- **Weight:** the glyph outlines are thickened, not stroked, so the text is stored only once.
- **Non-text elements:** they are either cropped from the scan (cleaned) or redrawn as SVG overlays. Horizontal rules are redrawn as vectors.
- **Token-lean:** one command per step, short summaries, and about 600 image tokens per page to transcribe. Re-reading is targeted: only lines whose word gaps don't match the scan, or whose letters disagree with an offline OCR, are shown again, all in one zoom image.
- **Fewer calls:** most of the token cost is the context being re-read on every call (about 97% in a 4-page test), so pages are transcribed in batches of 2–3 and zooms are batched.

## Install

```bash
git clone https://github.com/idwnis/per-ocr ~/.claude/skills/per-ocr
pip install pymupdf opencv-python numpy pillow fonttools
pip install "rapidocr[rtl]" onnxruntime    # optional: OCR cross-check for wrong letters (no tokens, offline)
```

You also need:
- **Google Chrome**, Chromium or Edge.
- Fonts: **B Nazanin** (`B-NAZANIN.TTF`), **Times New Roman** and **Vazirmatn** (headers, figures). Put them in the repo's [`fonts/`](fonts/) folder, or install them in `~/Library/Fonts` (macOS) or `~/.fonts` (Linux). Fonts in `fonts/` are used without installing them.

Then ask Claude Code something like:

> این PDF اسکن‌شده رو با per-ocr به PDF متنی تبدیل کن: ~/Downloads/scan.pdf

## Commands

The skill runs these for you. All commands are `python3 -E -P scripts/perocr.py …`.

| command | what it does |
|---|---|
| `prep <input> <work>` | Extracts the scans (PDF, an image or a folder of images), detects lines, figures and rules, and writes the transcription sheets |
| `build <work>` | Renders and finishes `book_final.pdf`, then lists suspect lines |
| `zoom <work> <page> <box> [<box> … <page>:<box>]` | Enlarged crops of one or more lines or regions in one image, for doubtful letters |
| `compare <work> 1,7` | Puts the scan and the output side by side |
| `proof <work> <page>` | Shows every line of a page, scan above render |
| `diff <work>` | Shows crops of what changed since the previous build |
| `fonts` | Lists the fonts in `fonts/` into `fonts/index.json` |

Per-book settings, such as the title, figure crops, vector headers or overlays and the options, live in `<work>/book.json`. See [references/book-json.md](references/book-json.md). The transcription format is in [references/transcription.md](references/transcription.md).

### Options
| option | default | effect |
|---|---|---|
| `remove_scanner_badge` | `true` | `false` keeps the scanner app's badge and its text |
| `remove_handwriting` | `true` | `false` pastes the handwriting regions you list and renders `{u}` underlines |

## Tested

These tests used an 11-page CamScanner chapter (the reference job this skill was built from):

- **Reproduction:** with the reference transcription and the `examples/fasl1` config, 7 of 11 pages are pixel-identical to the hand-made reference PDF. On the other 4, only the footnote rule sits about 1 pt higher or lower. The text layer is identical.
- **Transcription accuracy** (Claude reading sheets once, compared with the reference text):

  | page | sheet zoom | character error rate |
  |---|---|---|
  | p3 | 0.55 | 0.00% (1901 chars) |
  | p4 | 0.62 | 0.78% |
  | p9 | 0.50 | 0.96% |

  On p4 the miss was two skipped repeated words, and the suspect check flagged it. On p9 the misses were multi-level numbering order.
- **Suspect check:** it flagged 11 of 12 injected word errors, with 2–3 false alarms in 237 lines. On its own it does not catch a single wrong letter.
- **OCR cross-check** (4 pages, 96 lines, one error injected per line): it caught 93% of random wrong letters and 81% of realistic dot confusions (ب/ت/ن, ر/ز, س/ش, ک/گ). It flagged 3 correct lines. It does not catch one extra or missing letter.
- **Other input:** page images at a different resolution, with a visible page-edge shadow. They are normalised automatically, and the line boxes match the original detection.

## Limits

- Only tested on one book so far. `lines.py` thresholds are scale-normalised, but unusual layouts (two columns, tables, poetry) have not been tried.
- Figures are either cropped or redrawn by hand as SVG. There is no automatic vectorisation.
- PyMuPDF extracts «لا» in the wrong order. macOS Preview / PDFKit extracts it correctly.

## Layout

```
SKILL.md                 instructions Claude follows
scripts/perocr.py        CLI (prep / build / zoom / compare / proof / diff)
scripts/*.py, layout.js  pipeline modules
references/              transcription format, book.json, troubleshooting
fonts/                   drop .ttf/.otf files here (found before system fonts are needed)
examples/fasl1/          config + SVG overlays of the reference book
```

MIT License.
