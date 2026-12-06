"""Charles 1917 section headings and Greek-siglum apparatus for 1 Enoch.

Headings are taken from Gutenberg #77935 (Charles 1917, 1962 impression),
with italic/bold markup dropped and typographic apostrophes straightened to
match the rest of this volume. They are attached as chapter `subtitles`,
never as verses: the reader shows them as a small heading, and search,
for_voice and the audio renderer ignore them.

Greek parallels that Charles marks with the siglum G^g (the Akhmîm / Gizeh
fragment) are split out of the Ethiopic verse into verse `alts`. The siglum
is Charles's own wording; the invented label "Greek version:" is not kept.
"""

from __future__ import annotations

import re

# Chapter number -> headings Charles prints above that chapter (or, for a
# mid-chapter verse-range heading, at the top of the chapter it belongs to).
# Order is the order Charles prints them, broader section first.
SUBTITLES: dict[int, list[str]] = {
    1: [
        "I-XXXVI.",
        "I-V. Parable of Enoch on the Future Lot of the Wicked and the Righteous.",
    ],
    6: [
        "VI-XI. The Fall of the Angels: the Demoralisation of Mankind: the "
        "Intercession of the Angels on behalf of Mankind. The Dooms pronounced "
        "by God on the Angels: the Messianic Kingdom (a Noah fragment).",
    ],
    12: [
        "XII-XVI. Dream Vision of Enoch: his intercession for Azâzêl and the "
        "fallen Angels: and his announcement to them of their first and final doom.",
    ],
    17: [
        "XVII-XXXVII. Enoch's Journeys through the Earth and Sheol.",
        "XVII-XIX. The First Journey.",
    ],
    20: [
        "XX. Names and Functions of the Seven Archangels.",
    ],
    21: [
        "XXI-XXXVI. The Second Journey of Enoch.",
        "XXI. Preliminary and final place of punishment of the fallen angels (stars).",
    ],
    22: [
        "XXII. Sheol, or the Underworld.",
    ],
    23: [
        "XXIII. The Fire that deals with the Luminaries of Heaven.",
    ],
    24: [
        "XXIV. XXV. The Seven Mountains in the North-West and the Tree of Life.",
    ],
    27: [
        "XXVII. The Purpose of the Accursed Valley.",
    ],
    28: [
        "XXVIII-XXXIII. Further Journey to the East.",
    ],
    34: [
        "XXXIV. XXXV. Enoch's Journey to the North.",
    ],
    36: [
        "XXXVI. The Journey to the South.",
    ],
    37: [
        "THE PARABLES.",
        "XXXVII-LXXI.",
    ],
    38: [
        "XXXVIII-XLIV. The First Parable.",
        "XXXVIII. The Coming Judgement of the Wicked.",
    ],
    39: [
        "XXXIX. The Abode of the Righteous and of the Elect One: the Praises of the Blessed.",
    ],
    40: [
        "XL. XLI. 2. The Four Archangels.",
    ],
    41: [
        "XLI. 3-9. Astronomical Secrets.",
    ],
    42: [
        "XLII. The Dwelling-places of Wisdom and of Unrighteousness.",
    ],
    43: [
        "XLIII. XLIV. Astronomical Secrets.",
    ],
    45: [
        "XLV-LVII. The Second Parable.",
        "The Lot of the Apostates: the New Heaven and the New Earth.",
    ],
    46: [
        "XLVI. The Head of Days and the Son of Man.",
    ],
    47: [
        "XLVII. The Prayer of the Righteous for Vengeance and their Joy at its coming.",
    ],
    48: [
        "XLVIII. The Fount of Righteousness: the Son of Man—the Stay of the "
        "Righteous: Judgement of the Kings and the Mighty.",
    ],
    49: [
        "XLIX. The Power and Wisdom of the Elect One.",
    ],
    50: [
        "L. The Glorification and Victory of the Righteous: the Repentance of the Gentiles.",
    ],
    51: [
        "LI. The Resurrection of the Dead, and the Separation by the Judge of "
        "the Righteous and the Wicked.",
    ],
    52: [
        "LII. The Seven Metal Mountains and the Elect One.",
    ],
    53: [
        "LIII. LIV. 6. The Valley of Judgement: the Angels of Punishment: "
        "the Communities of the Elect One.",
    ],
    54: [
        "LIV. 7-LV. 2. Noachic Fragment on the first World Judgement.",
    ],
    55: [
        "LV. 3-LVI. 4. Final Judgement of Azâzêl, the Watchers and their children.",
    ],
    56: [
        "LVI. 5-8. Last struggle of heathen Powers against Israel.",
    ],
    57: [
        "LVII. The Return from the Dispersion.",
    ],
    58: [
        "LVIII-LXXI. The Third Parable.",
        "LVIII. The Blessedness of the Saints.",
    ],
    59: [
        "LIX. The Lights and the Thunder.",
    ],
    60: [
        "LX. Book of Noah—a Fragment.",
        "Quaking of the Heaven: Behemoth and Leviathan: the Elements.",
    ],
    61: [
        "LXI. Angels go off to measure Paradise: the Judgement of the Righteous "
        "by the Elect One: the Praise of the Elect One and of God.",
    ],
    62: [
        "LXII. Judgement of the Kings and the Mighty: Blessedness of the Righteous.",
    ],
    63: [
        "LXIII. The unavailing Repentance of the Kings and the Mighty.",
    ],
    64: [
        "LXIV. Vision of the fallen Angels in the Place of Punishment.",
    ],
    65: [
        "LXV. Enoch foretells to Noah the Deluge and his own Preservation.",
    ],
    66: [
        "LXVI. The Angels of the Waters bidden to hold them in Check.",
    ],
    67: [
        "LXVII. God's Promise to Noah: Places of Punishment of the Angels and of the Kings.",
    ],
    68: [
        "LXVIII. Michael and Raphael astonied at the Severity of the Judgement.",
    ],
    69: [
        "LXIX. The Names and Functions of the (fallen Angels and) Satans: the secret Oath.",
    ],
    70: [
        "LXX. The final Translation of Enoch.",
    ],
    71: [
        "LXXI. Two earlier Visions of Enoch.",
    ],
    72: [
        "THE BOOK OF THE COURSES OF THE HEAVENLY LUMINARIES. (LXXII-LXXXII.)",
        "LXXII. The Sun.",
    ],
    73: [
        "LXXIII. The Moon and its Phases.",
    ],
    74: [
        "LXXIV. LXXV. The Lunar Year.",
    ],
    76: [
        "LXXVI. The Twelve Winds and their Portals.",
    ],
    77: [
        "LXXVII. The Four Quarters of the World: the Seven Mountains, the Seven Rivers, &c.",
    ],
    78: [
        "LXXVIII. The Sun and Moon: the Waxing and Waning of the Moon.",
    ],
    79: [
        "LXXIX-LXXX. 1. Recapitulation of several of the Laws.",
    ],
    80: [
        "LXXX. 2-8. Perversion of Nature and the heavenly Bodies owing to the Sin of Men.",
    ],
    81: [
        "LXXXI. The Heavenly Tablets and the Mission of Enoch.",
    ],
    82: [
        "LXXXII. Charge given to Enoch: the four Intercalary Days: the Stars "
        "which lead the Seasons and the Months.",
    ],
    83: [
        "THE DREAM-VISIONS. (LXXXIII-XC.)",
        "LXXXIII. LXXXIV. First Dream-Vision on the Deluge.",
    ],
    85: [
        "LXXXV-XC. The Second Dream-Vision of Enoch: the History of the World "
        "to the Founding of the Messianic Kingdom.",
    ],
    86: [
        "LXXXVI. The Fall of the Angels and the Demoralization of Mankind.",
    ],
    87: [
        "LXXXVII. The Advent of the Seven Archangels.",
    ],
    88: [
        "LXXXVIII. The Punishment of the Fallen Angels by the Archangels.",
    ],
    89: [
        "LXXXIX. 1-9. The Deluge and the Deliverance of Noah.",
        "LXXXIX. 10-27. From the Death of Noah to the Exodus.",
        "LXXXIX. 28-40. Israel in the Desert, the Giving of the Law, the Entrance into Palestine.",
        "LXXXIX. 41-50. From the Time of the Judges till the Building of the Temple.",
        "LXXXIX. 51-67. The Two Kingdoms of Israel and Judah, to the Destruction of Jerusalem.",
        "LXXXIX. 68-71. First Period of the Angelic Rulers—from the Destruction "
        "of Jerusalem to the Return from the Captivity.",
        "LXXXIX. 72-77. Second Period—from the time of Cyrus to that of Alexander the Great.",
    ],
    90: [
        "XC. 1-5. Third Period—from Alexander the Great to the Graeco-Syrian Domination.",
        "XC. 6-12. Fourth Period—from the Graeco-Syrian Domination to the Maccabæan Revolt.",
        "XC. 13-19. The last Assault of the Gentiles on the Jews (where vv. "
        "13-15 and 16-18 are doublets).",
        "XC. 20-27. Judgement of the Fallen Angels, the Shepherds, and the Apostates.",
        "XC. 28-38. The New Jerusalem, the Conversion of the surviving Gentiles, "
        "the Resurrection of the Righteous, the Messiah.",
    ],
    91: [
        "XCI. 1-11, 18-19. Enoch's Admonition to his Children.",
        "XCI. 12-17. The Last Three Weeks.",
    ],
    92: [
        "THE CONCLUDING SECTION OF THE BOOK. (XCII-CV.)",
        "XCII. XCI. 1-10, 18-19. Enoch's Book of Admonition for his Children.",
    ],
    93: [
        "XCIII, XCI. 12-17. The Apocalypse of Weeks.",
    ],
    94: [
        "XCIV. 1-5. Admonitions to the Righteous.",
        "XCIV. 6-11. Woes for the Sinners.",
    ],
    95: [
        "XCV. Enoch's Grief: fresh Woes against the Sinners.",
    ],
    96: [
        "XCVI. Grounds of Hopefulness for the Righteous: Woes for the Wicked.",
    ],
    97: [
        "XCVII. The Evils in Store for Sinners and the Possessors of unrighteous Wealth.",
    ],
    98: [
        "XCVIII. Self-indulgence of Sinners: Sin originated by Man: all Sin "
        "recorded in Heaven: Woes for the Sinners.",
    ],
    99: [
        "XCIX. Woes pronounced on the Godless, the Lawbreakers: evil Plight of "
        "Sinners in the last Days: further Woes.",
    ],
    100: [
        "C. The Sinners destroy each other: Judgement of the fallen Angels: "
        "the Safety of the Righteous: further Woes for the Sinners.",
    ],
    101: [
        "CI. Exhortation to the Fear of God: all Nature fears Him, but not the Sinners.",
    ],
    102: [
        "CII. Terrors of the Day of Judgement: the adverse Fortunes of the Righteous on the Earth.",
    ],
    103: [
        "CIII. Different Destinies of the Righteous and the Sinners: fresh Objections of the Sinners.",
    ],
    104: [
        "CIV. Assurances given to the Righteous: Admonitions to Sinners and the "
        "Falsifiers of the Words of Uprightness.",
    ],
    105: [
        "CV. God and the Messiah to dwell with Man.",
    ],
    106: [
        "FRAGMENT OF THE BOOK OF NOAH. (CVI-CVII.)",
    ],
    108: [
        "CVIII. AN APPENDIX TO THE BOOK OF ENOCH.",
    ],
}

# Charles's siglum for the Gizeh Greek fragment, and the invented phrase the
# transcription used in its place.
ALT_MARK = re.compile(r"(?:Greek version:|G\^g)\s*")


def extract_alts(verses: list) -> None:
    """Split a Charles Greek parallel out of the Ethiopic verse it was joined to."""
    for verse in verses:
        text = verse.get("t") or ""
        parts = ALT_MARK.split(text, maxsplit=1)
        if len(parts) == 2 and parts[1].strip():
            verse["t"] = parts[0].strip()
            verse["alts"] = [{"label": "G^g", "t": parts[1].strip()}]


def apply(work: dict) -> None:
    """Attach verified subtitles and split G^g parallels on a 1 Enoch work."""
    if not str(work.get("id") or "").startswith("1-enoch-"):
        return
    for chapter in work.get("chapters") or []:
        extract_alts(chapter.get("verses") or [])
        n = chapter.get("n")
        heads = SUBTITLES.get(n)
        if heads:
            chapter["subtitles"] = list(heads)


def searchable_text(chapter: dict) -> str:
    """Verse and paragraph text only: no subtitles, no sigla."""
    parts = []
    for verse in chapter.get("verses") or []:
        parts.append(verse.get("t") or "")
        for alt in verse.get("alts") or []:
            parts.append(alt.get("t") or "")
    parts.extend(chapter.get("paras") or [])
    return " ".join(parts)
