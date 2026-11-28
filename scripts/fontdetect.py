"""Find the book's typeface (and stroke weight) by rendering already-transcribed lines in every candidate
font and matching them against the scan. Costs no model tokens: Chrome renders, numpy compares.

Stage 1: every distinct Persian design in fonts/index.json (+ installed/configured fonts), few lines.
Stage 2: best candidates on more lines. Then: outline growth (embolden em) whose ink coverage matches
the scan. Body text uses kinds j/i; headings (S/H/B) are tested separately when there are enough.
"""
import os, sys, json, re, subprocess, tempfile, shutil, html as H
import numpy as np, cv2, pymupdf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_book, find_font, find_chrome, read_text, FONT_DIRS
from build import baseline, line_slope
import fontindex, embolden

PAD, ROWH, BASE = 30, 130, 80
# ink(render)/ink(scan) (Otsu on the scan) at the weight that matched the reference book by eye
# (B Nazanin + 0.0068 em). Scan blur inflates scan ink, so the target is well below 1.
INK_TARGET = 0.373


def samples(work, kinds, n):
    """n well-spread plain lines of the given kinds: (page, box, text, scan crop (deskewed), ink mask)."""
    LJ = json.load(open(os.path.join(work, 'lines.json')))['pages']
    pages = read_text(os.path.join(work, 'text.txt'))
    pool = [(p, k, t) for p, rows in pages.items() for k, kd, t in rows
            if kd in kinds and isinstance(k, int) and not re.search(r'[\[\]^{}<>A-Za-z]', t)]
    if kinds == ('j', 'i'):
        pool = [x for x in pool if len(x[2]) > 40]
    if len(pool) > n:
        pool = [pool[int(i)] for i in np.linspace(0, len(pool) - 1, n)]
    out, imgs = [], {}
    for p, k, t in pool:
        img = imgs.setdefault(p, cv2.imread(os.path.join(work, f'p{p:02d}.png'), 0))
        a, b, c, d = LJ[str(p)]['lines'][k]
        yb = baseline(img, (a, b, c, d), 0.4 * (c - a))
        sl = line_slope(img, (a, b, c, d))
        x0, y0 = a - 6, yb - BASE - 4
        crop = img[max(0, y0):y0 + ROWH + 8, max(0, x0):c + 6].astype(np.uint8)
        xc = crop.shape[1] / 2
        M = np.float32([[1, 0, 0], [-sl, 1, sl * xc]])
        crop = cv2.warpAffine(crop, M, (crop.shape[1], crop.shape[0]), borderValue=255)
        out.append(dict(p=p, k=k, text=t, w=c - a, crop=crop))
    return out


def chrome_render(fonts, lines, work, tag):
    """fonts: [(id, path)] -> {id: page image (uint8)} with one row per line, right-aligned, baseline BASE."""
    W = max(900, max(l['w'] for l in lines) + 2 * PAD); Ht = max(700, ROWH * len(lines))   # tiny @page sizes are ignored by Chrome
    face = ''.join(f"@font-face{{font-family:'f{i}';src:url('file://{p.replace(' ', '%20')}')}}\n" for i, (fid, p) in enumerate(fonts))
    rows = ''.join(f'<div class="r" data-w="{l["w"]}" data-i="{j}"><span class="t">{H.escape(l["text"])}</span><i class="s"></i></div>'
                   for j, l in enumerate(lines))
    secs = ''.join(f'<section style="font-family:\'f{i}\',serif">{rows}</section>' for i in range(len(fonts)))
    css = (f'@page{{size:{W}px {Ht}px;margin:0}}body{{margin:0}}section{{position:relative;width:{W}px;height:{Ht-1}px;'
           f'overflow:hidden;break-after:page}}.r{{position:absolute;white-space:nowrap;font-size:30px;line-height:40px;'
           f'direction:rtl;color:#000}}.t{{display:inline-block}}.s{{display:inline-block;width:0;height:0}}')
    js = '''(async()=>{await document.fonts.ready;
for(const s of document.querySelectorAll('section')){const rs=[...s.querySelectorAll('.r')];
 const nat=e=>e.querySelector('.t').getBoundingClientRect().width;
 const r=rs.map(e=>e.dataset.w/nat(e)).sort((a,b)=>a-b);const fs=30*r[Math.floor(r.length/2)];
 for(const e of rs){e.style.fontSize=fs+'px';const t=e.querySelector('.t');const sx=e.dataset.w/nat(e);
  e.style.top=(e.dataset.i*%d+%d-e.querySelector('.s').offsetTop)+'px';const ow=t.offsetWidth;
  e.style.left=(%d+ +e.dataset.w-ow)+'px';t.style.transformOrigin='100%% 50%%';t.style.transform='scaleX('+sx+')';}}})();''' % (ROWH, BASE, PAD)
    tmp = os.path.join(work, f'fontdetect_{tag}')
    shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)

    def start(batch, name):
        face = ''.join(f"@font-face{{font-family:'f{i}';src:url('file://{p.replace(' ', '%20')}')}}\n" for i, (_, p) in enumerate(batch))
        secs = ''.join(f'<section style="font-family:\'f{i}\'">{rows}</section>' for i in range(len(batch)))
        hp = os.path.join(tmp, name + '.html'); pp = os.path.join(tmp, name + '.pdf')
        open(hp, 'w', encoding='utf-8').write(f'<!doctype html><html><head><meta charset="utf-8"><style>{face}{css}</style></head><body>{secs}<script>{js}</script></body></html>')
        cmd = [find_chrome(), '--headless=new', '--disable-gpu', f'--user-data-dir={tmp}/prof_{name}', '--allow-file-access-from-files',
               '--no-pdf-header-footer', '--virtual-time-budget=20000', f'--print-to-pdf={pp}', 'file://' + hp]
        return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), pp

    def run_all(jobs, par=6):           # jobs: [(batch, name)] -> {name: (batch, pdf)}
        done, live = {}, []
        for batch, name in jobs:
            live.append((start(batch, name), batch, name))
            if len(live) >= par:
                (pr, pp), bt, nm = live.pop(0); pr.wait(); done[nm] = (bt, pp)
        for (pr, pp), bt, nm in live:
            pr.wait(); done[nm] = (bt, pp)
        return done

    out, retry = {}, []
    def collect(batch, pp):
        if not os.path.exists(pp): return False
        d = pymupdf.open(pp)
        if len(d) != len(batch): return False     # a broken font spilled onto extra pages
        for i, (fid, _) in enumerate(batch):
            pm = d[i].get_pixmap(matrix=pymupdf.Matrix(96 / 72, 96 / 72), colorspace=pymupdf.csGRAY)
            out[fid] = np.frombuffer(pm.samples, np.uint8).reshape(pm.height, pm.width)
        return True
    for nm, (bt, pp) in run_all([(fonts[i:i + 40], f'b{i}') for i in range(0, len(fonts), 40)]).items():
        if not collect(bt, pp): retry += bt
    if retry:                            # isolate the bad font(s)
        for nm, (bt, pp) in run_all([([f], f's{k}') for k, f in enumerate(retry)]).items():
            collect(bt, pp)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def ink(a):
    return a < 128


def score(page, lines):
    """mean best normalised correlation (blurred ink, small shifts) and mean ink ratio render/scan."""
    cs, rs = [], []
    for j, l in enumerate(lines):
        r = page[j * ROWH:(j + 1) * ROWH, PAD - 2:PAD + l['w'] + 2]
        if r.shape[0] < ROWH or not ink(r).any():
            cs.append(0); continue
        sc = l['crop']
        _, sb = cv2.threshold(sc, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
        rb = ink(r).astype(np.float32); sbf = (sb > 0).astype(np.float32)
        rr = cv2.GaussianBlur(rb, (0, 0), 1.5); ss = cv2.GaussianBlur(sbf, (0, 0), 1.5)
        rr = rr[3:-3, 2:-2]
        if ss.shape[0] < rr.shape[0] or ss.shape[1] < rr.shape[1]:
            cs.append(0); continue
        cs.append(float(cv2.matchTemplate(ss, rr, cv2.TM_CCOEFF_NORMED).max()))
        rs.append(rb.sum() / max(1, sbf.sum()))
    return float(np.mean(cs)), float(np.median(rs)) if rs else 0.0


def candidates(cfg):
    idx = fontindex.load()
    seen, out = set(), []
    for d in idx:
        if d['persian'] and not d['italic'] and d['shape'] not in seen:
            seen.add(d['shape']); out.append((d['file'], os.path.join(fontindex.FONT_DIR, d['file'])))
    cur = find_font(cfg['fonts']['body'])          # always include the configured/installed body font
    if cur and all(os.path.realpath(p) != os.path.realpath(cur) for _, p in out):
        out.append((os.path.basename(cur), cur))
    return out


def detect(work, kinds, n1=6, n2=14, top=6):
    cfg = load_book(work)
    s1 = samples(work, kinds, n1)
    if len(s1) < 3:
        return None
    cands = candidates(cfg)
    pages = chrome_render(cands, s1, work, 's1')
    r1 = sorted(((score(pages[f], s1)[0], f) for f, _ in cands if f in pages), reverse=True)
    best = [f for _, f in r1[:top]]
    s2 = samples(work, kinds, n2)
    paths = dict(cands)
    pages = chrome_render([(f, paths[f]) for f in best], s2, work, 's2')
    r2 = sorted(((*score(pages[f], s2), f) for f in best if f in pages), reverse=True)
    return dict(stage1=r1[:top], ranking=r2, winner=r2[0][2], path=paths[r2[0][2]], lines=s2)


def weight(work, font_path, lines, ems=(0.0, 0.003, 0.0068, 0.010, 0.014, 0.018, 0.024)):
    """Return (em, table): the outline growth whose ink coverage best matches the scan."""
    tmp = tempfile.mkdtemp(dir=work)
    fonts = []
    for e in ems:
        out = os.path.join(tmp, f'w{e:.4f}.ttf')
        embolden.grow(font_path, out, e); fonts.append((e, out))
    pages = chrome_render(fonts, lines, work, 'w')
    tab = [(e, *score(pages[e], lines)) for e, _ in fonts if e in pages]
    shutil.rmtree(tmp, ignore_errors=True)
    # interpolate the em where ink ratio crosses the target
    xs = np.array([t[0] for t in tab]); ys = np.array([t[2] for t in tab])
    em = float(np.interp(INK_TARGET, ys, xs)) if ys[0] <= INK_TARGET <= ys[-1] else float(xs[np.argmin(abs(ys - INK_TARGET))])
    return round(em, 4), tab


def run(work, apply=True):
    import logging; logging.getLogger('fontTools').setLevel(logging.ERROR)
    res = {}
    body = detect(work, ('j', 'i'))
    if not body:
        return None
    em, tab = weight(work, body['path'], body['lines'])
    res['body'] = dict(font=body['winner'], em=em, ranking=body['ranking'], weights=tab)
    head = detect(work, ('S', 'H', 'B'), n1=4, n2=8, top=4)
    if head:
        hem, htab = weight(work, head['path'], head['lines'])
        res['head'] = dict(font=head['winner'], em=hem, ranking=head['ranking'], weights=htab)
    if apply:
        p = os.path.join(work, 'book.json')
        bj = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
        bj.setdefault('fonts', {})['body'] = res['body']['font']
        bj.setdefault('embolden', {})['body'] = res['body']['em']
        if 'head' in res:
            bj['fonts']['head'] = res['head']['font']
            bj['embolden']['head'] = res['head']['em']
        json.dump(bj, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    return res
