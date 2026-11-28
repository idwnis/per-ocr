"""Thicken glyph outlines so the weight matches the printed book (no PDF stroking, so text is stored once).
Writes NazB.ttf (body, kinds j/i/r/ir/f/x), NazH.ttf (headings, kinds S/B/H/X) and, when
embolden.latin > 0, LatB.ttf (Latin runs and kind L) into the work folder."""
import os, math, shutil, json
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import GlyphCoordinates


def unit(x, y):
    l = math.hypot(x, y); return (x / l, y / l) if l else None


def grow(src, out, em):
    f = TTFont(src)
    if 'glyf' not in f:          # CFF fonts: no outline growth, use as is
        shutil.copy(src, out); return False
    g = f['glyf']; d = em * f['head'].unitsPerEm
    for name in f.getGlyphOrder():
        gl = g[name]
        if gl.isComposite() or gl.numberOfContours <= 0:
            continue
        pts = list(gl.coordinates); new = list(pts); start = 0
        for end in gl.endPtsOfContours:
            idx = list(range(start, end + 1)); n = len(idx); start = end + 1
            for k, i in enumerate(idx):
                px, py = pts[i]; vin = vout = None
                for j in range(1, n):
                    q = pts[idx[(k - j) % n]]; vin = unit(px - q[0], py - q[1])
                    if vin: break
                for j in range(1, n):
                    q = pts[idx[(k + j) % n]]; vout = unit(q[0] - px, q[1] - py)
                    if vout: break
                if not vin or not vout:
                    continue
                n1 = (-vin[1], vin[0]); n2 = (-vout[1], vout[0])
                c = 1 + n1[0] * n2[0] + n1[1] * n2[1]; c = max(c, 0.6)
                new[i] = (px + d * (n1[0] + n2[0]) / c, py + d * (n1[1] + n2[1]) / c)
        gl.coordinates = GlyphCoordinates(new); gl.coordinates.toInt(); gl.recalcBounds(g)
    f.save(out)
    return True


def run(work, src, body_em, head_em, head_src=None):
    ok = True
    for out, s, em in [('NazB.ttf', src, body_em), ('NazH.ttf', head_src or src, head_em)]:
        ok &= grow(s, os.path.join(work, out), em)
    return ok


def ensure(work, cfg, find_font):
    """(Re)generate the emboldened fonts when book.json fonts/embolden changed. Returns notes."""
    em = cfg['embolden']; fo = cfg['fonts']
    body, head = find_font(fo['body']), find_font(fo.get('head'))
    lat = find_font(fo['latin']) if em.get('latin', 0) else None
    stamp = dict(body=body, head=head, latin=lat, em=em)
    sp = os.path.join(work, 'fonts_stamp.json')
    have = all(os.path.exists(os.path.join(work, f)) for f in ('NazB.ttf', 'NazH.ttf')) and (not lat or os.path.exists(os.path.join(work, 'LatB.ttf')))
    if have and os.path.exists(sp) and json.load(open(sp)) == stamp:
        return []
    notes = []
    if not run(work, body, em['body'], em['head'], head):
        notes.append('body font is CFF, used without emboldening')
    if lat and not grow(lat, os.path.join(work, 'LatB.ttf'), em['latin']):
        notes.append('latin font is CFF, used without emboldening')
    json.dump(stamp, open(sp, 'w'))
    return notes
