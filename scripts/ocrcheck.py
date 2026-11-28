"""Independent OCR cross-check: catches single wrong letters / dots / digits that the ink-profile check misses.

Each transcribed Persian line box is read by RapidOCR (PP-OCRv5 Arabic, recognition only, ~0.1 s/line, no
LLM tokens). The transcription and the OCR text are compared as letter streams (spaces, ZWNJ, diacritics and
Arabic/Persian letter variants folded, because the OCR model gets those wrong all the time). A small
substitution (1-2 letters against 1-2 letters) marks the transcribed word as suspect.

Measured on 4 pages (96 lines, 1186 words), one error injected per line: 93% of random wrong letters and
81% of realistic dot confusions (ب/ت/ن, ر/ز, س/ش, ک/گ ...) caught; 3 correct lines flagged. The OCR's own
weaknesses are ignored: dot loss of Persian-only letters (چ→ج ژ→ز پ→ب/ی گ→ک), آ/أ/ا, ی/ي, ه/ة/ۀ.
Not checked: one extra or missing letter (the OCR itself drops/adds one on ~22% of correct lines).
Optional: without `pip install "rapidocr[rtl]" onnxruntime` it is skipped.
"""
import os, re, json, difflib, time

FOLD = str.maketrans({'ي': 'ی', 'ى': 'ی', 'ك': 'ک',            # ي ى -> ی, ك -> ک
                      'ة': 'ه', 'ۀ': 'ه', 'ہ': 'ه', 'ە': 'ه',  # ة ۀ ہ ە -> ه
                      'أ': 'ا', 'إ': 'ا', 'ٱ': 'ا', 'آ': 'ا',  # أ إ ٱ آ -> ا
                      'ٔ': None, '‌': None, '‍': None, 'ـ': None,
                      **{chr(0x660 + d): chr(0x6F0 + d) for d in range(10)}})                  # ٠-٩ -> ۰-۹
DIAC = re.compile(r'[ً-ْٰ]')
WORD = re.compile(r'[؀-ۿ]+')
# the OCR reads a dotted Persian letter as its Arabic base (or ی as ئ): not a transcription error
OCR_DOT_LOSS = {('چ', 'ج'), ('ژ', 'ز'), ('پ', 'ب'), ('گ', 'ک'), ('پ', 'ی'), ('ی', 'ئ')}
PERSIAN_KINDS = ('j', 'i', 'r', 'ir', 'S', 'B', 'H', 'f', 'x', 'X')
MIN_SCORE = 0.6          # below this the OCR line itself is unreliable

_engine = None


def available():
    try:
        import rapidocr, onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def engine():
    global _engine
    if _engine is None:
        import logging
        from rapidocr import EngineType, LangRec, ModelType, OCRVersion, RapidOCR
        logging.getLogger('RapidOCR').setLevel(logging.ERROR)
        _engine = RapidOCR(params={
            'Rec.engine_type': EngineType.ONNXRUNTIME, 'Rec.lang_type': LangRec.ARABIC,
            'Rec.model_type': ModelType.MOBILE, 'Rec.ocr_version': OCRVersion.PPOCRV5,
            'Global.log_level': 'error'})
    return _engine


def plain(t):
    """Transcription line -> the Persian text that is printed in the box (no markup, no Latin runs)."""
    t = re.sub(r'\[\[.*?\]\]|\^.*?\^', ' ', t)
    return re.sub(r'\{/?\w+\}', ' ', t)


def letters(s):
    out = []
    for wi, w in enumerate(WORD.findall(s)):
        out += [(c, wi) for c in DIAC.sub('', w.translate(FOLD))]
    return out


def benign(rs, hs):
    """A known OCR weakness, not a transcription error: dot loss (پ->ب), possibly with one extra or
    missing letter / mark around it (پی->ب, ی،->ئ, ژ->ثز)."""
    def same(a, b):
        return len(a) == len(b) and all(x == y or (x, y) in OCR_DOT_LOSS for x, y in zip(a, b))
    if same(rs, hs):
        return True
    if len(rs) == len(hs) + 1:
        return any(same(rs[:i] + rs[i + 1:], hs) for i in range(len(rs)))
    if len(hs) == len(rs) + 1:
        return any(same(rs, hs[:i] + hs[i + 1:]) for i in range(len(hs)))
    return False


def compare(ref, hyp):
    """[(transcribed word, what the OCR read there)] for small letter substitutions."""
    R, Hh = letters(ref), letters(hyp)
    rw, hw = WORD.findall(ref), WORD.findall(hyp)
    sm = difflib.SequenceMatcher(None, [c for c, _ in R], [c for c, _ in Hh], autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op != 'replace' or i2 - i1 > 2 or j2 - j1 > 2:
            continue
        rs, hs = ''.join(c for c, _ in R[i1:i2]), ''.join(c for c, _ in Hh[j1:j2])
        if benign(rs, hs):
            continue
        w = rw[R[i1][1]]
        if not any(o[0] == w for o in out):
            out.append((w, hw[Hh[j1][1]]))
    return out


def run(work, pages, LJ, scans, pad=4):
    """pages: read_text() output. Returns ({(p, box): [(word, ocr_word)]}, summary line).
    OCR results are cached in <work>/ocr.json per box, so rebuilds only read new or moved boxes."""
    t0, flags, n, fresh = time.time(), {}, 0, 0
    cf = os.path.join(work, 'ocr.json')
    try:
        cache = json.load(open(cf, encoding='utf-8'))
    except Exception:
        cache = {}
    for p, rows in pages.items():
        boxes, img = LJ['pages'][str(p)]['lines'], scans.get(p)
        if img is None:
            continue
        for k, kind, text in rows:
            if not isinstance(k, int) or k >= len(boxes) or kind not in PERSIAN_KINDS:
                continue
            ref = plain(text)
            if not WORD.findall(ref):
                continue
            x0, y0, x1, y1 = box = [int(v) for v in boxes[k]]
            key = f'{p}:{k}'
            if key in cache and cache[key][0] == box:
                txt, score = cache[key][1], cache[key][2]
            else:
                crop = img[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad]
                if crop.size == 0:
                    continue
                r = engine()(crop, use_det=False, use_cls=False, use_rec=True)
                txt = r.txts[0] if r is not None and r.txts else ''
                score = round(float(r.scores[0]), 3) if r is not None and r.scores else 0.0
                cache[key] = [box, txt, score]; fresh += 1
            n += 1
            if score < MIN_SCORE or not txt:
                continue
            hit = compare(ref, txt)
            if hit:
                flags[(p, k)] = hit
    json.dump(cache, open(cf, 'w', encoding='utf-8'), ensure_ascii=False)
    return flags, (f'ocr cross-check: {n} lines ({fresh} read now), {len(flags)} with letter disagreements '
                   f'({time.time() - t0:.0f}s)')
