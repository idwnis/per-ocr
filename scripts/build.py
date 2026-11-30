"""text.txt + lines.json + book.json -> book.html (layout in scan pixels; Chrome prints it).

Every page is laid out in the pixel space of its scan, so a box from lines.json can be used as-is.
fit.py later scales the printed pages to the real page size.
"""
import json, re, base64, os, io, sys, unicodedata
import numpy as np, cv2
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_book, find_font, read_text, fa_digits

TEXT_KINDS = {'j': 'b', 'i': 'b', 'r': 'b', 'ir': 'b', 'S': 's', 'B': 's', 'H': 'h', 'f': 'f', 'L': 'l', 'x': 'x', 'X': 'xh',
              't': 'x', 'T': 'xh'}
BODY = ('j', 'i', 'r', 'ir')
TOC = ('t', 'T')                       # contents rows: "<title> ~~ <page number>"


def baseline(img, box, wide):
    x0, y0, x1, y1 = box
    w = x1 - x0
    if w > wide:
        x0, x1 = x0 + int(w * .38), x1 - int(w * .38)
    c = img[max(0, y0):y1, x0:x1]
    ink = (c < 120).sum(axis=1).astype(float)
    ink = np.convolve(ink, [1, 2, 1], 'same')
    return y0 + int(np.argmax(ink))


def leader(img, box):
    """Contents row "number ..... title": (x where the number ends, x where the title starts, baseline), or
    None. The leader dots are the small marks along one (possibly slanted) line; everything taller than a
    dot, plus small marks above that line next to it (the digit ۰, letter dots), is text, and the widest hole
    in the text is the leader."""
    x0, y0, x1, y1 = box
    ink = (img[y0:y1, x0:x1] < 150).astype(np.uint8)
    n, _, st, cen = cv2.connectedComponentsWithStats(ink)
    parts = [(st[k], cen[k]) for k in range(1, n) if st[k][4] >= 3]
    low = max(5, 0.25 * (y1 - y0))
    dots = np.array([(x, c[1]) for s, c in parts if s[3] <= low           # dots may run together into
                     for x in range(s[0], s[0] + s[2], 6)])               # strokes: sample along each mark
    if len(dots) < 5:
        return None
    keep = np.abs(dots[:, 1] - np.median(dots[:, 1])) <= max(6, 0.3 * (y1 - y0))
    for _ in range(3):
        if keep.sum() < 5:
            return None
        fit = np.polyfit(dots[keep, 0], dots[keep, 1], 1)
        keep = np.abs(np.polyval(fit, dots[:, 0]) - dots[:, 1]) <= 3
    tall = [(s[0], s[0] + s[2]) for s, c in parts if s[3] > low]
    near = [(s[0], s[0] + s[2]) for s, c in parts if s[3] <= low and c[1] < np.polyval(fit, c[0]) - 5
            and any(s[0] <= b + 24 and s[0] + s[2] >= a - 24 for a, b in tall)]      # a lone speck is not text
    text = sorted(tall + near)
    if not text:
        return None
    end, best = text[0][1], None
    for a, b in text[1:]:
        if best is None or a - end > best[0]:
            best = (a - end, end, a)
        end = max(end, b)
    if best is None or best[0] < 30:
        return None
    _, nr, tl = best
    return x0 + int(nr), x0 + int(tl), y0 + int(round(float(np.polyval(fit, (nr + tl) / 2)))) + 1


def line_slope(img, box):
    x0, y0, x1, y1 = box
    ys, xs = np.nonzero(img[max(0, y0 - 2):y1 + 2, x0:x1] < 120)
    xs = xs - (x1 - x0) / 2
    best = None
    for sl in np.arange(-0.07, 0.0701, 0.002):
        h = np.bincount(np.round(ys - sl * xs).astype(int) + 100)
        v = float((h.astype(float) ** 2).sum())
        if best is None or v > best[0]:
            best = (v, sl)
    return best[1]


BULLETS = '•●◦▪■'
LATIN_SIGNS = '□▫–—'           # taken from the Latin face when the body font lacks them (shape unchanged)


def latin_fallback(markup, cmap):
    miss = ''.join(c for c in LATIN_SIGNS if ord(c) not in cmap)
    return re.sub(f'[{miss}]', r'<span class="blt">\g<0></span>', markup) if miss else markup


def glyph_fix(t, cmap, where, warn):
    """Use characters the body font has: ه+ٔ (U+0654) -> ۀ etc. when U+0654 is missing (NFC, lossless);
    bullets and LATIN_SIGNS are drawn in the Latin face (rich(), latin_fallback()). Anything else missing is reported once per page/line."""
    if 0x654 not in cmap:
        t = unicodedata.normalize('NFC', t)          # ا/و + ٔ -> أ ؤ
        for a, b in (('هٔ', 'ۀ'), ('یٔ', 'ئ'), ('ئ', 'ئ')):   # not composed by NFC
            if ord(b) in cmap:
                t = t.replace(a, b)
    plain = re.sub(r'\[\[.*?\]\]|\{/?\w+\}|\^|<[^>]*>', '', t)
    miss = sorted({ch for ch in plain if ord(ch) not in cmap and ch not in BULLETS + LATIN_SIGNS
                   and ch not in ' ‌‍'})
    if miss:
        warn.append(f'{where}: not in body font: ' + ' '.join(f'{c} U+{ord(c):04X}' for c in miss))
    return t


# characters that look right on a sheet but are the wrong code point for Persian text
LINT = {'\u064a': 'Arabic yeh (use ی U+06CC)', '\u0649': 'alef maksura (use ی U+06CC)', '\u0643': 'Arabic kaf (use ک U+06A9)',
        '\u0629': 'teh marbuta (ok only if the book prints ة)', '\u0640': 'tatweel',
        **{chr(0x660 + d): 'Arabic-Indic digit (use ۰-۹)' for d in range(10)}}


def lint(pages):
    """Warn (never fix) about Arabic code points and Latin digits in Persian lines."""
    hits = {}
    for p, rows in pages.items():
        for k, kind, t in rows:
            if kind in ('L', 'img', 'rule'):
                continue
            body = re.sub(r'\[\[.*?\]\]|\^.*?\^|\{/?\w+\}', '', t)     # Latin runs and footnote refs may be Latin
            for ch in body:
                why = LINT.get(ch) or ('Latin digit in a Persian line' if ch.isascii() and ch.isdigit() else None)
                if why:
                    hits.setdefault(why, []).append(f'{p}:{k}')
    return [f'letters: {why} at ' + ', '.join(dict.fromkeys(w))[:120] for why, w in hits.items()]


SPECK = (8, 12)    # boxes at most this wide and high (px) are specks / shadows, not text


def coverage(pages, LJ, N):
    """Warn about line boxes without text (forgotten lines) and text written into a speck box (box numbers
    shifted from there on). Specks, boxes inside a figure cropped with `F# img`, and boxes marked `skip`
    are fine."""
    warn, missing = [], []
    for p in range(1, N + 1):
        pg = LJ['pages'][str(p)]; boxes, figs = pg['lines'], pg['figs']
        rows = pages.get(p)
        if rows is None:
            warn.append(f'p{p}: no @{p} section in text.txt'); continue
        listed = {k for k, _, _ in rows if isinstance(k, int)}
        cropped = [figs[int(k[1:])] for k, kind, _ in rows
                   if kind == 'img' and isinstance(k, str) and k[0] == 'F' and int(k[1:]) < len(figs)]
        for k, kind, text in rows:
            if isinstance(k, int) and k < len(boxes) and kind not in ('skip', 'img'):
                x0, y0, x1, y1 = boxes[k]
                if x1 - x0 <= SPECK[0] and y1 - y0 <= SPECK[1] and len(text.strip()) > 3:
                    warn.append(f'p{p} box {k} is a speck ({x1 - x0}x{y1 - y0} px) but has text: '
                                f'box numbers are probably shifted from here, check p{p} on its sheet')
        for i, (x0, y0, x1, y1) in enumerate(boxes):
            if i in listed or (x1 - x0 <= SPECK[0] and y1 - y0 <= SPECK[1]):
                continue
            if any(x0 >= f[0] - 5 and x1 <= f[2] + 5 and y0 >= f[1] - 5 and y1 <= f[3] + 5 for f in cropped):
                continue
            missing.append(f'{p}:{i}')
        feet = [boxes[k][1] for k, kind, _ in rows if kind in ('f', 'L') and isinstance(k, int) and k < len(boxes)]
        drawn = {int(str(k)[1:]) for k, kind, _ in rows if kind == 'rule'}
        for i, r in enumerate(pg['rules']):
            if feet and i not in drawn and -5 <= min(feet) - r[1] <= 100 * LJ.get('scale', 1):
                warn.append(f'p{p}: a rule sits just above the footnote but is not drawn: add `R{i} rule` '
                            f'(leave it if it is a pen mark)')
    if missing:
        warn.append(f'no text for {len(missing)} boxes (transcribe them, or write "<box> skip" if they are not '
                    f'printed text): ' + ' '.join(missing[:30]) + (' ...' if len(missing) > 30 else ''))
    return warn


def segments(img, box, n):
    """Split a line box into n pieces at its n-1 widest blank column runs (running head + page number,
    several footnotes on one line). None when the box has fewer blank runs than needed."""
    x0, y0, x1, y1 = box
    c = img[y0:y1, x0:x1]
    ink = (c < (np.percentile(c, 2) + np.percentile(c, 60)) / 2).any(axis=0)
    xs = np.nonzero(ink)[0]
    if len(xs) == 0:
        return None
    gaps, run = [], None
    for x in range(xs[0], xs[-1] + 1):
        if not ink[x]:
            run = run or [x, x]; run[1] = x
        elif run:
            gaps.append(run); run = None
    if len(gaps) < n - 1:
        return None
    cut = sorted(sorted(gaps, key=lambda g: g[0] - g[1])[:n - 1])
    edges = [xs[0]] + [v for g in cut for v in (g[0] - 1, g[1] + 1)] + [xs[-1]]
    return [(x0 + edges[2 * i], x0 + edges[2 * i + 1] + 1) for i in range(n)]


def margin_gaps(b, body, pitch):
    """Distance of each body line's right edge inside the page's right margin (px, >0 = indented) and the
    noise of the flush lines. The margin is fitted to the flush lines only (one-sided, iterated), with a
    quadratic when there are enough of them, so scan tilt and page curl are not mistaken for indents."""
    y = np.array([(b[k][1] + b[k][3]) / 2 for _, k, _ in body]); c = np.array([b[k][2] for _, k, _ in body], float)
    band = 0.12 * pitch
    best = None                         # start: the straight margin that most lines agree with (pairs)
    for i in range(len(c)):
        for j in range(i + 1, len(c)):
            if y[j] == y[i]:
                continue
            m = (c[j] - c[i]) / (y[j] - y[i]); r = c - (c[i] + m * (y - y[i]))
            score = (np.abs(r) < band).sum() - 1e-3 * (r > band).sum()
            if best is None or score > best[0]:
                best = (score, np.abs(r) < band)
    keep = best[1] if best is not None and best[1].sum() >= 2 else np.ones(len(c), bool)
    for _ in range(5):
        deg = 2 if keep.sum() >= 10 else 1 if keep.sum() >= 4 else 0
        res = c - np.polyval(np.polyfit(y[keep], c[keep], deg), y)
        r = res[keep]; s = 1.4826 * float(np.median(np.abs(r - np.median(r))))
        new = res > -max(3 * s, band)
        if new.sum() < 2 or (new == keep).all():
            break
        keep = new
    return -res, s


def auto_indent(pages, LJ, pitch):
    """Body lines whose right edge sits an indent inside the margin are i/ir; lines at the margin are j/r.
    The indent is measured on the book; kinds are corrected only when clearly on one side
    (> 0.6 of the indent -> indented; < 0.25 of it -> flush: a line starting with a narrow sign can sit
    part of an indent in). Returns the changes."""
    swap = {'j': 'i', 'r': 'ir', 'i': 'j', 'ir': 'r'}
    per, cand, typed = [], [], []
    for p, rows in pages.items():
        b = LJ['pages'][str(p)]['lines']
        body = [(n, k, kd) for n, (k, kd, _) in enumerate(rows) if isinstance(k, int) and k < len(b) and kd in BODY]
        if len(body) < 4:
            continue
        g, s = margin_gaps(b, body, pitch)
        per.append((p, rows, body, g))
        cand += [v for v in g if max(4 * s, 0.12 * pitch) < v < 3 * pitch]
        typed += [v for (_, _, kd), v in zip(body, g) if kd in ('i', 'ir') and 0 < v < 3 * pitch]
    if len(cand) >= 3:
        ind = float(np.median(cand))
    elif len(typed) >= 3:
        ind = float(np.median(typed))
    else:
        return []
    fixed = []
    for p, rows, body, g in per:
        for (n, k, kd), v in zip(body, g):
            indented = kd in ('i', 'ir')
            if (not indented and 0.6 * ind < v < 3 * pitch) or (indented and v < 0.25 * ind):
                rows[n] = (k, swap[kd], rows[n][2]); fixed.append(f'{p}:{k} {kd}→{swap[kd]}')
    return fixed


def rich(t, keep_hand):
    t = re.sub(r'\[\[(.*?)\]\]', r'<bdi dir="ltr" class="en">\1</bdi>', t)
    t = re.sub(r'\^(.*?)\^', r'<sup>\1</sup>', t)
    t = t.replace('{gap}', '<span class="gap"></span>')
    t = t.replace('{b}', '<span class="bd">').replace('{/b}', '</span>')
    if keep_hand:
        t = t.replace('{u}', '<span class="u">').replace('{/u}', '</span>')
    else:
        t = t.replace('{u}', '').replace('{/u}', '')
    return re.sub(f'[{BULLETS}]', '<span class="blt">•</span>', t)   # B Nazanin has no bullet glyph


# ---------- optional header style "banner": black bar + ornament + running title + page number ----------
ORN = ('<path d="M385 95 L650 100 L650 395 L330 378 C340 358 362 345 390 334 C445 310 458 250 450 200 C440 142 420 115 385 95Z"/>'
       '<path d="M288 124 C362 104 408 160 408 212 C408 242 398 262 384 272 C385 232 366 214 338 202 C308 188 292 160 288 124Z"/>'
       '<g fill="none" stroke="#111" stroke-linecap="round">'
       '<path stroke-width="13" d="M296 124 C232 134 195 195 198 258 C202 345 235 428 325 438 L650 443"/>'
       '<path stroke-width="22" d="M322 297 C295 270 242 282 228 330 C218 375 255 425 305 434"/>'
       '<path stroke-width="14" d="M212 322 C200 262 160 228 124 250 C95 272 108 308 140 302"/></g>'
       '<circle cx="322" cy="299" r="19"/><circle cx="136" cy="292" r="19"/>')


def from_page(value, p, default):
    """A header value is one value, or {"<first page>": value, ...}: the entry with the largest page <= p."""
    if not isinstance(value, dict):
        return value
    first = [int(k) for k in value if int(k) <= p]
    return value[str(max(first))] if first else default


def banner(p, W, h, img):
    pin = h.get('pin', {})
    skipped = p in h.get('skip', []) and 'pages' not in h
    if str(p) in pin and not skipped:  # one page's coordinates given by hand
        spec = pin[str(p)]
    elif 'pages' in h:                 # every page given by hand
        spec = h['pages'].get(str(p))
    else:                              # measured on the scan
        import header
        spec = None if skipped else header.measure(img)
    if not spec:
        return ''
    yc, edge, nx, tx = spec[:4]
    titles = h.get('titles', {})
    even = edge is not None            # even pages: bar on the left, ornament at its right end
    s = 1 / 8
    if even:
        ox = edge + 13
        orn = f'<g transform="translate({ox},{yc}) scale({-s},{s}) translate(0,-248)">{ORN}</g>'
        a, b = 0, ox - 80
        title = f'<text class="ht" x="{tx}" y="{yc+7}" direction="rtl" text-anchor="end">{titles.get(str(p), from_page(h.get("even_title", ""), p, ""))}</text>'
    else:
        ox = spec[4] if len(spec) > 4 and spec[4] else 115
        orn = f'<g transform="translate({ox},{yc}) scale({s}) translate(0,-248)">{ORN}</g>'
        a, b = ox + 80, W
        title = f'<text class="ht" x="{tx}" y="{yc+7}" direction="rtl" text-anchor="start">{titles.get(str(p), from_page(h.get("odd_title", ""), p, ""))}</text>'
    num = fa_digits(p + from_page(h.get('page_offset', 0), p, 0))
    return (f'<rect x="{a}" y="{yc-19.2}" width="{b-a}" height="37.4" fill="#111"/>'
            f'<rect x="{a}" y="{yc+23.4}" width="{b-a+1}" height="2" fill="#111"/>{orn}'
            f'{title}<text class="hn" x="{nx}" y="{yc+9}" text-anchor="middle">{num}</text>')


def b64png(arr):
    buf = io.BytesIO(); Image.fromarray(arr).save(buf, 'PNG', optimize=True)
    return base64.b64encode(buf.getvalue()).decode()


def crop_img(img, box, p, cfg):
    """Cleaned crop of the scan: paper -> white, ink -> dark; erase/handwriting boxes whitened."""
    x0, y0, x1, y1 = [int(v) for v in box]
    c = img[y0:y1, x0:x1].astype(float)
    lo, hi = cfg['crop_levels']
    c = np.clip((c - lo) / (hi - lo) * 255, 0, 255)
    holes = [e[1:] for e in cfg['erase'] if e[0] == p]
    if cfg['options']['remove_handwriting']:
        holes += [hw['box'] for hw in cfg['handwriting'] if hw['page'] == p]
    for a, b, cc, d in holes:
        c[max(0, int(b) - y0):max(0, int(d) - y0), max(0, int(a) - x0):max(0, int(cc) - x0)] = 255
    return f'<image x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" href="data:image/png;base64,{b64png(c.astype(np.uint8))}"/>'


def hand_img(img, box):
    """Handwriting kept on purpose: pasted with multiply so the paper stays transparent."""
    x0, y0, x1, y1 = [int(v) for v in box]
    c = img[y0:y1, x0:x1]
    c = np.where(c > 175, 255, c).astype(np.uint8)
    return f'<image style="mix-blend-mode:multiply" x="{x0}" y="{y0}" width="{x1-x0}" height="{y1-y0}" href="data:image/png;base64,{b64png(c)}"/>'


def run(work):
    cfg = load_book(work)
    lay = cfg['layout']
    keep_hand = not cfg['options']['remove_handwriting']
    J = lambda f: json.load(open(os.path.join(work, f)))
    META, LJ = J('meta.json'), J('lines.json')
    pages = read_text(os.path.join(work, 'text.txt'))
    N = len(META)
    imgs = {p: cv2.imread(os.path.join(work, f'p{p:02d}.png'), 0) for p in range(1, N + 1)}

    # ---- global geometry (line pitch, indent kinds, column width, indent) ----
    pit = []
    for p, rows in pages.items():
        b = LJ['pages'][str(p)]['lines']
        ys = [(b[k][1] + b[k][3]) / 2 for k, kd, _ in rows if isinstance(k, int) and k < len(b) and kd in BODY]
        d = np.diff(ys); pit += list(d[d > 0])
    pitch = float(np.median(pit)) if pit else 56.0
    fixed = auto_indent(pages, LJ, pitch) if lay['auto_indent'] else []
    colw, ind = [], []
    for p, rows in pages.items():
        b = LJ['pages'][str(p)]['lines']
        num = [(k, kd) for k, kd, _ in rows if isinstance(k, int) and k < len(b)]
        rr = [b[k][2] for k, kd in num if kd in ('j', 'r', 'S')]
        ll = [b[k][0] for k, kd in num if kd in ('j', 'i')]
        if rr and ll:
            R0 = np.median(rr); colw.append(R0 - np.median(ll))
            ind += [R0 - b[k][2] for k, kd in num if kd in ('i', 'ir')]
    colw = float(np.median(colw)) if colw else 870.0
    from fontTools.ttLib import TTFont
    cmap = TTFont(os.path.join(work, 'NazB.ttf')).getBestCmap()
    pick = lambda key, auto: auto if lay[key] == 'auto' else lay[key]
    INDENT = pick('indent', round(float(np.median(ind)) if ind else 27))
    RUN_GAP = pick('run_gap', round(1.34 * pitch))
    FULL = pick('full_line', 0.574 * colw)
    WIDE = pick('wide_box', 0.402 * colw)
    ws_lo, ws_hi = lay['word_spacing']

    html, warn = [], lint(pages) + coverage(pages, LJ, N)
    for p in range(1, N + 1):
        m = META[p - 1]; img = imgs[p]; H, W = img.shape
        pg = LJ['pages'][str(p)]
        boxes, figs, rules = pg['lines'], pg['figs'], pg['rules']
        rows, extra, leaders = [], [], []
        for k, kind, text in pages.get(p, []):
            if kind == 'skip':
                continue
            if kind == 'img':
                src = figs[int(k[1:])] if isinstance(k, str) else boxes[k]
                extra.append(crop_img(img, src, p, cfg)); continue
            if kind == 'rule':
                extra.append(('rule', rules[int(str(k)[1:])])); continue
            if kind not in TEXT_KINDS:
                warn.append(f'p{p} box {k}: unknown kind {kind!r}'); continue
            if not isinstance(k, int) or k >= len(boxes):
                warn.append(f'p{p}: no line box {k}'); continue
            a, b, c, d = boxes[k]
            ov = cfg['box_override'].get(f'{p}:{k}', {})
            a, c = ov.get('x0', a), ov.get('x1', c)
            if kind in TOC:
                title, sep, number = text.partition('~~')
                found = leader(img, [a, b, c, d]) if sep else None
                if found:
                    nr, tl, base = found
                    leaders.append((len(rows), nr, tl))
                    for i, (part, sa, sc) in enumerate(((title, tl, c), (number, a, nr))):
                        part = glyph_fix(part.strip(), cmap, f'p{p} box {k}', warn)
                        rows.append([k, kind, part, sa, sc, base, i])
                    continue
                warn.append(f'p{p} box {k}: ' + ('no dot leader found in the scan' if sep else
                            'a contents line is "<title> ~~ <page number>"') + '; placed as one line')
                text = ' '.join(t.strip() for t in (title, number) if t.strip())
            base = baseline(img, boxes[k], WIDE)
            if kind != 'L':
                text = glyph_fix(text, cmap, f'p{p} box {k}', warn)
            parts = re.split(r' {2,}', text.strip())
            if kind in ('x', 'X', 'L', 'f') and len(parts) > 1:
                # pieces separated by 2+ spaces are placed where the scan has them (no collapsed gaps)
                segs = segments(img, [a, b, c, d], len(parts))
                if segs:
                    if kind != 'L':
                        segs = segs[::-1]          # RTL: the first piece is the rightmost
                    for i, (part, (sa, sc)) in enumerate(zip(parts, segs)):
                        rows.append([k, kind, part, sa, sc, base, i])
                    continue
                warn.append(f'p{p} box {k}: {len(parts)} pieces but the scan has fewer gaps; placed as one line')
            rows.append([k, kind, text, a, c, base, 0])
        sel = lambda kinds, i: [r[i] for r in rows if r[1] in kinds]
        R = float(np.median(sel(('j', 'r', 'S'), 4) or sel(BODY + ('S', 'H', 'B'), 4) or [W * .9]))
        Lm = float(np.median(sel(('j', 'i'), 3) or [R - colw]))
        full = [r for r in rows if r[1] in ('j', 'i') and r[4] - r[3] > FULL]
        coef = np.zeros(2)
        if len(full) >= 3:
            fy = np.array([r[5] for r in full], float)
            fs = np.array([line_slope(img, boxes[r[0]]) for r in full])
            coef = np.polyfit(fy, fs, 1)
            for _ in range(2):  # drop outliers and refit
                res = np.abs(np.polyval(coef, fy) - fs)
                ok = res <= max(0.006, np.percentile(res, 75))
                coef = np.polyfit(fy[ok], fs[ok], 1)
        xref = (R + Lm) / 2
        for r in rows:
            x0, y0, x1, y1 = boxes[r[0]]
            xm = (x0 + x1) / 2 if r[4] - r[3] > WIDE else (r[3] + r[4]) / 2
            r[5] = int(round(r[5] - np.polyval(coef, r[5]) * (xm - xref)))
        # the print uses an even line pitch inside a run of body text: remove the remaining scan warp
        run_ = []
        def even():
            if len(run_) > 2:
                i = np.arange(len(run_))
                fit = np.polyval(np.polyfit(i, [r[5] for r in run_], 1), i)
                for r, v in zip(run_, fit):
                    r[5] = int(round(v))
            run_.clear()
        for r in rows:
            if r[1] not in BODY:
                even(); continue
            if run_ and r[5] - run_[-1][5] > RUN_GAP:
                even()
            run_.append(r)
        even()
        divs = []
        for k, kind, text, a, c, base, seg in rows:
            right, left = c, a
            if kind in ('j', 'r', 'S', 'B', 'H'):
                right = R
            if kind in ('i', 'ir'):
                right = R - INDENT
            if kind in ('j', 'i'):
                left = Lm
            elif kind in ('r', 'ir', 'S', 'B', 'H'):
                left = right - (c - a)
            inner = rich(text, keep_hand)
            if kind != 'L':
                inner = latin_fallback(inner, cmap)
            if kind == 'B':
                inner = '<span class="bul"></span>' + inner
            d = 'ltr' if kind == 'L' else 'rtl'
            divs.append(f'<div class="ln {TEXT_KINDS[kind]}" dir="{d}" data-p="{p}" data-id="{k}" data-k="{kind}" '
                        f'data-l="{left:.1f}" data-r="{right:.1f}" data-b="{base}" data-seg="{seg}"><span class="t">{inner}</span><i class="strut"></i></div>')
        svg = [f'<svg class="art" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
        if cfg['header'] and cfg['header'].get('style') == 'banner':
            svg.append(banner(p, W, cfg['header'], img))
        for f in cfg['overlays'].get(str(p), []):
            svg.append(open(os.path.join(work, f), encoding='utf-8').read())
        for e in extra:
            if isinstance(e, tuple):
                x0, _, x1, _, yl, yr, t = e[1]
                # printed rules are horizontal: draw it level at the deskewed height of its centre
                xc, yc = (x0 + x1) / 2, (yl + yr) / 2
                yr_ = yc - np.polyval(coef, yc) * (xc - xref)
                sw = lay['rule_width'] if lay['rule_width'] != 'auto' else max(1.0, t * .6)
                svg.append(f'<path d="M{x0} {yr_:.1f}L{x1} {yr_:.1f}" stroke="{lay["rule_color"]}" stroke-width="{sw}"/>')
            else:
                svg.append(e)
        s = LJ.get('scale', 1)
        for n, nr, tl in leaders:
            y = rows[n][5] - 2 * s
            svg.append(f'<path d="M{nr + 7 * s:.0f} {y:.0f}H{tl - 8 * s:.0f}" fill="none" stroke="{lay["text_color"]}" '
                       f'stroke-width="{2.2 * s:.1f}" stroke-dasharray="{2.2 * s:.1f} {4 * s:.1f}"/>')
        if keep_hand:
            svg += [hand_img(img, hw['box']) for hw in cfg['handwriting'] if hw['page'] == p]
        svg.append('</svg>')
        x0pt, y0pt, x1pt, y1pt = m['scan']
        K = H / (y1pt - y0pt)          # scan px per pt (same for every page; see ext.py)
        html.append(f'<section class="sheet"><div class="scan" style="left:{x0pt*K:.2f}px;top:{y0pt*K:.2f}px;width:{W}px;height:{H}px">'
                    + ''.join(svg) + ''.join(divs) + '</div></section>')

    m0 = META[0]; K = m0['H'] / (m0['scan'][3] - m0['scan'][1])
    url = lambda f: 'file://' + f.replace(' ', '%20')
    fonts = ''
    ban = cfg['fonts']['banner']
    for f, w in zip(ban if isinstance(ban, list) else [ban], (500, 700)):
        fp = find_font(f)
        if fp:
            fonts += f"@font-face{{font-family:'Banner';src:url('{url(fp)}');font-weight:{w}}}\n"
        else:
            warn.append(f'banner font not found: {f}')
    for fam, f in [('Body', 'NazB.ttf'), ('Head', 'NazH.ttf')]:
        fonts += f"@font-face{{font-family:'{fam}';src:url('{f}')}}\n"
    lat = cfg['fonts']['latin']; col = lay['text_color']
    lp = find_font(lat)            # also finds a copy in per-ocr/fonts/ when it isn't installed
    if lp:
        fam = os.path.splitext(os.path.basename(lat))[0] if os.path.splitext(lat)[1] else lat
        fonts += f"@font-face{{font-family:'{fam}';src:local('{fam}'),url('{url(lp)}')}}\n"
        lat = fam
    else:
        warn.append(f'latin font not found: {lat} (Chrome will substitute)')
    if cfg['embolden'].get('latin', 0) and os.path.exists(os.path.join(work, 'LatB.ttf')):
        fonts += "@font-face{font-family:'LatinB';src:url('LatB.ttf')}\n"
        lat = 'LatinB'
    css = fonts + f'''
@page{{size:{m0["page_w"]*K:.2f}px {m0["page_h"]*K:.2f}px;margin:0}}
html,body{{margin:0;padding:0;background:#fff}}
*{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.sheet{{width:{m0["page_w"]*K:.2f}px;height:{m0["page_h"]*K-1:.2f}px;position:relative;overflow:hidden;break-after:page}}
.sheet:last-child{{break-after:auto}}
.scan{{position:absolute;top:0}}
.art{{position:absolute;left:0;top:0;overflow:visible}}
.ln{{position:absolute;white-space:nowrap;color:{col};line-height:40px;font-family:'{lat}','Body';left:0;top:0}}
.t{{display:inline-block}}
.strut{{display:inline-block;width:0;height:0}}
.b,.f,.x{{font-family:'Body'}}
.b,.x{{font-size:30px}}
.s,.h,.xh{{font-family:'Head'}}
.s,.xh{{font-size:30px}}
.h{{font-size:35px}}
.h .t{{background:#bdbdbd;padding:0 3px}}
.f{{font-size:23px}}
.l{{font-family:'{lat}';font-size:22px}}
.en{{font-family:'{lat}';font-size:.8em;unicode-bidi:isolate}}
sup{{font-size:.62em;line-height:0;vertical-align:.62em}}
.gap{{display:inline-block;width:{22*LJ.get('scale', 1):.0f}px}}
.bd{{font-family:'Head'}}
.blt{{font-family:'{lat}';font-size:1.05em}}
.u{{text-decoration:underline;text-decoration-thickness:2px;text-underline-offset:6px}}
.bul{{display:inline-block;width:18px;height:18px;margin-left:7px;
 background:radial-gradient(circle,{col} 0 2.6px,#fff 3.1px 5.2px,{col} 5.7px)}}
.ht{{font:500 21px 'Banner';fill:#fff}}
.hn{{font:500 24px 'Banner';fill:#fff}}
.c1{{font:700 36px 'Banner';fill:#fff}}
.c2{{font:700 34px 'Banner';fill:#fff}}
.ch{{font-family:'Banner';font-weight:700;fill:{col}}}
.cap{{font:500 36px 'Banner';fill:{col}}}
'''
    js = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'layout.js')).read()
    js = js.replace('WS_LO', str(ws_lo)).replace('WS_HI', str(ws_hi))
    title = cfg['title'] or 'per-ocr'
    open(os.path.join(work, 'book.html'), 'w', encoding='utf-8').write(
        f'<!doctype html><html lang="{cfg["language"]}"><head><meta charset="utf-8"><title>{title}</title>'
        f'<style>{css}</style></head><body>{"".join(html)}<script>{js}</script></body></html>')
    return dict(pages=N, indent=INDENT, run_gap=RUN_GAP, pitch=pitch, colw=colw, warnings=warn, indent_fixed=fixed)


if __name__ == '__main__':
    print(run(sys.argv[1] if len(sys.argv) > 1 else '.'))
