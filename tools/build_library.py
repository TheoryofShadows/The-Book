#!/usr/bin/env python3
"""Add further public-domain works from the cleaned texts in source/library.

    python3 tools/build_library.py [docs/data] [source/library]

Each JSON file is one work in the reader's own chapter format, prepared from
the public-domain edition credited in its notes. Keeping the structured form
preserves the printed division of works that restart their chapter numbering
in every book. A file marked "replace" supplies the text of an existing entry
that previously held only an editorial summary.
"""
from __future__ import annotations

import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dates  # noqa: E402
from positions import POSITIONS  # noqa: E402


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else "docs/data"
    raw = sys.argv[2] if len(sys.argv) > 2 else "source/library"
    manifest_path = os.path.join(out, "manifest.json")
    with open(manifest_path, encoding="utf-8") as fh:
        manifest = json.load(fh)

    loaded = []
    for path in sorted(glob.glob(os.path.join(raw, "*.json"))):
        with open(path, encoding="utf-8") as fh:
            loaded.append(json.load(fh))
    loaded.sort(key=lambda w: (w.get("order", 0), w["id"]))

    sections = {s["id"]: s for s in manifest["sections"]}
    os.makedirs(os.path.join(out, "works"), exist_ok=True)
    for spec in loaded:
        wid = spec["id"]
        work = {k: spec[k] for k in ("id", "title", "section", "note", "chapters", "source")}
        work["verified"] = False
        stance = dates.enrich(POSITIONS.get(wid))
        if stance:
            work["positions"] = stance
        if work["source"] not in manifest["sources"]:
            raise SystemExit(f"{wid}: unknown source {work['source']}")

        words = 0
        verses = 0
        for c in work["chapters"]:
            for v in c.get("verses", []):
                verses += 1
                words += v["t"].count(" ") + 1
            for p in c.get("paras", []):
                words += p.count(" ") + 1
        entry = {
            "id": wid,
            "title": work["title"],
            "note": work["note"],
            "chapters": len(work["chapters"]),
            "verses": verses,
            "words": words,
            "versified": verses > 0,
            "source": work["source"],
            "positions": stance or None,
            "verified": False,
        }
        # A very large secondary work can be marked online-only: it is read on
        # the site like any other, but the single-file offline edition leaves
        # it out so that file stays under its size ceiling.
        if spec.get("onlineOnly"):
            entry["onlineOnly"] = True

        section = sections.get(work["section"])
        if section is None:
            raise SystemExit(f"{wid}: unknown section {work['section']}")
        existing = [(s, i) for s in manifest["sections"]
                    for i, w in enumerate(s["works"]) if w["id"] == wid]
        if spec.get("replace"):
            if len(existing) != 1:
                raise SystemExit(f"{wid}: expected one existing entry to fill")
            s, i = existing[0]
            s["works"][i] = entry
        elif existing:
            raise SystemExit(f"{wid}: already in the library")
        elif spec.get("after"):
            ids = [w["id"] for w in section["works"]]
            if spec["after"] not in ids:
                raise SystemExit(f"{wid}: cannot place after {spec['after']}")
            section["works"].insert(ids.index(spec["after"]) + 1, entry)
        else:
            section["works"].append(entry)

        with open(os.path.join(out, "works", wid + ".json"), "w", encoding="utf-8") as fh:
            json.dump(work, fh, ensure_ascii=False, separators=(",", ":"))
        print(f"  {wid}: {len(work['chapters'])} chapters, {words:,} words")

    totals = {"works": 0, "chapters": 0, "verses": 0, "words": 0}
    for s in manifest["sections"]:
        for w in s["works"]:
            totals["works"] += 1
            for k in ("chapters", "verses", "words"):
                totals[k] += w[k]
    totals["sections"] = len(manifest["sections"])
    manifest["totals"] = totals
    with open(manifest_path, "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, separators=(",", ":"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
