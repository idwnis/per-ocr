"""Independent OCR cross-check: catches single wrong letters / dots / digits that the ink-profile check misses.

Each transcribed Persian line box is read by Tesseract (LSTM, `fas` model, one line per image, crop enlarged
2x, no LLM tokens). The transcription and the OCR text are compared as letter streams (spaces, ZWNJ,
diacritics, punctuation and Arabic/Persian letter variants folded). A small substitution (1-2 letters
against 1-2 letters) marks the transcribed word as suspect, but only when Tesseract was sure of the word it
read (word confidence >= MIN_CONF): most of its own misreads have low confidence.

Measured on 17 pages of a 150 dpi book (319 body lines, one error injected per line, 3 rounds): 83% of
random wrong letters and 84% of dot confusions (ب/ت/ن, ر/ز, س/ش, ک/گ ...) caught; 13% of correct lines
flagged. RapidOCR, used before, caught 29% on the same book: it gave no usable reading for 57% of the lines.
~0.02 s/line (lines are read in batches, one tesseract process per CPU core).
Not checked: one extra or missing letter.
Optional: needs the `tesseract` binary and the Persian model `fas.traineddata` (per-ocr/tessdata/, the
TESSDATA_PREFIX folder or the system tessdata folder); without them it is skipped.
"""
import os, re, json, difflib, time, shutil, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor

FOLD = str.maketrans({'ي': 'ی', 'ى': 'ی', 'ك': 'ک',            # ي ى -> ی, ك -> ک
                      'ة': 'ه', 'ۀ': 'ه', 'ہ': 'ه', 'ە': 'ه',  # ة ۀ ہ ە -> ه
                      'أ': 'ا', 'إ': 'ا', 'ٱ': 'ا', 'آ': 'ا',  # أ إ ٱ آ -> ا
                      'ٔ': None, '‌': None, '‍': None, 'ـ': None,
                      **{chr(0x660 + d): chr(0x6F0 + d) for d in range(10)}})                  # ٠-٩ -> ۰-۹
DIAC = re.compile(r'[ً-ْٰ]')
WORD = re.compile(r'[؀-ۿ]+')
# punctuation inside the Arabic block (، ؛ ؟ ٫ ٬) and hamza: the OCR reads «،» as «ء» all the time
PUNCT = re.compile('[،؛؟ء٫٬]')
# the OCR reads ی as ئ before punctuation: not a transcription error
OCR_DOT_LOSS = {('ی', 'ئ')}
PERSIAN_KINDS = ('j', 'i', 'r', 'ir', 'S', 'B', 'H', 'f', 'x', 'X', 't', 'T')
MIN_CONF = 70            # Tesseract word confidence (0-100) below which its reading is not trusted
SCALE = 2                # crops are enlarged before OCR (150 dpi body text is too small for Tesseract)
LANG = 'fas'
ENGINE = f'tesseract-{LANG}-x{SCALE}'   # cache tag: entries from another engine are read again

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tessdata():
    """Folder holding fas.traineddata: per-ocr/tessdata/ first, then TESSDATA_PREFIX, then the system one
    (None = let tesseract use its default)."""
    for d in (os.path.join(HERE, 'tessdata'), os.environ.get('TESSDATA_PREFIX')):
        if d and os.path.isfile(os.path.join(d, f'{LANG}.traineddata')):
            return d
    return None


def available():
    """None when the check can run, else what is missing."""
    exe = shutil.which('tesseract')
    if not exe:
        return 'tesseract not found (brew install tesseract / apt install tesseract-ocr)'
    if tessdata():
        return None
    try:
        langs = subprocess.run([exe, '--list-langs'], capture_output=True, text=True, timeout=20).stdout.split()
    except Exception:
        langs = []
    if LANG in langs:
        return None
    return (f'Persian model missing: put {LANG}.traineddata (github.com/tesseract-ocr/tessdata_best) '
            f'in {os.path.join(HERE, "tessdata")}/')


def _env():
    env = dict(os.environ, OMP_THREAD_LIMIT='1')
    d = tessdata()
    if d:
        env['TESSDATA_PREFIX'] = d
    return env


def _read_batch(files):
    """Read a list of line images in one tesseract process -> [[ [word, conf], ... ] per image]."""
    out = [[] for _ in files]
    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as f:
        f.write('\n'.join(files) + '\n')
        lst = f.name
    try:
        r = subprocess.run(['tesseract', lst, 'stdout', '-l', LANG, '--psm', '7', '-c', 'tessedit_create_tsv=1'],
                           capture_output=True, env=_env())
    finally:
        os.remove(lst)
    for row in r.stdout.decode('utf-8', 'ignore').splitlines()[1:]:
        x = row.split('\t')
        if len(x) == 12 and x[0] == '5' and x[11].strip():
            i = int(x[1]) - 1
            if 0 <= i < len(out):
                out[i].append([x[11], round(float(x[10]), 1)])
    return out


def read_lines(crops, workers=None):
    """Grey line crops -> per crop [[word, conf], ...] in reading order."""
    import cv2
    if not crops:
        return []
    workers = workers or max(1, min(8, (os.cpu_count() or 2) - 1))
    with tempfile.TemporaryDirectory() as tmp:
        files = []
        for i, c in enumerate(crops):
            fn = os.path.join(tmp, f'{i:05d}.png')
            cv2.imwrite(fn, cv2.resize(c, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_CUBIC))
            files.append(fn)
        n = -(-len(files) // workers)
        chunks = [files[i:i + n] for i in range(0, len(files), n)]
        with ThreadPoolExecutor(len(chunks)) as ex:
            return [w for part in ex.map(_read_batch, chunks) for w in part]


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
    """A known OCR weakness, not a transcription error (ی read as ئ), possibly with one extra or missing
    letter / mark around it."""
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
    """[(transcribed word, what the OCR read there, index of that OCR word)] for small letter substitutions."""
    ref, hyp = PUNCT.sub(' ', ref), PUNCT.sub(' ', hyp)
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
            out.append((w, hw[Hh[j1][1]], Hh[j1][1]))
    return out


def check_line(ref, words, min_conf=MIN_CONF):
    """Transcribed line + Tesseract words [[word, conf], ...] -> [(word, ocr word)] worth a look."""
    toks = []                                   # (token, conf) in the order WORD.findall(hyp) yields them
    for w, c in words:
        toks += [(t, c) for t in WORD.findall(PUNCT.sub(' ', w))]
    if not toks:
        return []
    hyp = ' '.join(t for t, _ in toks)
    return [(w, h) for w, h, j in compare(ref, hyp) if j < len(toks) and toks[j][1] >= min_conf]


def run(work, pages, LJ, scans, pad=4):
    """pages: read_text() output. Returns ({(p, box): [(word, ocr_word)]}, summary line).
    OCR results are cached in <work>/ocr.json per box, so rebuilds only read new or moved boxes."""
    t0, flags = time.time(), {}
    cf = os.path.join(work, 'ocr.json')
    try:
        cache = json.load(open(cf, encoding='utf-8'))
        if cache.get('engine') != ENGINE:
            cache = {}
    except Exception:
        cache = {}
    lines = cache.get('lines', {})
    todo, rows = [], []
    for p, prow in pages.items():
        boxes, img = LJ['pages'][str(p)]['lines'], scans.get(p)
        if img is None:
            continue
        for k, kind, text in prow:
            if not isinstance(k, int) or k >= len(boxes) or kind not in PERSIAN_KINDS:
                continue
            ref = plain(text)
            if not WORD.findall(ref):
                continue
            x0, y0, x1, y1 = box = [int(v) for v in boxes[k]]
            key = f'{p}:{k}'
            rows.append((p, k, ref, key))
            if key in lines and lines[key][0] == box:
                continue
            crop = img[max(0, y0 - pad):y1 + pad, max(0, x0 - pad):x1 + pad]
            if crop.size:
                todo.append((key, box, crop))
    for (key, box, _), words in zip(todo, read_lines([c for _, _, c in todo])):
        lines[key] = [box, words]
    for p, k, ref, key in rows:
        if key not in lines:
            continue
        hit = check_line(ref, lines[key][1])
        if hit:
            flags[(p, k)] = hit
    json.dump({'engine': ENGINE, 'lines': lines}, open(cf, 'w', encoding='utf-8'), ensure_ascii=False)
    return flags, (f'ocr cross-check: {len(rows)} lines ({len(todo)} read now), {len(flags)} with letter '
                   f'disagreements ({time.time() - t0:.0f}s)')
