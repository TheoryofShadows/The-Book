#!/usr/bin/env python3
"""Build small per-work reader shards from the site's authored study notes."""
import json
import os
import re
import shutil
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "tools", "chapter_intros.json")


def _group_chapters(entries, label):
    grouped = {}
    for key, entry in entries.items():
        if not isinstance(key, str) or "/" not in key:
            raise SystemExit("invalid %s key: %r" % (label, key))
        wid, slug = key.split("/", 1)
        if not wid or not slug:
            raise SystemExit("invalid %s key: %r" % (label, key))
        grouped.setdefault(wid, {})[slug] = entry
    return grouped


def build(out_dir):
    with open(SOURCE, encoding="utf-8") as fh:
        payload = json.load(fh)
    if (not isinstance(payload, dict) or
            not isinstance(payload.get("works"), dict) or
            not isinstance(payload.get("chapters"), dict)):
        raise SystemExit("chapter introductions must contain works and chapters objects")

    notes_path = os.path.join(out_dir, "chapter_notes.json")
    if not os.path.isfile(notes_path):
        notes_path = os.path.join(ROOT, "docs", "data", "chapter_notes.json")
    with open(notes_path, encoding="utf-8") as fh:
        notes_payload = json.load(fh)
    notes = notes_payload.get("notes")
    if not isinstance(notes, dict):
        raise SystemExit("chapter notes must contain a notes object")

    manifest_path = os.path.join(out_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        manifest_path = os.path.join(ROOT, "docs", "data", "manifest.json")
    with open(manifest_path, encoding="utf-8") as fh:
        manifest = json.load(fh)
    manifest_work_ids = {
        work.get("id")
        for section in manifest.get("sections", [])
        for work in section.get("works", [])
        if isinstance(work, dict) and isinstance(work.get("id"), str)
    }

    os.makedirs(out_dir, exist_ok=True)
    # Keep the full byte-identical editorial copy for audits and page builds.
    target = os.path.join(out_dir, "chapter_intros.json")
    shutil.copyfile(SOURCE, target)

    intro_by_work = _group_chapters(payload["chapters"], "chapter introduction")
    notes_by_work = _group_chapters(notes, "chapter note")
    work_ids = manifest_work_ids | set(payload["works"]) | set(intro_by_work) | set(notes_by_work)

    shard_dir = os.path.join(out_dir, "chapter-intros")
    os.makedirs(shard_dir, exist_ok=True)
    for name in os.listdir(shard_dir):
        if name.endswith(".json"):
            os.remove(os.path.join(shard_dir, name))

    for wid in sorted(work_ids):
        if not re.fullmatch(r"[a-z0-9-]+", wid):
            raise SystemExit("unsafe work id in study data: %r" % wid)
        shard = {
            "works": ({wid: payload["works"][wid]} if wid in payload["works"] else {}),
            "chapters": intro_by_work.get(wid, {}),
            "notes": notes_by_work.get(wid, {}),
        }
        path = os.path.join(shard_dir, wid + ".json")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(shard, fh, ensure_ascii=False, separators=(",", ":"))
            fh.write("\n")
    return target


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "docs", "data"))
