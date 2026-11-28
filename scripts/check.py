"""Find suspicious lines so only those are proof-read (instead of every line of the book).

Signals per rendered line:
  sx   - horizontal squeeze/stretch needed to fit the line into its scan box, relative to the
         median of its style. A missing word -> stretched (sx>1), an extra word -> squeezed.
  corr - correlation of the column ink profile (word shapes and gaps) of scan vs render,
         compared with the page median. Strongest signal: a missing, extra or wrong word moves
         the word gaps. Tested on 12 injected errors: 11 flagged, 2 false alarms in 237 lines;
         a single wrong letter or dot is usually NOT caught.
Writes check.json and suspects_N.png (scan crop above render crop, labelled page:box).
"""
import json, os, re, html as H
import numpy as np, cv2, pymupdf
from PIL import Image, ImageDraw, ImageFont

SX_TOL = {'b': 0.05, 's': 0.06, 'h': 0.08, 'f': 0.06, 'l': 0.08, 'x': 0.25, 'xh': 0.25}


def parse_dom(dom):
    out = []
    for m in re.finditer(r'<div class="ln (\w+)"[^>]*?data-p="(\d+)" data-id="([^"]+)" data-k="(\w+)" '
                         r'data-l="([\d.\-]+)" data-r="([\d.\-]+)" data-b="(-?\d+)"[^>]*?data-sx="([\d.]+)" data-ws="([-\d.]+)"', dom):
        c, p, k, kind, l, r, b, sx, ws = m.groups()
        out.append(dict(cls=c, p=int(p), id=int(k), kind=kind, l=float(l), r=float(r), b=int(b), sx=float(sx), ws=float(ws)))
    return out


def profile(band):
    ink = (band < 128).sum(axis=0).astype(float)
    return cv2.GaussianBlur(ink.reshape(1, -1), (0, 0), 3).ravel()


def corr(a, b, lag=10):
    best = -1
    for s in range(-lag, lag + 1):
        x = a[max(0, s):len(a) + min(0, s)]; y = b[max(0, -s):len(b) + min(0, -s)]
        if len(x) < 20 or x.std() == 0 or y.std() == 0:
            continue
        best = max(best, float(np.corrcoef(x, y)[0, 1]))
    return best


def render_pages(pdf, meta):
    d = pymupdf.open(pdf); out = {}
    for i, m in enumerate(meta):
        x0, y0, x1, y1 = m['scan']; z = m['H'] / (y1 - y0)
        pm = d[i].get_pixmap(matrix=pymupdf.Matrix(z, z), clip=pymupdf.Rect(x0, y0, x1, y1), colorspace=pymupdf.csGRAY)
        im = np.frombuffer(pm.samples, np.uint8).reshape(pm.height, pm.width)
        out[i + 1] = cv2.resize(im, (m['W'], m['H'])) if im.shape != (m['H'], m['W']) else im
    return out


def run(work, dom_file, pdf, max_show=24):
    meta = json.load(open(os.path.join(work, 'meta.json')))
    LJ = json.load(open(os.path.join(work, 'lines.json')))
    lines = parse_dom(H.unescape(open(dom_file, encoding='utf-8', errors='ignore').read()))
    ren = render_pages(pdf, meta)
    scans = {p: cv2.imread(os.path.join(work, f'p{p:02d}.png'), 0) for p in ren}
    med = {}
    for c in SX_TOL:
        v = [e['sx'] for e in lines if e['cls'] == c]
        if v: med[c] = float(np.median(v))
    for e in lines:
        a, b, c, d = LJ['pages'][str(e['p'])]['lines'][e['id']]
        x0, x1 = int(min(a, e['l'])) - 6, int(max(c, e['r'])) + 6
        y0, y1 = b - 6, d + 6
        sc, rn = scans[e['p']][y0:y1, x0:x1], ren[e['p']][y0:y1, x0:x1]
        e['corr'] = round(corr(profile(sc), profile(rn)), 3)
        e['dev'] = round(e['sx'] / med.get(e['cls'], 1) - 1, 3)
    # scans differ in sharpness, so judge the correlation against its own page
    pmed = {p: float(np.median([e['corr'] for e in lines if e['p'] == p])) for p in {e['p'] for e in lines}}
    for e in lines:
        tol = SX_TOL[e['cls']]; drop = pmed[e['p']] - e['corr']; dev = abs(e['dev'])
        why = []
        if drop > 0.25 or (drop > 0.15 and dev > tol):
            why.append(f"corr{e['corr']:.2f}/{pmed[e['p']]:.2f}")
        if dev > 2 * tol or (dev > tol and drop > 0.15):
            why.append(f"sx{e['dev']:+.0%}")
        e['why'] = why
        e['score'] = round(max(0, drop) * 4 + dev / tol, 2)
    sus = sorted([e for e in lines if e['why']], key=lambda e: -e['score'])
    json.dump(dict(median_sx=med, lines=lines), open(os.path.join(work, 'check.json'), 'w'))
    sheets = sheet(work, sus[:max_show], scans, ren, LJ)
    return sus, sheets, len(lines)


def sheet(work, sus, scans, ren, LJ, per=12, f=0.7):
    for old in [x for x in os.listdir(work) if x.startswith('suspects_')]:
        os.remove(os.path.join(work, old))
    files = []
    try:
        font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf', 14)
    except Exception:
        font = ImageFont.load_default()
    for part in range(0, len(sus), per):
        tiles = []
        for e in sus[part:part + per]:
            a, b, c, d = LJ['pages'][str(e['p'])]['lines'][e['id']]
            x0, x1 = int(min(a, e['l'])) - 8, int(max(c, e['r'])) + 8
            y0, y1 = b - 8, d + 8
            pair = [Image.fromarray(m[e['p']][y0:y1, x0:x1]) for m in (scans, ren)]
            pair = [im.resize((max(1, int(im.width * f)), max(1, int(im.height * f))), Image.LANCZOS) for im in pair]
            tiles.append((f"{e['p']}:{e['id']} {e['kind']} {' '.join(e['why'])}", pair))
        Wd = max(max(p[0].width for _, p in tiles), 260) + 10
        Ht = sum(p[0].height + p[1].height + 24 for _, p in tiles)
        S = Image.new('L', (Wd, Ht), 255); dr = ImageDraw.Draw(S); y = 0
        for lab, (sc, rn) in tiles:
            dr.text((4, y + 2), lab, fill=0, font=font); y += 18
            S.paste(sc, (Wd - sc.width - 5, y)); y += sc.height
            S.paste(rn, (Wd - rn.width - 5, y)); y += rn.height + 3
            dr.rectangle((0, y, Wd, y + 2), fill=90); y += 3
        fn = os.path.join(work, f'suspects_{part // per + 1}.png'); S.save(fn); files.append(fn)
    return files
