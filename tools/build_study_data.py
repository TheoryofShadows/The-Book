#!/usr/bin/env python3
"""Publish authored introductions for the interactive reader.

The crawlable page builder reads tools/chapter_intros.json directly. The
hash-routed reader fetches docs/data, so this deterministic copy keeps both
views on the same editorial source.
"""
import json
import os
import shutil
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "tools", "chapter_intros.json")


def build(out_dir):
    with open(SOURCE, encoding="utf-8") as fh:
        payload = json.load(fh)
    if (not isinstance(payload, dict) or
            not isinstance(payload.get("works"), dict) or
            not isinstance(payload.get("chapters"), dict)):
        raise SystemExit("chapter introductions must contain works and chapters objects")
    os.makedirs(out_dir, exist_ok=True)
    target = os.path.join(out_dir, "chapter_intros.json")
    # This is a published copy of authored editorial data, not a re-serialization.
    # Preserve the exact source bytes so rebuilding cannot create formatting-only
    # drift in docs/data/chapter_intros.json.
    shutil.copyfile(SOURCE, target)
    return target


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "data"))
