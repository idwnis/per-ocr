"""Layout tests on synthetic pages (no book scans, no Chrome).

Run:  python3 -E -P tests/test_layout.py
"""
import json, os, sys, tempfile, unittest
import numpy as np, cv2

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import build, common, embolden, lines


def page(w=1000, h=800):
    return np.full((h, w), 255, np.uint8)


def word_row(g, x0, x1, y, h=18):
    """Glyph-sized dark blocks, 10px wide with 6px gaps, from x0 to exactly x1."""
    for x in range(x0, x1 - 9, 16):
        cv2.rectangle(g, (x, y), (x + 9, y + h - 1), 0, -1)
    cv2.rectangle(g, (x1 - 10, y), (x1 - 1, y + h - 1), 0, -1)


def detect(g):
    return lines.detect(g, 1.0, 41, 22, 0.945)[0]


class LineBoxes(unittest.TestCase):
    def test_line_running_past_the_right_margin_keeps_its_end(self):
        g = page()
        word_row(g, 100, 985, 200)
        (box,) = detect(g)
        self.assertGreaterEqual(box[2], 978)

    def test_detached_margin_note_stays_out_of_the_box(self):
        g = page()
        word_row(g, 100, 800, 200)
        word_row(g, 962, 985, 200)
        (box,) = detect(g)
        self.assertLessEqual(box[2], 806)

    def test_noise_at_the_page_edge_does_not_widen_a_short_line(self):
        g = page()
        word_row(g, 600, 900, 200)
        word_row(g, 14, 44, 200, h=12)
        (box,) = detect(g)
        self.assertGreaterEqual(box[0], 590)

    def test_page_number_far_from_its_running_head_is_kept(self):
        g = page()
        word_row(g, 600, 900, 200)
        word_row(g, 150, 182, 200)
        (box,) = detect(g)
        self.assertLessEqual(box[0], 160)


def one_page(boxes, rules=()):
    return {'pages': {'1': {'lines': boxes, 'figs': [], 'rules': [list(r) for r in rules]}}}


RULE = [110, 1450, 500, 1456, 1452.0, 1454.0, 2.0]
TABLE_LINE = [70, 580, 870, 586, 582.0, 583.0, 2.0]
FOOT_BOXES = [[100, 1380, 900, 1420], [110, 1480, 300, 1500]]


class FootnoteRule(unittest.TestCase):
    def warnings(self, rows, rules):
        return [w for w in build.coverage({1: rows}, one_page(FOOT_BOXES, rules), 1) if 'rule' in w]

    def test_unwritten_rule_above_a_footnote_is_reported(self):
        w = self.warnings([(0, 'j', 'متن'), (1, 'L', '1. Name')], [TABLE_LINE, RULE])
        self.assertEqual(len(w), 1)
        self.assertIn('R1 rule', w[0])
        self.assertIn('p1', w[0])

    def test_written_rule_is_not_reported(self):
        self.assertEqual(self.warnings([(0, 'j', 'متن'), (1, 'L', '1. Name'), ('R0', 'rule', '')], [RULE]), [])

    def test_line_far_above_the_footnote_is_not_reported(self):
        self.assertEqual(self.warnings([(0, 'j', 'متن'), (1, 'f', '۱. نام')], [TABLE_LINE]), [])


CMAP = {ord(c): c for c in 'الفب '}


class MissingSigns(unittest.TestCase):
    def test_square_and_dash_are_not_reported_as_missing(self):
        warn = []
        build.glyph_fix('□ الف – ب', CMAP, 'p1 box 0', warn)
        self.assertEqual(warn, [])

    def test_other_missing_characters_are_still_reported(self):
        warn = []
        build.glyph_fix('الف ☆', CMAP, 'p1 box 0', warn)
        self.assertEqual(len(warn), 1)

    def test_missing_sign_is_drawn_in_the_latin_face_and_keeps_its_shape(self):
        self.assertEqual(build.latin_fallback('□ الف', CMAP), '<span class="blt">□</span> الف')

    def test_sign_the_body_font_has_is_left_alone(self):
        self.assertEqual(build.latin_fallback('□ الف', {**CMAP, ord('□'): 'box'}), '□ الف')


class RunningHead(unittest.TestCase):
    SPEC = [100, 900, 800, 50]                 # even-type page: y, ornament edge, number x, title x

    def banner(self, p, **h):
        return build.banner(p, 1000, h, page(1000, 1600))

    def test_page_numbers_can_change_offset_from_a_page_on(self):
        h = dict(pages={'20': self.SPEC, '40': self.SPEC}, page_offset={'1': 0, '36': 1})
        self.assertIn('>۲۰<', self.banner(20, **h))
        self.assertIn('>۴۱<', self.banner(40, **h))

    def test_plain_number_offset_still_works(self):
        self.assertIn('>۱۴<', self.banner(4, pages={'4': self.SPEC}, page_offset=10))

    def test_chapter_title_can_change_from_a_page_on(self):
        h = dict(pages={'20': self.SPEC, '40': self.SPEC}, even_title={'1': 'نخست', '36': 'دوم'})
        before, after = self.banner(20, **h), self.banner(40, **h)
        self.assertIn('>نخست<', before)
        self.assertIn('>دوم<', after)
        self.assertNotIn('دوم', before)
        self.assertNotIn('نخست', after)

    def test_pinned_page_is_drawn_although_the_scan_shows_no_bar(self):
        self.assertIn('<rect', self.banner(5, pin={'5': self.SPEC}))

    def test_pages_without_a_pin_are_still_measured(self):
        self.assertEqual(self.banner(6, pin={'5': self.SPEC}), '')

    def test_skip_wins_over_pin(self):
        self.assertEqual(self.banner(5, pin={'5': self.SPEC}, skip=[5]), '')


def contents_row():
    """number (x 100-140)  ......  title (x 700-950) on one 1000px wide row."""
    g = page(1000, 300)
    word_row(g, 100, 140, 100, h=20)
    for x in range(150, 690, 7):
        cv2.rectangle(g, (x, 116), (x + 2, 118), 0, -1)
    word_row(g, 700, 950, 100, h=20)
    return g


class ContentsRow(unittest.TestCase):
    BOX = [100, 96, 950, 126]

    def test_leader_splits_number_and_title(self):
        nr, tl, base = build.leader(contents_row(), self.BOX)
        self.assertAlmostEqual(nr, 140, delta=8)
        self.assertAlmostEqual(tl, 700, delta=8)
        self.assertAlmostEqual(base, 119, delta=4)

    def test_leader_whose_dots_ran_together_is_found(self):
        g = page(1000, 300)
        word_row(g, 100, 140, 100, h=20)
        for a, b in ((150, 215), (218, 262)):          # short leader scanned as two thin strokes
            cv2.rectangle(g, (a, 116), (b, 118), 0, -1)
        word_row(g, 272, 950, 100, h=20)
        found = build.leader(g, self.BOX)
        self.assertIsNotNone(found)
        self.assertAlmostEqual(found[0], 140, delta=8)
        self.assertAlmostEqual(found[1], 272, delta=8)

    def test_speck_above_the_leader_is_not_mistaken_for_text(self):
        g = contents_row()
        cv2.rectangle(g, (420, 103), (424, 107), 0, -1)
        nr, tl, _ = build.leader(g, self.BOX)
        self.assertAlmostEqual(nr, 140, delta=8)
        self.assertAlmostEqual(tl, 700, delta=8)

    def test_small_digit_next_to_the_number_belongs_to_the_number(self):
        g = contents_row()
        cv2.rectangle(g, (146, 105), (151, 110), 0, -1)       # ۰ sits above the dots
        self.assertAlmostEqual(build.leader(g, self.BOX)[0], 152, delta=3)

    def html(self, text):
        with tempfile.TemporaryDirectory() as work:
            cv2.imwrite(os.path.join(work, 'p01.png'), contents_row())
            json.dump([dict(page_w=600, page_h=180, W=1000, H=300, scan=[0, 0, 600, 180], badges=[], badge_text=[])],
                      open(os.path.join(work, 'meta.json'), 'w'))
            json.dump(one_page([self.BOX]), open(os.path.join(work, 'lines.json'), 'w'))
            open(os.path.join(work, 'text.txt'), 'w', encoding='utf-8').write('@1\n' + text + '\n')
            embolden.ensure(work, common.load_book(work), common.find_font)
            info = build.run(work)
            return open(os.path.join(work, 'book.html'), encoding='utf-8').read(), info['warnings']

    @unittest.skipUnless(common.find_font(common.DEFAULTS['fonts']['body']), 'body font not installed')
    def test_toc_line_places_title_and_number_and_draws_the_leader(self):
        out, warn = self.html('0 t عنوان فصل ~~ ۱۲')
        self.assertEqual(out.count('data-id="0"'), 2)
        self.assertIn('stroke-dasharray', out)
        self.assertNotIn('~~', out.split('<body>')[1].split('<script>')[0])
        self.assertEqual(warn, [w for w in warn if 'unknown kind' not in w])

    @unittest.skipUnless(common.find_font(common.DEFAULTS['fonts']['body']), 'body font not installed')
    def test_toc_line_without_separator_is_reported(self):
        _, warn = self.html('0 t عنوان فصل ۱۲')
        self.assertTrue(any('~~' in w for w in warn), warn)


if __name__ == '__main__':
    unittest.main(warnings='ignore')   # the scripts leave file handles to the garbage collector
