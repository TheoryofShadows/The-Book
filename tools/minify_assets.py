#!/usr/bin/env python3
"""Minify the site's own scripts and stylesheet in a built docs/ directory.

  python3 tools/minify_assets.py docs

Used by tools/deploy_cloudflare.py on the scratch copy it deploys, never on the
files in the repository, so the committed source stays readable and every test
and tool that reads docs/assets/app.js keeps reading the real thing.

The files are classic scripts, so esbuild leaves their top-level names alone
(inline handlers and other scripts reach them by name). Comments and whitespace
go, locals are shortened. Nothing is bundled, transpiled or reordered.

Safe by construction: if esbuild is missing, fails, or returns something empty
or larger, that file is left exactly as it was and the deploy goes on with it.
Run it before tools/build_sw.py so the worker's stamp covers the files served.
"""
import os
import shutil
import subprocess
import sys

ESBUILD = "esbuild@0.25.0"
TARGETS = ("app.js", "sync.js", "shorts.js", "short-link.js", "support-go.js",
           "support-thanks.js", "sw-register.js", "app.css")


def command():
    if shutil.which("esbuild"):
        return ["esbuild"]
    if shutil.which("npx"):
        return ["npx", "--yes", ESBUILD]
    return None


def minify(base, path):
    kind = "css" if path.endswith(".css") else "js"
    with open(path, "rb") as fh:
        before = fh.read()
    try:
        out = subprocess.run(base + ["--minify", "--legal-comments=none",
                                     "--loader=" + kind],
                             input=before, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        return None, "could not run: %s" % e
    if out.returncode != 0 or not out.stdout.strip():
        return None, (out.stderr.decode("utf-8", "replace").strip()[:200] or "empty output")
    if len(out.stdout) >= len(before):
        return None, "no smaller"
    with open(path, "wb") as fh:
        fh.write(out.stdout)
    return (len(before), len(out.stdout)), ""


def main(docs):
    base = command()
    if base is None:
        print("minify: esbuild/npx not found, assets left as they are", file=sys.stderr)
        return 0
    for name in TARGETS:
        path = os.path.join(docs, "assets", name)
        if not os.path.exists(path):
            continue
        sizes, why = minify(base, path)
        if sizes:
            print("minify: %s %d -> %d bytes" % (name, sizes[0], sizes[1]))
        else:
            print("minify: %s left as is (%s)" % (name, why), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "docs"))
