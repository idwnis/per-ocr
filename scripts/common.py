"""Shared helpers: book.json defaults, font / Chrome lookup, small utilities."""
import json, os, glob, shutil, copy

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULTS = {
    "title": "",
    "language": "fa",
    "input": "",
    "options": {"remove_scanner_badge": True, "remove_handwriting": True},
    "fonts": {
        "body": ["B-NAZANIN.TTF", "BNazanin.ttf"],   # Persian body face, first one found (emboldened copies are generated)
        "head": None,                      # heading face (kinds S/B/H/X); null = body face
        "latin": "Times New Roman",        # Latin runs [[...]] and kind L
        "banner": ["Vazirmatn-Medium.ttf", "Vazirmatn-Bold.ttf"],  # headers, overlays, figures
    },
    # outline growth in em (negative thins; latin 0 = font as is). body "auto": measured on the scan by the
    # first build and kept in <work>/weight.json; head "auto" = body + 0.0107
    "embolden": {"body": "auto", "head": "auto", "latin": 0},
    "lines": {                     # line detection (scan pixels at scale 1 = ~14px median glyph)
        "scale": "auto", "block": 41, "c": 22, "right_margin": 0.945,
    },
    "layout": {
        "indent": "auto",          # first-line indent of kinds i/ir (px)
        "auto_indent": True,       # correct j<->i / r<->ir from where the line starts in the scan
        "run_gap": "auto",         # baseline gap that ends a run of evenly spaced body lines (px)
        "full_line": "auto",       # min width of a line used for skew fitting (px)
        "wide_box": "auto",        # boxes wider than this are centred on the box, not on the text
        "word_spacing": [-0.07, 0.22],
        "rule_width": 1.6, "rule_color": "#333",
        "text_color": "#111",
    },
    "check": {"ocr": "auto"},      # Tesseract letter cross-check: "auto" = when installed, true = warn if missing, false = off
    "header": None,                # null, or {"style": "banner", ...} (see references/book-json.md)
    "overlays": {},                # {"page": ["file.svg", ...]} SVG fragments in scan pixels
    "box_override": {},            # {"page:box": {"x0": 835}}
    "erase": [],                   # [[page, x0, y0, x1, y1]] whitened inside image crops
    "handwriting": [],             # [{"page": 3, "box": [x0,y0,x1,y1], "note": "..."}]
    "crop_levels": [70, 215],      # black / white points used to clean image crops
}

FONT_DIRS = [os.path.expanduser('~/Library/Fonts'), '/Library/Fonts', '/System/Library/Fonts/Supplemental',
             '/System/Library/Fonts', os.path.expanduser('~/.fonts'), os.path.expanduser('~/.local/share/fonts'),
             '/usr/share/fonts', '/usr/local/share/fonts', os.path.join(SKILL_DIR, 'fonts')]

CHROME = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
          '/Applications/Chromium.app/Contents/MacOS/Chromium',
          '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
          'google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'microsoft-edge']


def merge(a, b):
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge(out[k], v)
        else:
            out[k] = v
    return out


def load_book(work):
    p = os.path.join(work, 'book.json')
    user = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    return merge(DEFAULTS, user)


def find_font(name):
    """Absolute path of a font file (file name, or family name such as 'Times New Roman').
    A list means: the first one that is found."""
    if not name:
        return None
    if isinstance(name, list):
        return next((p for p in map(find_font, name) if p), None)
    if os.path.isabs(name) and os.path.exists(name):
        return name
    cands = [name] if os.path.splitext(name)[1] else [name + ext for ext in ('.ttf', '.TTF', '.otf')]
    for d in FONT_DIRS:
        for c in cands:
            hit = glob.glob(os.path.join(d, '**', c), recursive=True)
            if hit:
                return hit[0]
    return None


def find_chrome():
    for c in CHROME:
        if os.path.isabs(c) and os.path.exists(c):
            return c
        w = shutil.which(c)
        if w:
            return w
    return None


def fa_digits(s):
    return str(s).translate(str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹'))


def read_text(path):
    """text.txt -> {page: [(id, kind, text)]}; id is an int (line box) or 'F3' / 'R1'."""
    pages, cur = {}, None
    for n, ln in enumerate(open(path, encoding='utf-8'), 1):
        ln = ln.rstrip('\n')
        if not ln.strip() or ln.startswith('#'):
            continue
        if ln.startswith('@'):
            cur = int(ln[1:].split()[0]); pages[cur] = []; continue
        parts = ln.split(' ', 2)
        if len(parts) < 2 or cur is None:
            raise SystemExit(f'text.txt:{n}: expected "<box> <kind> <text>", got: {ln[:60]}')
        k = int(parts[0]) if parts[0].isdigit() else parts[0]
        pages[cur].append((k, parts[1], parts[2] if len(parts) > 2 else ''))
    return pages
