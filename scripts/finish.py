"""Chrome PDF (scan-pixel pages) -> final PDF: vector downscale to the real page size, optional scanner
badge, metadata, and ToUnicode repair (Chrome writes Arabic presentation forms; map them back with NFKC)."""
import pymupdf, re, unicodedata, os, json, sys


def fit(src_pdf, meta, cfg, work):
    src = pymupdf.open(src_pdf); out = pymupdf.open()
    for i in range(len(src)):
        m = meta[i]
        p = out.new_page(width=m['page_w'], height=m['page_h'])
        p.show_pdf_page(p.rect, src, i)
        if not cfg['options']['remove_scanner_badge']:
            for b in m['badges']:
                p.insert_image(pymupdf.Rect(b['bbox']), filename=os.path.join(work, b['file']))
            for t in m['badge_text']:
                c = t['color']; rgb = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
                p.insert_text(t['origin'], t['text'], fontsize=t['size'], fontname='helv', color=rgb)
    if cfg['title']:
        out.set_metadata({'title': cfg['title']})
    out.set_language(cfg['language'])
    return pymupdf.open('pdf', out.tobytes(garbage=4, deflate=True))


H = rb'<([0-9A-Fa-f]+)>'


def uni(h):
    return bytes.fromhex(h.decode()).decode('utf-16-be')


def fix_tounicode(d):
    n = 0
    def norm(t):
        nonlocal n
        if any('ﭐ' <= c <= '﷿' or 'ﹰ' <= c <= 'ﻼ' for c in t):
            n += 1; return unicodedata.normalize('NFKC', t).strip()
        return t
    for x in range(1, d.xref_length()):
        if not d.xref_is_stream(x):
            continue
        s = d.xref_stream(x)
        if b'begincmap' not in s:
            continue
        m = {}
        for blk in re.findall(rb'beginbfchar(.*?)endbfchar', s, re.S):
            for a, b in re.findall(H + rb'\s*' + H, blk):
                m[int(a, 16)] = uni(b)
        for blk in re.findall(rb'beginbfrange(.*?)endbfrange', s, re.S):
            for a, b, arr in re.findall(H + rb'\s*' + H + rb'\s*\[(.*?)\]', blk, re.S):
                for g, h in zip(range(int(a, 16), int(b, 16) + 1), re.findall(H, arr)):
                    m[g] = uni(h)
            blk = re.sub(H + rb'\s*' + H + rb'\s*\[.*?\]', b'', blk, flags=re.S)
            for a, b, c in re.findall(H + rb'\s*' + H + rb'\s*' + H, blk):
                base = uni(c)
                for i, g in enumerate(range(int(a, 16), int(b, 16) + 1)):
                    m[g] = base[:-1] + chr(ord(base[-1]) + i)
        if not m:
            continue
        items = [f'<{g:04X}> <{norm(t).encode("utf-16-be").hex().upper()}>' for g, t in sorted(m.items())]
        body = ''.join(f'{len(items[i:i+100])} beginbfchar\n' + '\n'.join(items[i:i + 100]) + '\nendbfchar\n'
                       for i in range(0, len(items), 100))
        a = min(k for k in (s.find(b'beginbfchar'), s.find(b'beginbfrange')) if k >= 0)
        a = s.rfind(b'\n', 0, a) + 1; b = s.find(b'endcmap')
        d.update_stream(x, s[:a] + body.encode() + s[b:])
    return n


def run(work, cfg, out_pdf):
    meta = json.load(open(os.path.join(work, 'meta.json')))
    d = fit(os.path.join(work, 'book_print.pdf'), meta, cfg, work)
    n = fix_tounicode(d)
    d.save(out_pdf, garbage=4, deflate=True)
    return n
