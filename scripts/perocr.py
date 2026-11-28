#!/usr/bin/env python3
"""per-ocr: scanned Persian book -> rebuilt, searchable vector PDF.

  perocr.py prep    <input.pdf|image|folder> <work>   extract scans, detect lines, write t01.png... sheets
  perocr.py build   <work> [--out book_final.pdf] [--keep-previous]  render, finish, find suspect lines
  perocr.py zoom    <work> <page> <box|F1|x0,y0,x1,y1|p:box> ... [--z 1.4]  enlarged crops in ONE image (~150 tokens/line)
  perocr.py compare <work> <pages> [--scale 0.5]       scan | output side by side (e.g. 1,7)
  perocr.py proof   <work> <page>                      every line of one page: scan above render
  perocr.py diff    <work> [old.pdf]                   what changed since previous.pdf (crops only)
  perocr.py fonts                                      list per-ocr/fonts/ into fonts/index.json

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
    for n in embolden.ensure(work, cfg, find_font):
        print('note:', n)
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
    import embolden, re
    wf = os.path.join(work, 'weight.json')
    auto = cfg['embolden']['body'] == 'auto'
    calibrate = auto and not os.path.exists(wf)      # first build: measure the weight on the scan
    for it in range(3 if calibrate else 1):
        for n in embolden.ensure(work, cfg, find_font):   # book.json weights changed -> regenerate fonts
            print('note:', n)
        info = build.run(work)
        html = os.path.join(work, 'book.html'); pp = os.path.join(work, 'book_print.pdf')
        if os.path.exists(pp): os.remove(pp)
        p1 = chrome(work, html, [f'--print-to-pdf={pp}'], 'chrome-prof')
        p2 = chrome(work, html, ['--dump-dom'], 'chrome-prof2')
        dom, _ = p2.communicate(); p1.wait()
        open(os.path.join(work, 'book_dom.html'), 'wb').write(dom)
        if not os.path.exists(pp): die('Chrome did not write the PDF')
        n = finish.run(work, cfg, out)
        sus, sheets, total = check.run(work, os.path.join(work, 'book_dom.html'), out, ocr=cfg['check']['ocr'])
        d = json.load(open(os.path.join(work, 'check.json'), encoding='utf-8'))
        if not calibrate:
            break
        em = embolden.resolve(work, cfg)['body']
        px = float(re.search(rb'data-size_b="([\d.]+)"', dom).group(1)) if b'data-size_b' in dom else 30.0
        st = d['stroke']
        new = embolden.calibrate(em, st['scan'], st['render'], px) if st['scan'] else em
        done = it == 2 or abs(new - em) < 0.0015
        json.dump(dict(body=em if done else new, scan_stroke=st['scan'], render_stroke=st['render'],
                       body_px=round(px, 2)), open(wf, 'w'))     # keep the weight the PDF was built with
        if done:
            break
    for w in info['warnings']: print('warning:', w)
    if info['indent_fixed']:
        f = info['indent_fixed']
        print(f'auto-indent: {len(f)} line kinds corrected: ' + ', '.join(f[:12]) + (' ...' if len(f) > 12 else ''))
    em = embolden.resolve(work, cfg)
    if auto:
        print(f"weight: body {em['body']} head {em['head']} (auto, weight.json; scan stroke {d['stroke']['scan']}px, "
              f"render {d['stroke']['render']}px)" + (' — calibrated' if calibrate else ''))
    print(f'{out}  pages {info["pages"]}  ({time.time()-t0:.0f}s)  ToUnicode fixed {n}')
    print('median scaleX:', {k: round(v, 3) for k, v in d['median_sx'].items()}, 'indent', info['indent'], 'run_gap', info['run_gap'])
    print(f'lines {total}, suspects {len(sus)}' + (f' -> view {", ".join(os.path.basename(s) for s in sheets)}' if sheets else ''))
    if d.get('ocr_msg'): print(d['ocr_msg'])
    for e in sus[:24]:
        o = ' '.join(f'«{a}»≠ocr«{b}»' for a, b in e.get('ocr', [])[:3])
        print(f"  {e['p']}:{e['id']} {e['kind']} {' '.join(e['why'])}" + (f'  {o}' if o else ''))
    oc = [f"{e['p']}:{e['id']}" for e in sus if e.get('ocr')]
    if oc:
        print(f'ocr suspects: check them in one image: zoom {work} ' + ' '.join(oc[:16]))


def parse_box(work, page, spec):
    pg = json.load(open(os.path.join(work, 'lines.json')))['pages'][str(page)]
    if spec.isdigit(): return pg['lines'][int(spec)]
    if spec[0] in 'FR': return (pg['figs'] if spec[0] == 'F' else pg['rules'])[int(spec[1:])][:4]
    return [int(v) for v in spec.split(',')]


def cmd_zoom(a):
    """One or more boxes -> one image. Items: <box> on <page>, or <page>:<box> (any page), F#/R#, x0,y0,x1,y1."""
    import cv2
    from PIL import Image, ImageDraw
    work = os.path.abspath(a.work); tiles = []
    items = ([a.page] if ':' in a.page else []) + a.box
    if not items: die('zoom: name at least one box')
    for spec in items:
        pg, sp = (int(spec.split(':')[0]), spec.split(':')[1]) if ':' in spec else (int(a.page), spec)
        try:
            x0, y0, x1, y1 = parse_box(work, pg, sp)
        except (IndexError, KeyError, ValueError):
            die(f'zoom: no box {sp} on page {pg}')
        g = cv2.imread(os.path.join(work, f'p{pg:02d}.png'), 0)
        c = g[max(0, y0 - a.pad):y1 + a.pad, max(0, x0 - a.pad):x1 + a.pad]
        tiles.append((f'{pg}:{sp}', Image.fromarray(cv2.resize(c, None, fx=a.z, fy=a.z, interpolation=cv2.INTER_CUBIC))))
    tag = tiles[0][0].replace(':', '_').replace(',', '-') + (f'_+{len(tiles) - 1}' if len(tiles) > 1 else '')
    f = os.path.join(work, f'zoom_p{tag}.png')
    if len(tiles) == 1:
        tiles[0][1].save(f)
    else:
        W = max(t.width for _, t in tiles); S = Image.new('L', (W, sum(t.height + 16 for _, t in tiles)), 255)
        dr, y = ImageDraw.Draw(S), 0
        for lab, t in tiles:
            dr.text((3, y + 2), lab, fill=0); y += 14; S.paste(t, (W - t.width, y)); y += t.height + 2
        S.save(f)
    print(f)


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
    p = sp.add_parser('zoom'); p.add_argument('work'); p.add_argument('page'); p.add_argument('box', nargs='*')
    p.add_argument('--z', type=float, default=1.4); p.add_argument('--pad', type=int, default=10)
    p = sp.add_parser('compare'); p.add_argument('work'); p.add_argument('pages'); p.add_argument('--scale', type=float, default=0.5)
    p = sp.add_parser('proof'); p.add_argument('work'); p.add_argument('page', type=int)
    p = sp.add_parser('diff'); p.add_argument('work'); p.add_argument('old', nargs='?')
    p = sp.add_parser('fonts')
    a = ap.parse_args()
    globals()['cmd_' + a.cmd](a)


if __name__ == '__main__':
    main()
