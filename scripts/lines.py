"""Detect text-line boxes, figure regions and horizontal rules on every pNN.png.

Writes lines.json {"scale": s, "pages": {p: {"lines": [[x0,y0,x1,y1]], "figs": [...], "rules": [[x0,y0,x1,y1,yl,yr,t]]}}}
and the transcription sheets tNN.png (see transcription_sheet).
Thresholds were tuned on a ~150 dpi scan whose median glyph height is 14px; every size threshold is
multiplied by `scale` (auto: measured glyph height / 14, snapped to 1 when within 12%).
"""
import cv2, numpy as np, json, os, sys


def glyph_scale(g, block, c):
    b = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, block, c)
    _, _, s, _ = cv2.connectedComponentsWithStats(b)
    h = s[1:, 3]
    h = h[(s[1:, 4] >= 5) & (h >= 4) & (h < 120)]
    return float(np.median(h)) / 14.0 if len(h) > 50 else 1.0


def odd(v):
    v = int(round(v)); return v if v % 2 else v + 1


def past_margin(box, beyond, s):
    """right_margin drops everything beyond it, which also cuts the end off a line that runs past it: take
    those pieces back while each one starts where the line ends so far (a margin note stands apart)."""
    x0, y0, x1, y1 = box
    for x, y, w, h in sorted(beyond):
        if x <= x1 + 22 * s and x + w > x1 and y0 <= y + h / 2 <= y1:
            x1 = x + w
    return [x0, y0, x1, y1]


def trim_edge_noise(row, W, s):
    """Drop pieces that lie wholly in the outer 6% of the page, far from the rest of their row: shadow and
    paper-edge specks that would stretch a short line across the page. `row`: dilated [x, y, w, h]."""
    row = sorted(row)
    zone, gap, pad = 0.06 * W, 70 * s, 15 * s
    for i in range(1, len(row)):                       # left edge
        end = max(t[0] + t[2] for t in row[:i])
        if end - pad > zone:
            break
        if row[i][0] - end > gap:
            row = row[i:]; break
    for i in range(len(row) - 1, 0, -1):               # right edge
        if row[i][0] + pad < W - zone:
            break
        if row[i][0] - max(t[0] + t[2] for t in row[:i]) > gap:
            row = row[:i]
    return row


def detect(g, s, block, c, right_margin):
    H, W = g.shape
    b = cv2.adaptiveThreshold(g, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, odd(block * s), c)
    n, l, st, _ = cv2.connectedComponentsWithStats(b)
    keep = np.zeros_like(b); big = np.zeros_like(b)
    rules = []
    beyond = []
    for k in range(1, n):
        x, y, w, h, a = st[k]
        if w > 200 * s and h <= 24 * s and w > 12 * h and a / w <= 6 * s:   # thin horizontal rule (may be slanted)
            ys, xs = np.nonzero(l[y:y + h, x:x + w] == k)
            cols = np.bincount(xs, minlength=w); cy = np.bincount(xs, ys, minlength=w)
            ok = cols > 0; xc = np.nonzero(ok)[0]; yc = cy[ok] / cols[ok]
            kf = np.polyfit(xc, yc, 1)
            for _ in range(2):                                     # ignore glyphs touching the rule
                r = np.abs(np.polyval(kf, xc) - yc); m = r <= max(1.0, np.percentile(r, 80))
                kf = np.polyfit(xc[m], yc[m], 1)
            rules.append([int(x), int(y), int(x + w), int(y + h), round(float(y + np.polyval(kf, 0)), 1),
                          round(float(y + np.polyval(kf, w)), 1), round(float(np.median(cols[ok])), 1)])
            if w > 420 * s:
                continue
        if a < 5 * s * s or x < 12 * s or x + w > W - 12 * s or y < 5 * s or y + h > H - 8 * s:
            continue
        if h > 60 * s or w > 420 * s:
            big[l == k] = 255; continue
        if right_margin and x > W * right_margin:
            beyond.append((int(x), int(y), int(w), int(h))); continue
        keep[l == k] = 255
    # page edges / shadows of photographed pages: columns inked over 25% of the page height (text <= 15%)
    col = cv2.dilate((keep > 0).sum(axis=0).astype(np.float32).reshape(1, -1), np.ones((1, 5), np.uint8)).ravel()
    edge = col > 0.25 * H
    # shadow bands are often one big component (not in keep): use all ink, but only in the outer 8%
    raw = cv2.dilate((b > 0).sum(axis=0).astype(np.float32).reshape(1, -1), np.ones((1, 5), np.uint8)).ravel()
    outer = np.zeros(W, bool); outer[:int(W * .08)] = True; outer[int(W * .92):] = True
    edge |= outer & (raw > 0.25 * H)
    if edge.any():
        edge = cv2.dilate(edge.astype(np.uint8).reshape(1, -1), np.ones((1, odd(15 * s)), np.uint8)).ravel() > 0
        keep[:, edge] = 0
        beyond = [t for t in beyond if not edge[t[0]:t[0] + t[2]].any()]
    # figures / decorations: big components grown together
    figs = []
    if big.any():
        gd = cv2.dilate(big, cv2.getStructuringElement(cv2.MORPH_RECT, (odd(25 * s), odd(25 * s))))
        m, _, fs, _ = cv2.connectedComponentsWithStats(gd)
        for k in range(1, m):
            x, y, w, h, a = fs[k]
            if w * h > (70 * s) ** 2:
                figs.append([int(x), int(y), int(x + w), int(y + h)])
    d = cv2.dilate(keep, cv2.getStructuringElement(cv2.MORPH_RECT, (odd(31 * s), max(3, odd(3 * s)))))
    n, l, st, cen = cv2.connectedComponentsWithStats(d)
    boxes = [[int(v) for v in st[k][:4]] + [float(cen[k][1])] for k in range(1, n) if st[k][4] > 250 * s * s and st[k][3] > 9 * s]
    boxes.sort(key=lambda t: t[4])
    rows = []
    for x, y, w, h, cy in boxes:
        for r in rows:
            # compare with the horizontally nearest member to follow page curvature
            m = min(r, key=lambda t: max(t[0] - (x + w), x - (t[0] + t[2])))
            if abs((m[1] + m[3] / 2) - (y + h / 2)) < 17 * s:
                r.append([x, y, w, h]); break
        else:
            rows.append([[x, y, w, h]])
    res = []
    px, py = int(15 * s), max(1, int(1 * s))
    for r in rows:
        r = trim_edge_noise(r, W, s)
        x0 = min(t[0] for t in r); x1 = max(t[0] + t[2] for t in r)
        y0 = min(t[1] for t in r); y1 = max(t[1] + t[3] for t in r)
        if x1 - x0 < 25 * s:
            continue
        res.append(past_margin([x0 + px, y0 + py, x1 - px, y1 - py], beyond, s))
    res.sort(key=lambda t: (t[1] + t[3]) / 2)
    return res, figs, rules


def transcription_sheet(g, page, out, zoom):
    """Low-resolution sheet the model reads once: line numbers in the left margin, light boxes,
    F<n> figure regions (green) and R<n> rules (orange). Cropped to the content to save tokens."""
    H, W = g.shape
    items = page['lines'] + page['figs'] + [r[:4] for r in page['rules']]
    if not items:
        cv2.imwrite(out, cv2.resize(g, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_AREA)); return
    cx0 = max(0, min(t[0] for t in items) - 70); cy0 = max(0, min(t[1] for t in items) - 12)
    cx1 = min(W, max(t[2] for t in items) + 12); cy1 = min(H, max(t[3] for t in items) + 12)
    crop = g[cy0:cy1, cx0:cx1]
    im = cv2.resize(crop, None, fx=zoom, fy=zoom, interpolation=cv2.INTER_AREA)
    vis = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    P = lambda x, y: (int((x - cx0) * zoom), int((y - cy0) * zoom))
    fs = 0.42
    for k, (a, b, c, d) in enumerate(page['lines']):
        cv2.rectangle(vis, P(a - 3, b - 2), P(c + 3, d + 2), (170, 170, 255), 1)
        x, y = P(a, (b + d) / 2)
        cv2.putText(vis, str(k), (max(0, x - 28), y + 5), cv2.FONT_HERSHEY_SIMPLEX, fs, (200, 0, 0), 1, cv2.LINE_AA)
    for k, (a, b, c, d) in enumerate(page['figs']):
        cv2.rectangle(vis, P(a, b), P(c, d), (0, 160, 0), 1)
        cv2.putText(vis, f'F{k}', P(a + 4, b + 16 / zoom), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 140, 0), 1, cv2.LINE_AA)
    for k, r in enumerate(page['rules']):
        cv2.line(vis, P(r[0], r[4] + 4), P(r[2], r[5] + 4), (0, 140, 255), 1)
        x, y = P(r[0], r[4])
        cv2.putText(vis, f'R{k}', (max(0, x - 26), y + 4), cv2.FONT_HERSHEY_SIMPLEX, fs, (0, 110, 255), 1, cv2.LINE_AA)
    cv2.imwrite(out, vis, [cv2.IMWRITE_PNG_COMPRESSION, 9])


def run(work, cfg, zoom=0.55):
    meta = json.load(open(os.path.join(work, 'meta.json')))
    lc = cfg['lines']
    out = {'pages': {}}
    first = cv2.imread(os.path.join(work, 'p01.png'), 0)
    s = lc['scale']
    if s == 'auto':
        mids = [glyph_scale(cv2.imread(os.path.join(work, f'p{i:02d}.png'), 0), lc['block'], lc['c'])
                for i in range(1, len(meta) + 1)]
        s = float(np.median(mids))
        if abs(s - 1) < 0.12:
            s = 1.0
    out['scale'] = s
    counts = []
    for i in range(1, len(meta) + 1):
        g = cv2.imread(os.path.join(work, f'p{i:02d}.png'), 0)
        res, figs, rules = detect(g, s, lc['block'], lc['c'], lc['right_margin'])
        page = dict(lines=res, figs=figs, rules=rules)
        out['pages'][str(i)] = page
        transcription_sheet(g, page, os.path.join(work, f't{i:02d}.png'), zoom * s ** -1 if s > 1 else zoom)
        counts.append((len(res), len(figs), len(rules)))
    json.dump(out, open(os.path.join(work, 'lines.json'), 'w'))
    return s, counts


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(__file__))
    from common import load_book
    w = sys.argv[1] if len(sys.argv) > 1 else '.'
    print(run(w, load_book(w)))
