"""Index the fonts in per-ocr/fonts/ -> fonts/index.json.

One entry per font file: family, style, weight, bold/italic, script coverage (Persian letters and digits,
Arabic, Latin) and a glyph hash of a few Persian letters, so renamed copies of the same design
(BNazanin.ttf / SNAZANIN.TTF / B-NAZANIN.TTF ...) are grouped and only tested once.
"""
import os, json, hashlib, glob, sys, logging
from fontTools.ttLib import TTFont, TTCollection
from fontTools.pens.recordingPen import RecordingPen

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SKILL_DIR

FONT_DIR = os.path.join(SKILL_DIR, 'fonts')
logging.getLogger("fontTools").setLevel(logging.ERROR)   # old fonts: noisy timestamp warnings
INDEX = os.path.join(FONT_DIR, 'index.json')
PERSIAN = 'پچژگکیی'.replace('ی', 'ی')       # letters an Arabic-only font lacks
SAMPLE = 'بسیکهامنور'


def name(f, *ids):
    for i in ids:
        for rec in f['name'].names:
            if rec.nameID == i:
                try:
                    s = rec.toUnicode().strip()
                except Exception:
                    continue
                if s:
                    return s
    return ''


def describe(path, f):
    cmap = f.getBestCmap() or {}
    has = lambda s: all(ord(c) in cmap for c in s)
    os2 = f['OS/2'] if 'OS/2' in f else None
    weight = os2.usWeightClass if os2 else 400
    style = name(f, 17, 2)
    bold = bool(os2 and os2.fsSelection & 32) or bool(f['head'].macStyle & 1) or weight >= 600 or 'bold' in style.lower()
    italic = bool(os2 and os2.fsSelection & 1) or bool(f['head'].macStyle & 2)
    gs = f.getGlyphSet(); h = hashlib.sha1()
    for c in SAMPLE:
        g = cmap.get(ord(c))
        if g and g in gs:
            pen = RecordingPen(); gs[g].draw(pen); h.update(repr(pen.value).encode())
    return dict(file=os.path.relpath(path, FONT_DIR), family=name(f, 16, 1), style=style, full=name(f, 4),
                weight=weight, bold=bold, italic=italic,
                persian=has(PERSIAN) and has('ابتسهو'), arabic=has('ابتسهو'),
                fa_digits=has('۰۱۲۳۴۵۶۷۸۹'), latin=has('AZaz09'),
                glyphs=len(f.getGlyphOrder()), shape=h.hexdigest()[:16] if f.getBestCmap() else '')


def build(font_dir=FONT_DIR, out=INDEX):
    files = sorted(p for p in glob.glob(os.path.join(font_dir, '**', '*'), recursive=True)
                   if p.lower().endswith(('.ttf', '.otf', '.ttc')))
    rows, bad = [], []
    for p in files:
        try:
            fonts = TTCollection(p).fonts if p.lower().endswith('.ttc') else [TTFont(p, lazy=True)]
            for k, f in enumerate(fonts):
                d = describe(p, f)
                if len(fonts) > 1: d['index'] = k
                rows.append(d)
        except Exception as e:
            bad.append((os.path.relpath(p, font_dir), str(e)[:60]))
    first = {}
    for d in rows:                       # mark renamed copies of the same design
        if d['shape'] and d['persian']:
            d['same_as'] = first.setdefault(d['shape'], d['file'])
            if d['same_as'] == d['file']: d.pop('same_as')
    json.dump(dict(fonts=rows, unreadable=bad), open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    return rows, bad


def stale():
    if not os.path.exists(INDEX):
        return True
    t = os.path.getmtime(INDEX)
    files = [p for p in glob.glob(os.path.join(FONT_DIR, '**', '*'), recursive=True) if p.lower().endswith(('.ttf', '.otf', '.ttc'))]
    known = {d['file'] for d in json.load(open(INDEX, encoding='utf-8'))['fonts']}
    return any(os.path.getmtime(p) > t for p in files) or {os.path.relpath(p, FONT_DIR) for p in files} != known


def load():
    if stale():                          # fonts were added/removed: re-index (about 1-2 s)
        build()
    return json.load(open(INDEX, encoding='utf-8'))['fonts']


if __name__ == '__main__':
    rows, bad = build()
    fa = [d for d in rows if d['persian']]
    print(f'{len(rows)} fonts indexed, {len(fa)} with Persian letters '
          f'({len({d["shape"] for d in fa})} distinct designs), {len(bad)} unreadable -> {INDEX}')
