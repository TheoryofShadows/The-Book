#!/usr/bin/env python3
"""for_voice() drops verse and footnote markers and nothing else.

The pre-rendered voice reads every digit it is handed, so the markers that
Charles's printings leave in the running text have to go. A count, a date or
a measure is part of the text and must still be spoken.
"""

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, os.pardir, os.pardir, "tools"))
import render_audio                                             # noqa: E402
import speakable                                                # noqa: E402
import upload_audio                                             # noqa: E402

fv = speakable.for_voice


class KeepsRealNumbers(unittest.TestCase):
    def test_counts(self):
        self.assertIn("200 in all", fv("And the angels, 200 in all, came down."))
        self.assertIn("in 5 years 6 days", fv("in 5 years 6 days every year come to 30 days."))
        self.assertEqual(fv("amount to 364 days."), "amount to 364 days.")

    def test_dates(self):
        self.assertIn("2450 A.M.", fv("in the first year of the 2450 A.M. (A.M. = Anno Mundi)"))
        self.assertIn("2450 A.M.", fv("And it came to pass. 2450 A.M. And Moses went up."))
        self.assertIn("586 B.C.", fv("The city fell in 586 B.C. and burned."))

    def test_measures_and_ranges(self):
        self.assertIn("300 cubits", fv("The length was 300 cubits."))
        self.assertIn("1-9", fv("LXXXIX. 1-9. The Deluge and the Deliverance"))
        self.assertIn("5,433", fv("a height of 5,433 cubits"))

    def test_a_number_inside_a_clause_is_kept(self):
        # Possibly a footnote mark, possibly a count: spoken, not guessed away.
        self.assertIn("9", fv("the Church 9 may be confirmed"))


class DropsMarkers(unittest.TestCase):
    def test_leading_verse_number(self):
        self.assertEqual(fv("8 And then there shall be"), "And then there shall be")
        self.assertEqual(fv("1. But let every one that cometh"), "But let every one that cometh")

    def test_verse_number_after_a_sentence(self):
        self.assertEqual(fv("shall be humble. 9 And they shall not"),
                         "shall be humble. And they shall not")
        self.assertEqual(fv("of the earth. 3 [And now to you"), "of the earth. [And now to you")

    def test_trailing_footnote_mark(self):
        self.assertEqual(fv('that thou mayst teach them." 6'), 'that thou mayst teach them."')
        self.assertEqual(fv("Amen. 25"), "Amen.")

    def test_note_marks_that_count_up_inside_a_sentence(self):
        got = fv("the angels 2 of the presence, and the angels of sanctification, "
                 "3 and the angels of the spirit of fire, 4 and the angels")
        self.assertNotRegex(got, r"\d")
        self.assertIn("the angels of the presence", got)

    def test_numbered_verses_with_a_full_stop(self):
        self.assertEqual(fv('"Behold, (here) am I." 2 . And He said. 3. And he rose'),
                         '"Behold, (here) am I." And He said. And he rose')

    def test_a_count_before_a_plural_is_not_a_run(self):
        self.assertEqual(fv("in 5 years 6 days"), "in 5 years 6 days")

    def test_enumerations_in_brackets_are_kept(self):
        got = fv("The first (1) spirit is of life. The second (2) spirit is of sight")
        self.assertIn("(1)", got)
        self.assertIn("(2)", got)

    def test_verse_number_then_note_mark(self):
        self.assertEqual(fv("for all eternity. 28. 8 And the Lord will appear"),
                         "for all eternity. And the Lord will appear")

    def test_a_zero_read_for_the_vocative_o(self):
        self.assertEqual(fv("I entreat Thee, 0 Lord, permit"), "I entreat Thee, O Lord, permit")

    def test_runs_are_found_across_a_chapter(self):
        got = speakable.for_voice_units(["And on the second day 1 He created",
                                         "And on the third day 2 He commanded"])
        self.assertEqual(got, ["And on the second day He created",
                               "And on the third day He commanded"])

    def test_plain_text_unchanged(self):
        s = "In the beginning, God created the heavens and the earth."
        self.assertEqual(fv(s), s)


class UnitsOf(unittest.TestCase):
    def test_verses_without_numbers_take_their_position(self):
        self.assertEqual(render_audio.units_of({"verses": [{"t": "a"}, {"t": "b"}]}),
                         [(1, "a"), (2, "b")])

    def test_printed_numbers_are_kept(self):
        self.assertEqual(render_audio.units_of({"verses": [{"v": 3, "t": "x"}]}), [(3, "x")])

    def test_prose_paragraphs_are_numbered(self):
        self.assertEqual(render_audio.units_of({"paras": ["p", {"t": "q"}]}),
                         [(1, "p"), (2, "q")])


class UploadOverwrite(unittest.TestCase):
    def test_off_by_default(self):
        self.assertFalse(upload_audio.build_parser().parse_args([]).overwrite)

    def test_on_when_asked(self):
        args = upload_audio.build_parser().parse_args(
            ["--overwrite", "--only", "jubilees/1", "--dry-run"])
        self.assertTrue(args.overwrite)
        self.assertTrue(args.dry_run)
        self.assertEqual(args.only, "jubilees/1")


class DropsSubVerseLetters(unittest.TestCase):
    """Charles letters the lines of a verse ("6a.", "b.", "7c."). The page
    keeps them; the voice must not say "six a"."""

    def test_digit_and_letter_labels(self):
        self.assertEqual(fv("6a. In those days ye shall make b. And by you shall 7c. And for you"),
                         "In those days ye shall make And by you shall And for you")

    def test_a_unit_that_opens_on_a(self):
        self.assertEqual(fv("a. But for the elect there shall be light, b. And they shall inherit"),
                         "But for the elect there shall be light, And they shall inherit")

    def test_a_statute_number_is_not_a_label(self):
        self.assertEqual(fv("Statute 6i. Concerning that which is left"),
                         "Statute 6i. Concerning that which is left")

    def test_a_lone_letter_in_unlettered_text_is_kept(self):
        self.assertEqual(fv("Take the letter b. And then go."), "Take the letter b. And then go.")


if __name__ == "__main__":
    unittest.main()
