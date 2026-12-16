"""Tests for deterministic provenance validation in study_content."""
import importlib.util
from pathlib import Path

MODULE_PATH = Path(__file__).parents[2] / "tools" / "study_content.py"
spec = importlib.util.spec_from_file_location("study_content", MODULE_PATH)
study_content = importlib.util.module_from_spec(spec)
spec.loader.exec_module(study_content)
EvidenceRef = study_content.EvidenceRef
StudyCard = study_content.StudyCard
validate_cards = study_content.validate_cards


def valid_card():
    return StudyCard(
        card_id="acts-1-8-geography-observation",
        heading="Observe the geographic sequence",
        body="The passage names Jerusalem, Judea and Samaria, and the earth's farthest parts.",
        evidence=(EvidenceRef("web-acts-1-8", "TEXT", "Acts 1:8 — World English Bible", "/read/acts/1/"),),
        claim_scope="direct-text",
    )


def test_valid_card_resolves_to_known_evidence():
    assert validate_cards([valid_card()], {"web-acts-1-8": object()}) == []


def test_dangling_evidence_is_rejected():
    errors = validate_cards([valid_card()], {})
    assert any("unresolved evidence_id web-acts-1-8" in error for error in errors)


def test_missing_evidence_and_scope_are_rejected():
    card = StudyCard("x", "Heading", "Body", (), "unspecified")
    errors = validate_cards([card], {})
    assert any("at least one evidence reference" in error for error in errors)
    assert any("claim_scope" in error for error in errors)


def test_duplicate_card_ids_are_rejected():
    errors = validate_cards([valid_card(), valid_card()], {"web-acts-1-8": object()})
    assert any("duplicate card_id" in error for error in errors)


def test_unknown_evidence_class_is_rejected():
    ref = EvidenceRef("x", "UNVERIFIED", "Mystery source")
    assert any("unknown evidence_class" in error for error in ref.validate())
