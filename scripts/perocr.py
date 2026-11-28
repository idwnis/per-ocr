#!/usr/bin/env python3
"""per-ocr: scanned Persian book -> rebuilt, searchable vector PDF.

  perocr.py prep    <input.pdf|image|folder> <work>   extract scans, detect lines, write t01.png... sheets
  perocr.py build   <work> [--out book_final.pdf] [--keep-previous]  render, finish, find suspect lines
  perocr.py zoom    <work> <page> <box|F1|x0,y0,x1,y1> [--z 1.4]  enlarged crop (a whole line is ~150 tokens)
  perocr.py compare <work> <pages> [--scale 0.5]       scan | output side by side (e.g. 1,7)
  perocr.py proof   <work> <page>                      every line of one page: scan above render
  perocr.py diff    <work> [old.pdf]                   what changed since previous.pdf (crops only)
  perocr.py font    <work> [--dry-run]                 detect the book's body/heading typeface + weight
  perocr.py fonts                                      re-index per-ocr/fonts/ after adding fonts

Run with: python3 -E -P perocr.py ...   (-I hides user site-packages such as pymupdf)
Every command prints a short summary; images are written into <work>, never printed.
"""
import sys, os, json, subprocess, shutil, time, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from common import load_book, find_font, find_chrome, DEFAULTS, merge


def die(msg):
    print('ERROR:', msg); sys.exit(1)


def cmd_prep(a):
    import ext, lines, embolden, cv2
    from PIL import Image
    work = os.path.abspath(a.work); os.makedirs(work, exist_ok=True)
    src = os.path.abspath(a.input)
    if not os.path.exists(src):
        die(f'input not found: {src}')
    meta = ext.run(src, work)
    # one layout scale (scan px per pt) for the whole book: resize odd pages to the median
    K = [m['H'] / (m['scan'][3] - m['scan'][1]) for m in meta]
    K0 = float(np.median(K)); resized = []
    for i, (m, k) in enumerate(zip(meta, K)):
        if abs(k / K0 - 1) > 0.005:
            f = os.path.join(work, f'p{i+1:02d}.png'); im = Image.open(f)
            nh = round((m['scan'][3] - m['scan'][1]) * K0); nw = round(im.width * nh / im.height)
            im.resize((nw, nh), Image.LANCZOS).save(f); m['W'], m['H'] = nw, nh; resized.append(i + 1)
    json.dump(meta, open(os.path.join(work, 'meta.json'), 'w'), indent=0)
    sizes = {(round(m['page_w']), round(m['page_h'])) for m in meta}
    bj = os.path.join(work, 'book.json')
    if not os.path.exists(bj):
        cfg = {'title': '', 'input': src, 'options': DEFAULTS['options'], 'header': None, 'overlays': {},
               'box_override': {}, 'erase': [], 'handwriting': []}
        json.dump(cfg, open(bj, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    cfg = load_book(work)
    body = find_font(cfg['fonts']['body'])
    if not body:
        die(f"body font {cfg['fonts']['body']} not found (install it in ~/Library/Fonts or set fonts.body in book.json)")
    if not embolden.run(work, body, cfg['embolden']['body'], cfg['embolden']['head'], find_font(cfg['fonts']['head'])):
        print('note: body font is CFF, used without emboldening')
    # detection was tuned on ~14px glyphs: bring other scans to that size (layout follows the pixels)
    if cfg['lines']['scale'] == 'auto':
        lc = cfg['lines']
        g = float(np.median([lines.glyph_scale(cv2.imread(os.path.join(work, f'p{i:02d}.png'), 0), lc['block'], lc['c'])
                             for i in range(1, len(meta) + 1)]))
        if abs(g - 1) >= 0.12:
            for i, m in enumerate(meta, 1):
                f = os.path.join(work, f'p{i:02d}.png'); im = Image.open(f)
                nw, nh = round(im.width / g), round(im.height / g)
                im.resize((nw, nh), Image.LANCZOS).save(f); m['W'], m['H'] = nw, nh
            json.dump(meta, open(os.path.join(work, 'meta.json'), 'w'), indent=0)
            print(f'scans resized by 1/{g:.2f} to the tuned glyph size')
    s, counts = lines.run(work, cfg)
    print(f'pages {len(meta)}  scan {meta[0]["W"]}x{meta[0]["H"]}px  glyph scale {s:.2f}  page sizes {sorted(sizes)}')
    if resized: print('resized to common scale:', resized)
    badges = sum(len(m['badges']) + len(m['badge_text']) for m in meta)
    print(f'scanner badge items: {badges}')
    for i, (nl, nf, nr) in enumerate(counts, 1):
        print(f'  p{i:02d}: {nl} lines' + (f', F0-F{nf-1}' if nf else '') + (f', R0-R{nr-1}' if nr else ''))
    for t in ('Times New Roman',) + tuple(cfg['fonts']['banner']):
        if not find_font(t): print('warning: font not found:', t)
    print(f'next: read {work}/t01.png ... t{len(meta):02d}.png once each, write {work}/text.txt')


def cmd_fonts(a):
    import fontindex
    rows, bad = fontindex.build()
    fa = [d for d in rows if d['persian']]
    print(f'{len(rows)} fonts indexed, {len(fa)} Persian ({len({d["shape"] for d in fa})} distinct designs), '
          f'{len(bad)} unreadable -> fonts/index.json')


def cmd_font(a):
    import fontdetect, embolden, logging
    logging.getLogger('fontTools').setLevel(logging.ERROR)
    work = os.path.abspath(a.work)
    if not os.path.exists(os.path.join(work, 'text.txt')):
        die('transcribe a few pages first: the detector renders lines from text.txt')
    t0 = time.time()
    r = fontdetect.run(work, apply=not a.dry_run)
    if not r: die('need at least 3 plain full lines (kind j/i) in text.txt')
    for k, v in r.items():
        alt = ', '.join(f'{f} {c:.3f}' for c, _, f in v['ranking'][1:4])
        print(f"{k}: {v['font']}  match {v['ranking'][0][0]:.3f}  embolden {v['em']}   (next: {alt})")
    if not a.dry_run:
        cfg = load_book(work)
        embolden.run(work, find_font(cfg['fonts']['body']), cfg['embolden']['body'], cfg['embolden']['head'],
                     find_font(cfg['fonts']['head']))
        print(f'book.json updated, fonts regenerated ({time.time()-t0:.0f}s). Check with: compare <work> <page>')


def chrome(work, html, extra, prof):
    ch = find_chrome() or die('Chrome/Chromium not found')
    cmd = [ch, '--headless=new', '--disable-gpu', f'--user-data-dir={os.path.join(work, prof)}',
           '--allow-file-access-from-files', '--no-pdf-header-footer', '--virtual-time-budget=15000',
           *extra, 'file://' + html]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


def cmd_build(a):
    import build, finish, check
    work = os.path.abspath(a.work); cfg = load_book(work)
    out = os.path.abspath(a.out or os.path.join(work, 'book_final.pdf'))
    if os.path.exists(out) and not a.no_previous:
        shutil.copy(out, os.path.join(work, 'previous.pdf'))
    if not os.path.exists(os.path.join(work, 'text.txt')):
        die(f'{work}/text.txt is missing: transcribe the t??.png sheets first')
    t0 = time.time()
    info = build.run(work)
    for w in info['warnings']: print('warning:', w)
    html = os.path.join(work, 'book.html'); pp = os.path.join(work, 'book_print.pdf')
    if os.path.exists(pp): os.remove(pp)
    p1 = chrome(work, html, [f'--print-to-pdf={pp}'], 'chrome-prof')
    p2 = chrome(work, html, ['--dump-dom'], 'chrome-prof2')
    dom, _ = p2.communicate(); p1.wait()
    open(os.path.join(work, 'book_dom.html'), 'wb').write(dom)
    if not os.path.exists(pp): die('Chrome did not write the PDF')
    n = finish.run(work, cfg, out)
    sus, sheets, total = check.run(work, os.path.join(work, 'book_dom.html'), out)
    d = json.load(open(os.path.join(work, 'check.json')))
    print(f'{out}  pages {info["pages"]}  ({time.time()-t0:.0f}s)  ToUnicode fixed {n}')
    print('median scaleX:', {k: round(v, 3) for k, v in d['median_sx'].items()}, 'indent', info['indent'], 'run_gap', info['run_gap'])
    print(f'lines {total}, suspects {len(sus)}' + (f' -> view {", ".join(os.path.basename(s) for s in sheets)}' if sheets else ''))
    for e in sus[:24]:
        print(f"  {e['p']}:{e['id']} {e['kind']} {' '.join(e['why'])}")


def parse_box(work, page, spec):
    pg = json.load(open(os.path.join(work, 'lines.json')))['pages'][str(page)]
    if spec.isdigit(): return pg['lines'][int(spec)]
    if spec[0] in 'FR': return (pg['figs'] if spec[0] == 'F' else pg['rules'])[int(spec[1:])][:4]
    return [int(v) for v in spec.split(',')]


def cmd_zoom(a):
    import cv2
    work = os.path.abspath(a.work)
    x0, y0, x1, y1 = parse_box(work, a.page, a.box)
    g = cv2.imread(os.path.join(work, f'p{a.page:02d}.png'), 0)
    c = g[max(0, y0 - a.pad):y1 + a.pad, max(0, x0 - a.pad):x1 + a.pad]
    f = os.path.join(work, f'zoom_p{a.page:02d}_{a.box.replace(",", "-")}.png')
    cv2.imwrite(f, cv2.resize(c, None, fx=a.z, fy=a.z, interpolation=cv2.INTER_CUBIC)); print(f)


def page_img(doc, i, scale):
    import pymupdf
    from PIL import Image
    pm = doc[i].get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY)
    return Image.frombytes('L', (pm.width, pm.height), pm.samples)


def cmd_compare(a):
    import pymupdf
    from PIL import Image
    work = os.path.abspath(a.work); cfg = load_book(work)
    n = pymupdf.open(os.path.join(work, 'book_final.pdf'))
    o = pymupdf.open(cfg['input']) if str(cfg['input']).lower().endswith('.pdf') and os.path.exists(cfg['input']) else None
    for i in [int(v) for v in a.pages.split(',')]:
        y = page_img(n, i - 1, a.scale)
        if o is not None:
            x = page_img(o, i - 1, a.scale)
        else:                      # image input: the extracted scan at the same height
            x = Image.open(os.path.join(work, f'p{i:02d}.png')); x = x.resize((round(x.width * y.height / x.height), y.height))
        S = Image.new('L', (x.width + y.width + 8, max(x.height, y.height)), 0); S.paste(x, (0, 0)); S.paste(y, (x.width + 8, 0))
        f = os.path.join(work, f'cmp{i:02d}.png'); S.save(f); print(f)


def cmd_proof(a):
    import check, pymupdf
    from PIL import Image
    work = os.path.abspath(a.work)
    d = json.load(open(os.path.join(work, 'check.json')))
    meta = json.load(open(os.path.join(work, 'meta.json'))); LJ = json.load(open(os.path.join(work, 'lines.json')))
    ren = check.render_pages(os.path.join(work, 'book_final.pdf'), meta)
    import cv2
    scans = {p: cv2.imread(os.path.join(work, f'p{p:02d}.png'), 0) for p in ren}
    ls = [dict(e, why=[]) for e in d['lines'] if e['p'] == a.page]
    for fn in check.sheet(work, ls, scans, ren, LJ, per=14, f=0.75):
        nf = fn.replace('suspects_', f'proof_p{a.page:02d}_'); os.replace(fn, nf); print(nf)


def cmd_diff(a):
    import pymupdf
    from PIL import Image, ImageChops
    work = os.path.abspath(a.work)
    old = pymupdf.open(a.old or os.path.join(work, 'previous.pdf')); new = pymupdf.open(os.path.join(work, 'book_final.pdf'))
    if len(old) != len(new): print('page count', len(old), '->', len(new))
    for i in range(min(len(old), len(new))):
        x, y = page_img(old, i, 2), page_img(new, i, 2)
        bb = ImageChops.difference(x, y).point(lambda v: 255 if v > 40 else 0).getbbox()
        if not bb:
            continue
        bb = (max(0, bb[0] - 10), max(0, bb[1] - 10), bb[2] + 10, bb[3] + 10)
        S = Image.new('L', (bb[2] - bb[0], 2 * (bb[3] - bb[1]) + 6), 0)
        S.paste(x.crop(bb), (0, 0)); S.paste(y.crop(bb), (0, bb[3] - bb[1] + 6))
        f = os.path.join(work, f'diff_p{i+1:02d}.png'); S.save(f)
        print(f'p{i+1}: changed {tuple(round(v / 2) for v in bb)} pt -> {f}')
    print('done')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('prep'); p.add_argument('input'); p.add_argument('work')
    p = sp.add_parser('build'); p.add_argument('work'); p.add_argument('--out'); p.add_argument('--no-previous', action='store_true')
    p = sp.add_parser('zoom'); p.add_argument('work'); p.add_argument('page', type=int); p.add_argument('box')
    p.add_argument('--z', type=float, default=1.4); p.add_argument('--pad', type=int, default=10)
    p = sp.add_parser('compare'); p.add_argument('work'); p.add_argument('pages'); p.add_argument('--scale', type=float, default=0.5)
    p = sp.add_parser('proof'); p.add_argument('work'); p.add_argument('page', type=int)
    p = sp.add_parser('diff'); p.add_argument('work'); p.add_argument('old', nargs='?')
    p = sp.add_parser('fonts')
    p = sp.add_parser('font'); p.add_argument('work'); p.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()
    globals()['cmd_' + a.cmd](a)


if __name__ == '__main__':
    main()
