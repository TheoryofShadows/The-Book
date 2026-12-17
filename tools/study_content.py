"""Deterministic validation primitives for source-aware Scripture study items.

This module deliberately does not generate theological or historical claims.
It validates that authored study cards point to known evidence records and
carry an explicit evidence class before the publishing pipeline can consume them.
"""
from dataclasses import dataclass
from typing import Iterable, Mapping, Optional, Sequence

EVIDENCE_CLASSES = frozenset({
    "TEXT", "DATASET", "SOURCE", "SCHOLARLY_RANGE",
    "TRADITIONAL_CLAIM", "EDITORIAL", "USER_NOTE",
})


@dataclass(frozen=True)
class EvidenceRef:
    """An inspectable reference into a local corpus or attributed source."""
    evidence_id: str
    evidence_class: str
    label: str
    uri: Optional[str] = None

    def validate(self) -> Sequence[str]:
        errors = []
        if not self.evidence_id.strip():
            errors.append("evidence_id is required")
        if self.evidence_class not in EVIDENCE_CLASSES:
            errors.append("unknown evidence_class: %s" % self.evidence_class)
        if not self.label.strip():
            errors.append("evidence label is required")
        if self.uri and not (self.uri.startswith("https://") or self.uri.startswith("/") or self.uri.startswith("urn:")):
            errors.append("evidence URI must be https, site-relative, or urn")
        return errors


@dataclass(frozen=True)
class StudyCard:
    """A claim/explanation with explicit provenance and a reader-facing label."""
    card_id: str
    heading: str
    body: str
    evidence: tuple[EvidenceRef, ...]
    claim_scope: str = ""

    def validate(self) -> Sequence[str]:
        errors = []
        if not self.card_id.strip():
            errors.append("card_id is required")
        if not self.heading.strip():
            errors.append("heading is required")
        if not self.body.strip():
            errors.append("body is required")
        if not self.evidence:
            errors.append("at least one evidence reference is required")
        for index, ref in enumerate(self.evidence):
            errors.extend("evidence[%d]: %s" % (index, issue) for issue in ref.validate())
        if self.claim_scope not in {"direct-text", "dataset-record", "attributed-source", "qualified-reconstruction", "tradition-specific", "editorial", "reader-private"}:
            errors.append("claim_scope must identify the claim's boundaries")
        return errors


def validate_cards(cards: Iterable[StudyCard], known_evidence_ids: Mapping[str, object]) -> list[str]:
    """Return deterministic errors for invalid cards or dangling evidence IDs."""
    errors = []
    seen = set()
    for card in cards:
        if card.card_id in seen:
            errors.append("duplicate card_id: %s" % card.card_id)
        seen.add(card.card_id)
        errors.extend("%s: %s" % (card.card_id, issue) for issue in card.validate())
        for ref in card.evidence:
            if ref.evidence_id not in known_evidence_ids:
                errors.append("%s: unresolved evidence_id %s" % (card.card_id, ref.evidence_id))
    return errors


def require_valid_cards(cards: Iterable[StudyCard], known_evidence_ids: Mapping[str, object]) -> None:
    """Raise ValueError on validation failures; useful as a build gate."""
    errors = validate_cards(cards, known_evidence_ids)
    if errors:
        raise ValueError("Study content validation failed:\n- " + "\n- ".join(errors))
