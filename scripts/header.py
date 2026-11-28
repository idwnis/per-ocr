"""Measure the "banner" running head (black tapered bar, white title + page number, ornament) on a scan.

Returns [y_centre, ornament_edge_or_None, number_x, title_x, ornament_x] in scan pixels — the values
book.json header.pages takes — or None when the page has no bar (e.g. a chapter opener).
Even-type: bar thick on the left (title there), ornament + number at the right end. Odd-type: mirrored.
Geometry matches build.banner(): bar ends 80px from the ornament anchor, ornament ~12..81px wide.
"""
import numpy as np, cv2


def runs(mask):
    m = np.concatenate([[0], mask.astype(np.int8), [0]]); d = np.diff(m)
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def measure(g):
    H, W = g.shape
    top = g[:int(H * .16)]
    dark = (top < 100).astype(np.uint8)
    dark = cv2.morphologyEx(dark, cv2.MORPH_CLOSE, np.ones((5, 15), np.uint8))   # bridge the white text
    n, l, st, _ = cv2.connectedComponentsWithStats(dark)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, 2]))
    x, y, w, h, _ = st[k]
    if w < W * .45:
        return None
    m = (l == k)
    colh = m.sum(axis=0)
    xs = np.nonzero(colh > 0)[0]
    xa, xb = int(xs.min()), int(xs.max())
    raw = top < 100
    # per column: top/bottom of the bar's real dark pixels and enclosed white (= text) pixels
    yt, yb_, wh = np.full(W, -1.0), np.full(W, -1.0), np.zeros(W)
    prev = None
    for c in range(xa, xb + 1):
        col = m[:, c] & raw[:, c]
        # the bar = a dark run 20..65px tall (white text splits it: join gaps < 12px); follow it across
        rr = []
        for a_, b_ in runs(col):
            if rr and a_ - rr[-1][1] < 12: rr[-1][1] = b_
            else: rr.append([a_, b_])
        rr = [r for r in rr if 20 <= r[1] - r[0] <= 65]
        if not rr:
            continue
        r = min(rr, key=lambda r: abs((r[0] + r[1]) / 2 - prev)) if prev is not None else max(rr, key=lambda r: r[1] - r[0])
        prev = (r[0] + r[1]) / 2
        yt[c], yb_[c] = r[0], r[1] - 1
        wh[c] = (~raw[r[0]:r[1], c]).sum()
    ok = yt >= 0
    if ok.sum() < 50:
        return None
    base = np.median(wh[ok])                      # speckle level of the bar itself
    cx = np.nonzero(ok & (wh >= base + 4))[0]
    groups = []
    for c in cx:
        if groups and c - groups[-1][1] <= 40:
            groups[-1][1] = c
        else:
            groups.append([c, c])
    groups = [gr for gr in groups if gr[1] - gr[0] >= 6]
    if len(groups) < 2:
        return None
    # the bar is slanted: take its centre at mid-page, where deskewing leaves text in place
    mid = np.arange(W // 2 - 60, W // 2 + 60)
    mid = mid[ok[mid] & (wh[mid] < base + 4)] if ok[W // 2 - 60:W // 2 + 60].any() else np.nonzero(ok)[0]
    yc = int(round(float(np.median((yt[mid] + yb_[mid]) / 2)) - 2.5))   # -3: bias vs scan on 6 clean pages
    title = max(groups, key=lambda gr: gr[1] - gr[0])
    even = (title[0] + title[1]) / 2 < (xa + xb) / 2       # title on the left = even-type page
    # the ornament overlaps the last ~85px of the bar: its curls are not text
    if even:
        inner = [gr for gr in groups if gr[1] < xb - 85]
        if len(inner) < 2: return None
        num = inner[-1]; tx = min(gr[0] for gr in inner[:-1])
        return [yc, int(xb - 1), int(round(sum(num) / 2)), int(tx), None]
    inner = [gr for gr in groups if gr[0] > xa + 85]
    if len(inner) < 2: return None
    num = inner[0]; tx = max(gr[1] for gr in inner[1:])
    return [yc, None, int(round(sum(num) / 2)), int(tx), int(xa - 12)]
