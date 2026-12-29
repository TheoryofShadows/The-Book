"""Safety tests for the USFX red-letter data generator."""
import _tools  # noqa: F401
import unittest
import build_red_letters as red

class USFXParsing(unittest.TestCase):
    def test_tracks_wj_spans_through_nested_word_tags(self):
        xml = '''<usfx><book id="MAT"><c id="1"/>
        <p><v id="1" bcv="MAT.1.1"/>Before <wj>Jesus <w>said</w>, “Come</wj>
        after.<f><ft>footnote text must not leak</ft></f></p></book></usfx>'''.encode()
        verses, count = red.parse_usfx(xml)
        row = verses[("MAT", "1", "1")]
        self.assertEqual(count, 1)
        self.assertEqual(row["text"], "Before Jesus said, “Come after.")
        self.assertEqual([row["text"][a:b] for a, b in row["marked"]],
                         ["Jesus said, “Come"])

    def test_multiple_wj_ranges_remain_separate_across_paragraphs(self):
        xml = '''<usfx><book id="REV"><c id="2"/>
        <p><v id="12" bcv="REV.2.12"/><wj>To the angel</wj></p>
        <p><wj>He who has the sword</wj></p></book></usfx>'''.encode()
        verses, count = red.parse_usfx(xml)
        row = verses[("REV", "2", "12")]
        self.assertEqual(count, 2)
        self.assertEqual(row["text"], "To the angel He who has the sword")
        self.assertEqual(len(row["marked"]), 2)

    def test_footnotes_are_excluded(self):
        xml = '''<usfx><book id="MAT"><c id="1"/>
        <p><v id="1"/><wj>Yes<f><ft>NOT SCRIPTURE</ft></f> indeed</wj></p>
        </book></usfx>'''.encode()
        verses, _ = red.parse_usfx(xml)
        self.assertEqual(verses[("MAT", "1", "1")]["text"], "Yes indeed")

    def test_ignores_books_outside_the_nine(self):
        xml = b'''<usfx><book id="GEN"><c id="1"/>
        <p><v id="1"/><wj>Not in scope</wj></p></book></usfx>'''
        verses, count = red.parse_usfx(xml)
        self.assertEqual(verses, {})
        self.assertEqual(count, 0)

class Alignment(unittest.TestCase):
    def test_maps_partial_speech_to_character_offsets(self):
        source = "He answered, “Come with me now.”"
        reader = "He answered, “Come with me now!”"
        start, end = source.index("Come"), source.index(".”") + 1
        ranges = red.align_marked_ranges(source, [(start, end)], reader, "MAT.1.1")
        self.assertEqual([reader[a:b] for a, b in ranges], ["Come with me now"])

    def test_separate_segments_do_not_swallow_black_text(self):
        source = "First words black interruption second words"
        first = (source.index("First"), source.index("black") - 1)
        second = (source.index("second"), len(source))
        ranges = red.align_marked_ranges(source, [first, second], source, "REV.2.12")
        self.assertEqual([source[a:b] for a, b in ranges],
                         ["First words", "second words"])


    def test_fully_marked_verse_survives_edition_wording_difference(self):
        source = "“Jerusalem, Jerusalem, who kills the prophets!”"
        reader = "“Jerusalem, Jerusalem, the city that kills the prophets!”"
        ranges = red.align_marked_ranges(source, [(0, len(source))], reader, "MAT.23.37")
        self.assertEqual(ranges, [[0, len(reader)]])

    def test_hyphen_spacing_does_not_break_a_marked_word(self):
        source = "He has a sharp two-edged sword"
        reader = "He has a sharp two- edged sword"
        start, end = source.index("two"), len(source)
        ranges = red.align_marked_ranges(source, [(start, end)], reader, "REV.2.12")
        self.assertEqual([reader[a:b] for a, b in ranges], ["two- edged sword"])

    def test_unmatched_marked_word_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "cannot safely align"):
            red.align_marked_ranges("Jesus said", [(0, 10)], "Jesus spoke", "MAT.1.1")

    def test_unmarked_word_differences_do_not_block_alignment(self):
        source = "He said Jesus will come soon"
        reader = "He said that Jesus will come soon"
        start, end = source.index("Jesus"), source.index(" soon")
        ranges = red.align_marked_ranges(source, [(start, end)], reader, "MAT.1.1")
        self.assertEqual([reader[a:b] for a, b in ranges], ["Jesus will come"])

if __name__ == "__main__":
    unittest.main()
