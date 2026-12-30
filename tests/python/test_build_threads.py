"""Validation for source links on generated research threads."""
import _tools  # noqa: F401
import unittest

from build_threads import validate_sources


class ThreadSourceValidation(unittest.TestCase):
    def test_accepts_https_sources_with_titles_and_optional_notes(self):
        self.assertEqual(validate_sources("sample", [{
            "title": "Scholarly article",
            "url": "https://example.org/article",
            "note": "Relevant discussion",
        }]), [])

    def test_accepts_an_empty_source_list(self):
        self.assertEqual(validate_sources("sample", []), [])

    def test_rejects_non_https_schemes(self):
        for url in ("http://example.org", "javascript:alert(1)", "data:text/html,x"):
            with self.subTest(url=url):
                self.assertTrue(validate_sources("sample", [{
                    "title": "Unsafe", "url": url,
                }]))

    def test_rejects_credentials_in_a_url(self):
        self.assertTrue(validate_sources("sample", [{
            "title": "Credential URL", "url": "https://user:pass@example.org/",
        }]))

    def test_rejects_missing_titles_and_urls(self):
        self.assertEqual(len(validate_sources("sample", [{"url": "https://example.org"}])), 1)
        self.assertEqual(len(validate_sources("sample", [{"title": "Missing URL"}])), 1)

    def test_rejects_malformed_ports(self):
        self.assertTrue(validate_sources("sample", [{
            "title": "Bad port", "url": "https://example.org:bad/",
        }]))

    def test_rejects_non_text_notes_and_non_list_sources(self):
        self.assertTrue(validate_sources("sample", [{
            "title": "Bad note", "url": "https://example.org", "note": 12,
        }]))
        self.assertTrue(validate_sources("sample", None))


if __name__ == "__main__":
    unittest.main()
