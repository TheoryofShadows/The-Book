#!/usr/bin/env python3
"""Stamp the reader's own files with a content hash in every built HTML page.

  python3 tools/stamp_assets.py docs

Writes ?v=<8 hex chars of the file's sha256> onto assets/app.js,
assets/app.css and assets/startup-guard.js wherever a built page loads them,
so a phone that kept an old copy of one of them asks for a new address the
moment that file changes, and gets it. Unchanged files keep their stamp, so a
rebuild with nothing changed writes the same bytes.

Run after tools/minify_assets.py (the hash is of the bytes actually served)
and before tools/build_sw.py. The committed docs/index.html is never stamped:
only the built copy is, and the single-file offline copy is built from the
unstamped source before this runs.

Standard library only.
"""
import hashlib
import os
import re
import sys

ASSETS = ("app.js", "app.css", "startup-guard.js")
REF = re.compile(r'(?P<attr>\b(?:src|href)=")(?P<path>(?:https://thebookandme\.com/|(?:\.{1,2}/|/)?(?:[^":?#]*/)?)'
                 r'assets/(?P<name>app\.js|app\.css|startup-guard\.js))(?:\?v=[0-9a-f]+)?"')


def digest(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:8]


def stamp(root):
    hashes = {}
    for name in ASSETS:
        p = os.path.join(root, "assets", name)
        if os.path.isfile(p):
            hashes[name] = digest(p)
    pages = changed = refs = 0
    stamped = set()
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in ("assets", "data", "g")]
        for fn in files:
            if not fn.endswith(".html") or fn == "the-book.html":
                continue
            path = os.path.join(folder, fn)
            with open(path, encoding="utf-8") as fh:
                body = fh.read()

            def sub(m):
                nonlocal refs
                h = hashes.get(m.group("name"))
                if not h:
                    return m.group(0)
                refs += 1
                stamped.add(m.group("name"))
                return '%s%s?v=%s"' % (m.group("attr"), m.group("path"), h)

            new = REF.sub(sub, body)
            pages += 1
            if new != body:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(new)
                changed += 1
    return hashes, pages, changed, refs, stamped


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else "docs"
    hashes, pages, changed, refs, stamped = stamp(root)
    if "app.js" not in hashes:
        raise SystemExit("stamp_assets: no assets/app.js under " + root)
    index = os.path.join(root, "index.html")
    with open(index, encoding="utf-8") as fh:
        home = fh.read()
    for name in hashes:
        if ("assets/" + name) in home and name not in stamped:
            raise SystemExit("stamp_assets: index.html loads assets/%s but it was not stamped" % name)
    print("  stamped %d references in %d of %d pages: %s"
          % (refs, changed, pages, ", ".join("%s=%s" % kv for kv in sorted(hashes.items()))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
