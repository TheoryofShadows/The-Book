"""Safety tests for the USFX red-letter data generator."""
import _tools  # noqa: F401
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from unittest.mock import patch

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

    def test_matthew_full_verse_variant_is_explicitly_allowed(self):
        reader = red.FULL_VERSE_READER_VARIANTS["MAT.23.37"]
        ranges = red.align_marked_ranges(
            "“Jerusalem, Jerusalem, the city that kills the prophets!”",
            [(0, len("“Jerusalem, Jerusalem, the city that kills the prophets!”"))],
            reader, "MAT.23.37")
        self.assertEqual(ranges, [[0, len(reader)]])

    def test_luke_full_verse_variant_is_explicitly_allowed(self):
        reader = red.FULL_VERSE_READER_VARIANTS["LUK.13.34"]
        source = "“Jerusalem, Jerusalem, the city that kills the prophets!”"
        ranges = red.align_marked_ranges(source, [(0, len(source))], reader, "LUK.13.34")
        self.assertEqual(ranges, [[0, len(reader)]])

    def test_full_verse_fallback_does_not_hide_unrelated_wording_drift(self):
        with self.assertRaisesRegex(ValueError, "token streams differ"):
            red.align_marked_ranges(
                "“Jerusalem, Jerusalem, who kills the prophets!”",
                [(0, len("“Jerusalem, Jerusalem, who kills the prophets!”"))],
                "“Jerusalem, Jerusalem, an unrelated sentence!”", "MAT.23.37")

    def test_hyphen_spacing_does_not_break_a_marked_word(self):
        source = "He has a sharp two-edged sword"
        reader = "He has a sharp two- edged sword"
        start, end = source.index("two"), len(source)
        ranges = red.align_marked_ranges(source, [(start, end)], reader, "REV.2.12")
        self.assertEqual([reader[a:b] for a, b in ranges], ["two- edged sword"])

    def test_unmatched_marked_word_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "token streams differ"):
            red.align_marked_ranges("Jesus said", [(0, 10)], "Jesus spoke", "MAT.1.1")

    def test_unmarked_word_differences_also_fail_closed(self):
        source = "He said Jesus will come soon"
        reader = "He said that Jesus will come soon"
        start, end = source.index("Jesus"), source.index(" soon")
        with self.assertRaisesRegex(ValueError, "token streams differ"):
            red.align_marked_ranges(source, [(start, end)], reader, "MAT.1.1")


class SignedArchiveVerification(unittest.TestCase):
    def setUp(self):
        self.xml = b"<usfx><book id='MAT'/></usfx>"
        self.digest = hashlib.sha256(self.xml).hexdigest()
        self.manifest = f"{self.digest}  eng-web_usfx.xml\n".encode()
        self.temp = tempfile.TemporaryDirectory()
        self.archive_path = self.temp.name + "/source.zip"
        with zipfile.ZipFile(self.archive_path, "w") as archive:
            archive.writestr("eng-web_usfx.xml", self.xml)
            archive.writestr("signature.txt", self.manifest)
            archive.writestr("signature.txt.asc", b"clear-signed test fixture")
            archive.writestr("keys.asc", b"public key fixture")
        self.expected_digest = patch.object(red, "EXPECTED_XML_SHA256", self.digest)
        self.expected_digest.start()
        self.addCleanup(self.expected_digest.stop)

    def tearDown(self):
        self.temp.cleanup()

    def gpg_responses(self, fingerprint=None, verify_code=0, plaintext=None):
        fingerprint = fingerprint or red.EXPECTED_SIGNING_FINGERPRINT
        plaintext = self.manifest if plaintext is None else plaintext
        return [
            subprocess.CompletedProcess([], 0, b"", b""),  # import
            subprocess.CompletedProcess([], 0,
                f"fpr:::::::::{fingerprint}:\n".encode(), b""),  # list keys
            subprocess.CompletedProcess([], verify_code,
                (f"[GNUPG:] VALIDSIG {fingerprint} 20261228 0 0 4 0 17 8 00\n".encode()
                 if verify_code == 0 else b""), b""),  # verify
            subprocess.CompletedProcess([], 0, plaintext, b""),  # decrypt
        ]

    def test_accepts_manifest_signed_by_the_pinned_key_and_checks_hash(self):
        with patch("build_red_letters.subprocess.run",
                   side_effect=self.gpg_responses()) as runner:
            self.assertEqual(red.verify_archive(self.archive_path), self.xml)
        self.assertEqual(runner.call_count, 4)

    def test_rejects_an_archive_without_the_pinned_public_key(self):
        with patch("build_red_letters.subprocess.run",
                   side_effect=self.gpg_responses("A" * 40)) as runner:
            with self.assertRaisesRegex(ValueError, "pinned eBible signing key"):
                red.verify_archive(self.archive_path)
        self.assertEqual(runner.call_count, 2)

    def test_rejects_a_bad_signature(self):
        with patch("build_red_letters.subprocess.run",
                   side_effect=self.gpg_responses(verify_code=1)):
            with self.assertRaisesRegex(ValueError, "signature verification failed"):
                red.verify_archive(self.archive_path)

    def test_rejects_a_cleartext_manifest_that_differs_from_the_signed_text(self):
        with patch("build_red_letters.subprocess.run",
                   side_effect=self.gpg_responses(plaintext=b"tampered manifest")):
            with self.assertRaisesRegex(ValueError, "does not match the clear-signed"):
                red.verify_archive(self.archive_path)

    def test_rejects_an_xml_file_tampered_after_manifest_signing(self):
        with zipfile.ZipFile(self.archive_path, "w") as archive:
            archive.writestr("eng-web_usfx.xml", b"<usfx>tampered</usfx>")
            archive.writestr("signature.txt", self.manifest)
            archive.writestr("signature.txt.asc", b"clear-signed test fixture")
            archive.writestr("keys.asc", b"public key fixture")
        with patch("build_red_letters.subprocess.run",
                   side_effect=self.gpg_responses()):
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                red.verify_archive(self.archive_path)


    @unittest.skipUnless(shutil.which("gpg"), "GPG is not installed")
    def test_real_gpg_clear_signed_archive_end_to_end(self):
        xml = b"<usfx><book id='MAT'/></usfx>"
        digest = hashlib.sha256(xml).hexdigest()
        manifest = f"{digest}  eng-web_usfx.xml\n".encode()
        with tempfile.TemporaryDirectory() as home:
            os.chmod(home, 0o700)

            def run_gpg(*args):
                return subprocess.run(
                    ["gpg", "--batch", "--homedir", home, *args],
                    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    timeout=30)

            run_gpg("--pinentry-mode", "loopback", "--passphrase", "",
                    "--quick-generate-key",
                    "World English Bible editors <editors@ebible.org>",
                    "ed25519", "sign", "0")
            listed = run_gpg("--with-colons", "--fingerprint", "--list-keys")
            fingerprint = next(
                line.split(":")[9]
                for line in listed.stdout.decode().splitlines()
                if line.startswith("fpr:"))
            keys = run_gpg("--armor", "--export", fingerprint).stdout
            manifest_path = home + "/signature.txt"
            signature_path = home + "/signature.txt.asc"
            with open(manifest_path, "wb") as handle:
                handle.write(manifest)
            run_gpg("--pinentry-mode", "loopback", "--passphrase", "",
                    "--local-user", fingerprint, "--clearsign",
                    "--output", signature_path, manifest_path)

            archive_path = home + "/signed.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("eng-web_usfx.xml", xml)
                archive.writestr("signature.txt", manifest)
                archive.write(signature_path, "signature.txt.asc")
                archive.writestr("keys.asc", keys)

            with patch.object(red, "EXPECTED_XML_SHA256", digest), \
                 patch.object(red, "EXPECTED_SIGNING_FINGERPRINT", fingerprint):
                self.assertEqual(red.verify_archive(archive_path), xml)



if __name__ == "__main__":
    unittest.main()
