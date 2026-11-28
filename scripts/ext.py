"""Extract one grayscale scan per page (+ scanner badges) -> pNN.png, meta.json.

Input: a PDF (scanner app output or any image-only PDF), one image, or a folder of images.
meta.json: [{"page_w","page_h","scan":[x0,y0,x1,y1] (pt),"W","H","badges":[...],"badge_text":[...]}]
"""
import os, sys, json, glob
import pymupdf
from PIL import Image

A4 = (595.0, 842.0)
BADGE_WORDS = ('camscanner', 'scanned with', 'adobe scan', 'genius scan', 'scanbot', 'tapscanner')


def save_gray(pm, path, max_h=None):
    if pm.alpha:
        pm = pymupdf.Pixmap(pm, 0)
    if pm.n != 1:
        pm = pymupdf.Pixmap(pymupdf.csGRAY, pm)
    pm.save(path)
    im = Image.open(path)
    if max_h and im.height > max_h:     # very large scans: keep the pipeline in its tuned range
        im = im.resize((round(im.width * max_h / im.height), max_h), Image.LANCZOS)
        im.save(path)
    return im.size


def from_pdf(src, out):
    d = pymupdf.open(src)
    meta = []
    for i, p in enumerate(d):
        n = i + 1
        pw, ph = p.rect.width, p.rect.height
        infos = p.get_image_info(xrefs=True)
        big = [im for im in infos if im['xref'] and
               (im['bbox'][2] - im['bbox'][0]) * (im['bbox'][3] - im['bbox'][1]) > 0.35 * pw * ph]
        rec = dict(page_w=pw, page_h=ph, badges=[], badge_text=[])
        if len(big) == 1:
            im = big[0]
            pm = pymupdf.Pixmap(d, im['xref'])
            if pm.colorspace and pm.colorspace.n > 3:     # CMYK
                pm = pymupdf.Pixmap(pymupdf.csRGB, pm)
            W, H = save_gray(pm, os.path.join(out, f'p{n:02d}.png'), max_h=3000)
            rec['scan'] = [round(v, 3) for v in im['bbox']]
        else:                       # vector / multi-strip page: rasterise it
            pm = p.get_pixmap(dpi=200, colorspace=pymupdf.csGRAY)
            W, H = save_gray(pm, os.path.join(out, f'p{n:02d}.png'))
            rec['scan'] = [0, 0, pw, ph]
        rec['W'], rec['H'] = W, H
        # small images = scanner badges
        k = 0
        for im in infos:
            if im in big or not im['xref']:
                continue
            bw = im['bbox'][2] - im['bbox'][0]
            if bw > 0.25 * pw:
                continue
            pm = pymupdf.Pixmap(d, im['xref'])
            sm = [x for x in p.get_images(full=True) if x[0] == im['xref']]
            if sm and sm[0][1]:
                pm = pymupdf.Pixmap(pm, pymupdf.Pixmap(d, sm[0][1]))
            f = f'wm{n:02d}_{k}.png'; pm.save(os.path.join(out, f)); k += 1
            rec['badges'].append(dict(file=f, bbox=[round(v, 3) for v in im['bbox']]))
        for b in p.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                for s in l['spans']:
                    t = s['text'].strip()
                    near = any(abs(s['bbox'][1] - bd['bbox'][1]) < 30 for bd in rec['badges'])
                    if t and (near or any(w in t.lower() for w in BADGE_WORDS)):
                        rec['badge_text'].append(dict(text=s['text'], origin=s['origin'], size=s['size'],
                                                      color=s['color'], bbox=s['bbox']))
        meta.append(rec)
    return meta


def from_images(files, out):
    meta = []
    for i, f in enumerate(files):
        n = i + 1
        im = Image.open(f).convert('L')
        if im.height > 3000:
            im = im.resize((round(im.width * 3000 / im.height), 3000), Image.LANCZOS)
        im.save(os.path.join(out, f'p{n:02d}.png'))
        W, H = im.size
        pw, ph = A4
        s = min(pw / W, ph / H)
        x0 = (pw - W * s) / 2
        meta.append(dict(page_w=pw, page_h=ph, scan=[x0, 0, x0 + W * s, H * s], W=W, H=H, badges=[], badge_text=[]))
    return meta


def run(src, out):
    os.makedirs(out, exist_ok=True)
    if os.path.isdir(src):
        files = sorted(f for f in glob.glob(os.path.join(src, '*'))
                       if f.lower().endswith(('.png', '.jpg', '.jpeg', '.tif', '.tiff', '.webp', '.bmp')))
        meta = from_images(files, out)
    elif src.lower().endswith('.pdf'):
        meta = from_pdf(src, out)
    else:
        meta = from_images([src], out)
    json.dump(meta, open(os.path.join(out, 'meta.json'), 'w'), indent=0)
    return meta


if __name__ == '__main__':
    m = run(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else '.')
    print(len(m), 'pages')
