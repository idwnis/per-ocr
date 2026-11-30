"""OCR cross-check tests: the comparison rules, without running Tesseract.

Run:  python3 -E -P tests/test_ocrcheck.py
"""
import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scripts'))
import ocrcheck as O


def words(text, conf=95):
    return [[w, conf] for w in text.split()]


class CheckLine(unittest.TestCase):
    REF = 'استراتژی نیز عبارت است از یک برنامه عملی'

    def test_same_text_is_not_flagged(self):
        self.assertEqual(O.check_line(self.REF, words(self.REF)), [])

    def test_dot_error_in_transcription_is_flagged(self):
        bad = self.REF.replace('برنامه', 'یرنامه')
        self.assertEqual(O.check_line(bad, words(self.REF)), [('یرنامه', 'برنامه')])

    def test_persian_dotted_letter_is_checked(self):
        # RapidOCR could not tell گ from ک, Tesseract can: a wrong گ in the transcription counts
        self.assertEqual(O.check_line('گستردگی', words('کستردگی')), [('گستردگی', 'کستردگی')])

    def test_low_confidence_reading_is_ignored(self):
        hyp = words(self.REF)
        hyp[6] = ['برنامه', 40]
        bad = self.REF.replace('برنامه', 'یرنامه')
        self.assertEqual(O.check_line(bad, hyp), [])
        self.assertEqual(O.check_line(bad, hyp, min_conf=30), [('یرنامه', 'برنامه')])

    def test_comma_read_as_hamza_is_ignored(self):
        self.assertEqual(O.check_line('باورها، ارزشها', words('باورهاء ارزشها')), [])

    def test_spaces_zwnj_and_letter_variants_are_ignored(self):
        self.assertEqual(O.check_line('می‌دهد فعالیت‌های شرکت', words('می دهد فعالیتهاي شركت')), [])

    def test_word_split_by_punctuation_keeps_confidence_alignment(self):
        hyp = [['کنند،', 95], ['برنامه', 30], ['عملی', 95]]
        self.assertEqual(O.check_line('کنند برنامه غملی', hyp), [('غملی', 'عملی')])

    def test_no_reading_flags_nothing(self):
        self.assertEqual(O.check_line(self.REF, []), [])


class Setup(unittest.TestCase):
    def test_available_names_what_is_missing(self):
        msg = O.available()
        self.assertTrue(msg is None or 'tesseract' in msg or 'fas.traineddata' in msg)


@unittest.skipIf(O.available(), 'tesseract or its fas model is not installed')
class Reading(unittest.TestCase):
    def test_reads_a_batch_of_blank_lines(self):
        import numpy as np
        out = O.read_lines([np.full((30, 200), 255, np.uint8)] * 3, workers=2)
        self.assertEqual(len(out), 3)


if __name__ == '__main__':
    unittest.main(warnings='ignore')
