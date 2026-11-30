<div align="center">

# per-ocr

### Persian OCR that keeps the page layout · OCR فارسی با حفظ صفحه‌آرایی

**Turn a scanned Persian (Farsi) book into a clean, searchable, vector PDF that looks the same as the original scan.**

**کتاب یا جزوهٔ اسکن‌شدهٔ فارسی را به PDF متنی، قابل جست‌وجو و برداری تبدیل کنید، با همان صفحه‌آرایی اسکن اصلی.**

[![Claude Code Skill](https://img.shields.io/badge/Claude_Code-Skill-D97757?logo=anthropic&logoColor=white)](https://docs.claude.com/en/docs/claude-code/skills)
[![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Linux-lightgrey)](#requirements)
[![Language](https://img.shields.io/badge/Language-Persian%20%2F%20Farsi-blue)](#فارسی)

[English](#english) · [فارسی](#فارسی) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Accuracy](#accuracy) · [FAQ](#faq)

</div>

---

<a id="english"></a>

## Overview

**per-ocr** is a [Claude Code](https://docs.claude.com/en/docs/claude-code) skill for **Persian OCR** (Farsi OCR). It reads a scanned Persian book, chapter or document (a CamScanner PDF, phone photos, scanner output or any image-only PDF) and writes a new **vector PDF with real, selectable and searchable Unicode text**.

Most OCR tools add an invisible text layer on top of the scan image or output plain text with no layout. per-ocr retypes every line instead. Each line is set in B Nazanin at the position and width it has in the scan, so the result is a clean, typeset PDF that matches the original page.

| Kept as in the scan | Cleaned up |
|---|---|
| Pages, line breaks and line positions | Skew is straightened (per-page deskew) |
| Page numbers, running heads and headings | Scanner badges (CamScanner) are removed |
| Footnotes, horizontal rules and figures | Handwriting and pen marks are removed |
| The book's own spelling, typos included | Stains and specks are left out of the text |

Both clean-up options can be switched off. The book's text is never "corrected": typos and unusual spellings are copied as printed.

## Features

- **Layout-preserving OCR for Persian and Arabic script.** Line boxes are measured on the scan, and every line is rebuilt at the same place and width.
- **Vector output.** The text is real text, not an image. It can be selected, copied, searched and indexed, and it stays sharp at any zoom.
- **Accurate transcription.** Claude reads each page once from a low-resolution sheet. Character error rate in tests was 0–1%.
- **Automatic error detection.** Suspect lines (word gaps or widths that don't match the scan) are flagged. An optional offline OCR cross-check with Tesseract flags wrong letters, dots and digits.
- **Measured typography.** Font size, justification, baseline, line pitch and stroke weight are all measured from the scan.
- **Token-efficient.** About 600 image tokens per page to transcribe. Only doubtful lines are shown again, all in one zoom image.
- **Mixed Persian and Latin text.** Latin runs are set in Times New Roman. Persian digits and Persian letters (not Arabic ي / ك) are checked.

## Quick start

```bash
git clone https://github.com/idwnis/per-ocr ~/.claude/skills/per-ocr
pip install pymupdf opencv-python numpy pillow fonttools
brew install tesseract                     # optional: offline OCR cross-check (Linux: apt install tesseract-ocr)
curl -L -o ~/.claude/skills/per-ocr/tessdata/fas.traineddata \
  https://github.com/tesseract-ocr/tessdata_best/raw/main/fas.traineddata   # its Persian model
```

Then ask Claude Code, in Persian or English:

> این PDF اسکن‌شده رو با per-ocr به PDF متنی تبدیل کن: ~/Downloads/scan.pdf

> Convert this scanned Persian PDF to a searchable PDF with the same layout: ~/Downloads/scan.pdf

The skill runs every step and reports the output path, the number of pages, any lines still in doubt and anything approximate.

## Requirements

| Requirement | Notes |
|---|---|
| [Claude Code](https://docs.claude.com/en/docs/claude-code) | The skill runs inside Claude Code |
| Python 3 | Tested with Python 3.11. Packages: `pymupdf`, `opencv-python`, `numpy`, `pillow`, `fonttools` |
| Google Chrome, Chromium or Edge | Used to print the laid-out pages to PDF. Found automatically |
| Fonts | **B Nazanin** (body), **Times New Roman** (Latin), **Vazirmatn** (headers and figures) |
| `tesseract` + Persian model `fas.traineddata` | Optional. Offline OCR cross-check; uses no tokens. Put the model in [`tessdata/`](tessdata/) |

Fonts are **not included** (licenses). Install them in `~/Library/Fonts` (macOS) or `~/.fonts` (Linux), or drop them into the repo's [`fonts/`](fonts/) folder, which git ignores and which is used without installing. [`fonts/README.md`](fonts/README.md) says where to get each one. `prep` tells you what is missing.

## How it works

```mermaid
flowchart LR
    A[Scanned PDF<br/>or images] -->|prep| B[Line boxes +<br/>low-res sheets]
    B -->|Claude reads<br/>each sheet once| C[text.txt]
    C -->|build| D[HTML laid out<br/>in scan pixels]
    D -->|Chrome print| E[Vector PDF]
    E --> F[ToUnicode repair<br/>+ downscale]
    F --> G[book_final.pdf]
    G --> H{Suspect-line check<br/>+ OCR cross-check}
    H -->|fix text.txt| C
```

1. **Prep.** The scans are extracted and normalised. Lines, figures and horizontal rules are detected, and numbered transcription sheets (`t01.png` …) are written.
2. **Transcribe.** Claude reads each sheet once, in batches of 2–3 pages, and writes the text with its line box and line kind.
3. **Build.** Each line is placed in scan-pixel coordinates, printed by Chrome to a vector PDF, scaled to the real page size, and the text layer is repaired so it copies and searches correctly.
4. **Check.** Suspect lines are found by comparing the scan with the render. The optional OCR cross-check flags letters that disagree. Only those lines are re-read, then the PDF is rebuilt.

<details>
<summary><b>Technical details</b></summary>

- **Layout from measurement.** Each style gets one font size: the median ratio between the measured box width and the natural text width. Full lines are justified with bounded word spacing plus `scaleX`. Baselines come from the ink profile and are deskewed with a per-page slope fit. Line pitch is evened within runs of body text.
- **Weight.** Glyph outlines are thickened or thinned (not stroked), so the text is stored only once. The first build measures stroke thickness on the scan and on the render and calibrates the weight automatically.
- **Non-text elements.** Figures are cropped from the scan (cleaned) or redrawn as SVG overlays. Horizontal rules and black-bar running heads are redrawn as vectors.
- **Fewer calls.** Most of the token cost is the context re-read on every call (about 97% in a 4-page test), so pages are transcribed in batches and zooms are batched.

</details>

## Commands

The skill runs these for you. Each command is `python3 -E -P scripts/perocr.py …` and prints only a short summary.

| Command | What it does |
|---|---|
| `prep <input> <work>` | Extracts the scans (a PDF, an image or a folder of images), detects lines, figures and rules, and writes the transcription sheets |
| `build <work>` | Renders and finishes `book_final.pdf`, then lists suspect lines |
| `zoom <work> <page> <box> [<box> … <page>:<box>]` | Enlarged crops of one or more lines or regions in one image |
| `compare <work> 1,7` | Puts the scan and the output side by side |
| `proof <work> <page>` | Shows every line of a page, scan above render |
| `diff <work>` | Shows crops of what changed since the previous build |
| `fonts` | Lists the fonts in `fonts/` into `fonts/index.json` |

## Configuration

Per-book settings (title, figure crops, vector headers, overlays and options) live in `<work>/book.json`. See [references/book-json.md](references/book-json.md). The transcription format is described in [references/transcription.md](references/transcription.md).

| Option | Default | Effect |
|---|---|---|
| `remove_scanner_badge` | `true` | `false` keeps the scanner app's badge and its text |
| `remove_handwriting` | `true` | `false` pastes the handwriting regions you list and renders `{u}` underlines |

A complete example config is in [`examples/fasl1/`](examples/fasl1/).

## Accuracy

Tested on an 11-page CamScanner chapter, the reference job this skill was built from.

**Reproduction.** With the reference transcription and the `examples/fasl1` config, 7 of 11 pages are pixel-identical to the hand-made reference PDF. On the other 4, only the footnote rule sits about 1 pt higher or lower. The text layer is identical.

**Transcription** (Claude reading each sheet once, compared with the reference text):

| Page | Sheet zoom | Character error rate |
|---|---|---|
| p3 | 0.55 | 0.00% (1,901 characters) |
| p4 | 0.62 | 0.78% |
| p9 | 0.50 | 0.96% |

On p4 the miss was two skipped repeated words, and the suspect check flagged it. On p9 the misses were in multi-level numbering order.

**Error detection:**

| Check | Result |
|---|---|
| Suspect-line check | Flagged 11 of 12 injected word errors, with 2–3 false alarms in 237 lines |
| OCR cross-check, random wrong letters | 83% caught (17 pages, 319 lines, one error per line) |
| OCR cross-check, dot confusions (ب/ت/ن, ر/ز, س/ش, ک/گ) | 84% caught, 13% of correct lines flagged |

The cross-check uses Tesseract. RapidOCR, used before, caught 29% on the same 150 dpi book, because it could not read 57% of the lines.

The suspect check alone does not catch a single wrong letter, and the OCR cross-check does not catch one extra or missing letter.

**Other input.** Page images at a different resolution and with a visible page-edge shadow are normalised automatically, and the line boxes match the original detection.

## Limitations

- Tested on one book so far. Detection thresholds scale with glyph size, but two-column layouts, tables and poetry have not been tried.
- Figures are cropped or redrawn by hand as SVG. There is no automatic vectorisation.
- PyMuPDF extracts «لا» in the wrong order. macOS Preview / PDFKit extracts it correctly.

## Project structure

```
SKILL.md                 instructions Claude follows
scripts/perocr.py        CLI (prep / build / zoom / compare / proof / diff / fonts)
scripts/*.py, layout.js  pipeline modules
references/              transcription format, book.json, troubleshooting
fonts/                   your own .ttf/.otf files (git-ignored), used before system fonts
examples/fasl1/          config and SVG overlays of the reference book
```

## FAQ

<details>
<summary><b>How do I convert a scanned Persian PDF to text?</b></summary>

Install per-ocr as a Claude Code skill (see [Quick start](#quick-start)) and ask Claude Code to convert the file. You get a PDF with selectable, searchable text. The transcription is also kept as plain text in `<work>/text.txt`.

</details>

<details>
<summary><b>How is this different from Tesseract or Google Drive OCR for Farsi?</b></summary>

Those tools give plain text, or an invisible text layer over the original image. per-ocr rebuilds the page: the scan image is replaced by typeset vector text in the same layout, with the skew, scanner badge and pen marks removed. Tesseract is not used.

</details>

<details>
<summary><b>Does it work with Arabic or Urdu?</b></summary>

The pipeline handles right-to-left Arabic script, but it has been tested only on Persian. The default body font and the letter checks are set up for Persian.

</details>

<details>
<summary><b>Does it correct typos in the book?</b></summary>

No. The text is copied exactly as printed, so the output stays faithful to the source.

</details>

<details>
<summary><b>Does it work offline?</b></summary>

Every script runs locally, including the optional Tesseract cross-check. The transcription step is done by Claude through Claude Code.

</details>

## Contributing

Issues and pull requests are welcome, especially test results on other books and layouts (two columns, tables, poetry). Please don't include copyrighted book text in issues or examples.

## License

[MIT](LICENSE)

---

<a id="فارسی"></a>

<div dir="rtl">

## راهنمای فارسی

**per-ocr** یک اسکیل (Skill) برای [Claude Code](https://docs.claude.com/en/docs/claude-code) است که **کتاب، جزوه یا متن اسکن‌شدهٔ فارسی** را به **PDF متنی، برداری و قابل جست‌وجو** تبدیل می‌کند و صفحه‌آرایی اسکن اصلی را دقیقاً حفظ می‌کند. ورودی می‌تواند PDF کم‌اسکنر (CamScanner)، عکس گوشی، خروجی اسکنر یا هر PDF تصویری باشد.

بیشتر ابزارهای OCR فارسی یا فقط متن خام می‌دهند یا یک لایهٔ متن نامرئی روی تصویر اسکن می‌گذارند. per-ocr هر سطر را دوباره حروف‌چینی می‌کند: هر سطر با قلم B Nazanin در همان جا و با همان عرضِ اسکن چیده می‌شود. نتیجه یک PDF تمیز و تایپ‌شده است که شبیه صفحهٔ اصلی است.

### چه چیزهایی حفظ می‌شود

- صفحه‌ها، شکست سطرها و جای هر سطر
- شماره‌صفحه‌ها، سرصفحه‌ها و تیترها
- پانویس‌ها، خط‌های افقی و تصویرها
- املای خودِ کتاب، حتی غلط‌های چاپی (متن اصلاح نمی‌شود)

### چه چیزهایی تمیز می‌شود

- کجی اسکن صاف می‌شود.
- نشان CamScanner حذف می‌شود.
- خط‌های دست‌نویس و علامت‌های خودکار حذف می‌شوند.

هر دو گزینهٔ حذف قابل خاموش‌کردن‌اند.

### ویژگی‌ها

- **OCR فارسی با حفظ صفحه‌آرایی:** کادر هر سطر روی اسکن اندازه‌گیری و سطر در همان جا بازسازی می‌شود.
- **خروجی برداری:** متن واقعی است، نه تصویر؛ قابل انتخاب، کپی و جست‌وجوست و در هر بزرگنمایی واضح می‌ماند.
- **دقت بالا:** Claude هر صفحه را فقط یک بار از روی یک تصویر کم‌حجم می‌خواند. نرخ خطای حروف در آزمون‌ها ۰ تا ۱ درصد بود.
- **یافتن خودکار خطا:** سطرهای «مشکوک» پیدا می‌شوند. بررسی اختیاری با Tesseract (آفلاین) حرف، نقطه یا رقم اشتباه را نشان می‌دهد.
- **کم‌مصرف:** حدود ۶۰۰ توکن تصویری برای هر صفحه؛ فقط سطرهای مشکوک دوباره خوانده می‌شوند.
- **متن ترکیبی فارسی و لاتین:** عبارت‌های لاتین با Times New Roman چیده می‌شوند. حروف عربی (ي، ك) و رقم‌های لاتین در سطرهای فارسی گزارش می‌شوند.

### نصب

</div>

```bash
git clone https://github.com/idwnis/per-ocr ~/.claude/skills/per-ocr
pip install pymupdf opencv-python numpy pillow fonttools
brew install tesseract                     # اختیاری: بررسی آفلاین حروف
curl -L -o ~/.claude/skills/per-ocr/tessdata/fas.traineddata \
  https://github.com/tesseract-ocr/tessdata_best/raw/main/fas.traineddata
```

<div dir="rtl">

پیش‌نیازها:

- **Claude Code** و **Python 3**
- **Google Chrome**، Chromium یا Edge
- قلم‌های **B Nazanin**، **Times New Roman** و **Vazirmatn**: به‌خاطر مجوزها در مخزن نیستند. آن‌ها را روی سیستم نصب کنید یا در پوشهٔ [`fonts/`](fonts/) بگذارید (گیت آن را نادیده می‌گیرد). منبع هر قلم در [`fonts/README.md`](fonts/README.md) آمده است.

### استفاده

بعد از نصب، کافی است در Claude Code بنویسید:

> این PDF اسکن‌شده رو با per-ocr به PDF متنی تبدیل کن: ~/Downloads/scan.pdf

اسکیل همهٔ مراحل را خودش انجام می‌دهد و در پایان مسیر فایل خروجی، تعداد صفحه‌ها، سطرهای مشکوکِ باقی‌مانده و هر چیز تقریبی را گزارش می‌کند.

### روش کار

1. **آماده‌سازی:** اسکن‌ها استخراج می‌شوند و سطرها، تصویرها و خط‌های افقی شناسایی می‌شوند.
2. **رونویسی:** Claude هر صفحه را یک بار می‌خواند و متن هر سطر را می‌نویسد.
3. **ساخت:** هر سطر با قلم B Nazanin در جای خودش چیده و با Chrome به PDF برداری تبدیل می‌شود.
4. **بازبینی:** سطرهای مشکوک با مقایسهٔ اسکن و خروجی پیدا و فقط همان‌ها دوباره خوانده می‌شوند.

### محدودیت‌ها

- تا اینجا فقط روی یک کتاب آزمایش شده است. صفحه‌های دوستونی، جدول و شعر هنوز آزمایش نشده‌اند.
- تصویرها یا از اسکن بریده می‌شوند یا با SVG دستی بازسازی می‌شوند.
- PyMuPDF حرف «لا» را با ترتیب اشتباه استخراج می‌کند؛ Preview در macOS درست استخراج می‌کند.

### پرسش‌های متداول

**چطور PDF اسکن‌شدهٔ فارسی را به متن تبدیل کنم؟**<br/>
per-ocr را نصب کنید و از Claude Code بخواهید فایل را تبدیل کند. خروجی یک PDF با متن قابل انتخاب و جست‌وجوست و متن خام هم در `text.txt` ذخیره می‌شود.

**فرقش با OCR گوگل درایو یا Tesseract چیست؟**<br/>
آن ابزارها متن خام یا لایهٔ متن نامرئی روی تصویر می‌دهند. per-ocr صفحه را با متن تایپ‌شده و همان صفحه‌آرایی بازسازی می‌کند و کجی، نشان اسکنر و خط‌های دست‌نویس را حذف می‌کند.

**آیا غلط‌های تایپی کتاب را اصلاح می‌کند؟**<br/>
خیر. متن دقیقاً همان‌طور که چاپ شده رونویسی می‌شود.

### مجوز

[MIT](LICENSE)

</div>

---

<div align="center">

<sub>
<b>Keywords:</b> Persian OCR · Farsi OCR · scanned PDF to text · searchable PDF · layout-preserving OCR · Arabic script OCR · RTL · CamScanner · B Nazanin · document digitization · Claude Code skill
<br/>
<b>کلیدواژه‌ها:</b> OCR فارسی · تبدیل PDF اسکن‌شده به متن · تبدیل عکس به متن فارسی · PDF قابل جست‌وجو · تایپ کتاب اسکن‌شده · حروف‌چینی فارسی · دیجیتال‌سازی کتاب · متن‌خوان فارسی · کم‌اسکنر
</sub>

</div>
