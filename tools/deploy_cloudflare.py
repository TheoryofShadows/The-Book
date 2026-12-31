#!/usr/bin/env python3
"""Deploy the built site (docs/) to Cloudflare Pages by direct upload -- no GitHub involved.

  python3 tools/deploy_cloudflare.py [--build] [--dir docs] [--project thebookandme]
  python3 tools/deploy_cloudflare.py --stage-only        # just build the staging dir + manifest

Needs CLOUDFLARE_API_TOKEN (Pages:Edit on the account) and CLOUDFLARE_ACCOUNT_ID in the
environment.  --build runs the same steps as the deploy workflow on a COPY of the
repo, so docs/ in the working tree is never polluted with generated files.
Needs `pip install blake3`.  Never prints the token.
"""
import argparse, base64, json, mimetypes, os, shutil, subprocess, sys, urllib.request, uuid
from pathlib import Path

API = "https://api.cloudflare.com/client/v4"
SKIP = {".nojekyll", "CNAME", "_headers", "_redirects", "_routes.json", "_worker.js", ".DS_Store"}
# The policy is the home page's own <meta> policy (the widest one the site uses: it
# adds the live-status hosts the Watch box asks), so the header never blocks anything
# a page's own policy allows, and adds frame-ancestors, which a <meta> cannot carry.
# Both are enforced together, so each page is held to the stricter of the two.
# Google Analytics 4 (docs/assets/analytics.js) and Microsoft Clarity are
# allowed here too: the header and each page's own <meta> policy are both
# enforced, so the stricter one wins.
CSP = ("default-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'; "
       "frame-ancestors 'none'; img-src 'self' data: https://*.google-analytics.com "
       "https://*.googletagmanager.com https://*.clarity.ms https://c.bing.com; "
       "style-src 'self' 'unsafe-inline'; "
       "script-src 'self' https://static.cloudflareinsights.com https://www.googletagmanager.com "
       "https://*.clarity.ms; worker-src 'self'; manifest-src 'self'; "
       "connect-src 'self' https://cloudflareinsights.com https://archive.org https://*.archive.org "
       "https://kick.com https://*.google-analytics.com https://*.analytics.google.com "
       "https://*.googletagmanager.com https://*.clarity.ms https://c.bing.com; "
       "media-src 'self' blob: https://archive.org https://*.archive.org")
# The daily-reading widget is meant to be framed by other sites. Everything
# else on the origin stays unframeable. These three path spellings are all
# needed: /embed, /embed/ and /embed/* are different matches in _headers.
EMBED_CSP = ("default-src 'self'; base-uri 'self'; form-action 'self'; object-src 'none'; "
             "frame-ancestors *; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
             "script-src 'self' https://static.cloudflareinsights.com; worker-src 'self'; "
             "manifest-src 'self'; connect-src 'self' https://cloudflareinsights.com "
             "https://archive.org https://*.archive.org; "
             "media-src 'self' blob: https://archive.org https://*.archive.org")

# HSTS: six months, and deliberately NOT includeSubDomains or preload -- send.thebookandme.com
# and the mail records live on subdomains this file knows nothing about, and preload is not
# something to turn on by accident. /api/* responses come from the Worker, which sets its own
# headers (Pages does not apply this file to them).
HEADERS = f"""/*
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  Strict-Transport-Security: max-age=15552000
  X-Frame-Options: DENY
  Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=(), usb=(), accelerometer=(), gyroscope=(), magnetometer=()
  Content-Security-Policy: {CSP}
/embed
  ! X-Frame-Options
  X-Robots-Tag: noindex
  Content-Security-Policy: {EMBED_CSP}
/embed/
  ! X-Frame-Options
  X-Robots-Tag: noindex
  Content-Security-Policy: {EMBED_CSP}
/embed/*
  ! X-Frame-Options
  X-Robots-Tag: noindex
  Content-Security-Policy: {EMBED_CSP}
/the-book
  ! Content-Security-Policy
  X-Robots-Tag: noindex
/the-book.html
  ! Content-Security-Policy
  X-Robots-Tag: noindex
/sw.js
  Cache-Control: no-cache
/assets/*.png
  Cache-Control: public, max-age=604800, stale-while-revalidate=86400
/assets/*.jpg
  Cache-Control: public, max-age=604800, stale-while-revalidate=86400
/assets/*.svg
  Cache-Control: public, max-age=604800, stale-while-revalidate=86400
/favicon.ico
  Cache-Control: public, max-age=604800, stale-while-revalidate=86400
/podcast.xml
  Cache-Control: public, max-age=3600
/podcast.xsl
  Content-Type: text/xml; charset=utf-8
  X-Content-Type-Options: nosniff
https://thebookandme.pages.dev/*
  X-Robots-Tag: noindex
https://:branch.thebookandme.pages.dev/*
  X-Robots-Tag: noindex
"""
# The two rules above keep the project's own *.pages.dev addresses out of
# search results. Every page already names https://thebookandme.com/... as
# its canonical; this makes the copy on pages.dev say outright that it is not
# the one to index. Pages matches a rule on the host only when it is written
# as an absolute URL, which is why these two are.

ROUTES = json.dumps({"version": 1, "include": ["/api/*", "/guide/go", "/guide/go/*", "/podcast.xml"], "exclude": []})

def call(method, url, token, body=None, ctype="application/json"):
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.loads(r.read())

def stage(repo, out):
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(repo, out, ignore=shutil.ignore_patterns(".git", "node_modules", "__pycache__"))
    # The scratch copy has no git history, so the sitemap dates are asked of the real
    # repo here and handed down. One date for the whole library is the lie that
    # makes Google ignore lastmod: each work carries its own day.
    sys.path.insert(0, str(repo / "tools"))
    import build_pages
    os.environ["BOOK_WORK_DATES"] = json.dumps(build_pages.work_text_dates())
    os.environ["BOOK_HUB_DATES"] = json.dumps(build_pages.hub_dates())
    os.environ["BOOK_SOURCE_DATE"] = build_pages.source_date()
    os.environ["BOOK_SITE_DATE"] = build_pages.site_date()
    if not json.loads(os.environ["BOOK_WORK_DATES"]):
        print("sitemap: no per-work dates (shallow checkout or no git); "
              "chapter pages keep %s" % build_pages.PAGES_DATE, file=sys.stderr)
    for cmd in (["tools/build_study_data.py", "docs/data"],
                ["tools/build_pages.py", "docs"],
                ["tools/build_research.py", "--docs", "docs"],
                ["tools/build_daily_verse.py", "--today"],
                ["tools/build_standalone.py", "docs", "docs/the-book.html"],
                # Before the worker, so its stamp covers the bytes actually served.
                ["tools/minify_assets.py", "docs"],
                # After minifying, so the stamp is of the bytes served; before
                # the worker, so its stamp covers the stamped pages.
                ["tools/stamp_assets.py", "docs"],
                ["tools/build_sw.py", "docs"]):
        subprocess.run([sys.executable] + cmd, cwd=out, check=True, stdout=subprocess.DEVNULL)
    (out / "docs" / "_headers").write_text(HEADERS)
    # The account API (worker/worker.js) rides along as the Pages "advanced mode"
    # worker. _routes.json limits it to /api/*, /guide/go/* and /podcast.xml, so every page and asset is still
    # served as plain static files, never through a Worker invocation.
    src = repo / "worker" / "worker.js"
    if src.exists():
        shutil.copyfile(src, out / "docs" / "_worker.js")
        (out / "docs" / "_routes.json").write_text(ROUTES)
        stage_guide(out / "docs")
        stage_enoch(out / "docs")
        stage_dead(out / "docs")
        stage_worship(out / "docs")
    return out / "docs"


# The paid map guide is not in the repository (it is public). The deploy copies
# it in from GUIDE_PDF (or the default path below, when it exists) under a fresh
# random directory, and writes that path into the staged worker, which only
# hands the file to a buyer whose Stripe session it has recorded. A deploy
# without the file still works; the download then says it is not configured.
GUIDE_DEFAULT = "/workspace/thebook-stream/products/guide-private/bible-geography-map-guide.pdf"

def stage_guide(site):
    import secrets
    pdf = Path(os.environ.get("GUIDE_PDF") or GUIDE_DEFAULT)
    worker = site / "_worker.js"
    if not pdf.is_file():
        print("guide: no PDF at %s; the guide download will answer guide_not_configured" % pdf,
              file=sys.stderr)
        return
    rel = "/g/%s/%s" % (secrets.token_hex(16), "Bible-Geography-Map-Guide.pdf")
    dest = site / rel.lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdf, dest)
    code = worker.read_text(encoding="utf-8")
    if "__GUIDE_ASSET_PATH__" not in code:
        raise SystemExit("guide: the worker has no __GUIDE_ASSET_PATH__ placeholder")
    worker.write_text(code.replace("__GUIDE_ASSET_PATH__", rel, 1), encoding="utf-8")
    print("guide: staged %d bytes" % dest.stat().st_size)


# The Enoch companion is staged the same way, under its own random path.
ENOCH_DEFAULT = "/workspace/thebook-stream/products/guide-private/enoch-companion.pdf"


def stage_enoch(site):
    import secrets
    pdf = Path(os.environ.get("ENOCH_PDF") or ENOCH_DEFAULT)
    worker = site / "_worker.js"
    if not pdf.is_file():
        print("enoch: no PDF at %s; the Enoch download will answer guide_not_configured" % pdf,
              file=sys.stderr)
        return
    rel = "/g/%s/%s" % (secrets.token_hex(16), "The-Book-of-Enoch-Study-and-Timeline-Companion.pdf")
    dest = site / rel.lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdf, dest)
    code = worker.read_text(encoding="utf-8")
    if "__ENOCH_ASSET_PATH__" not in code:
        raise SystemExit("enoch: the worker has no __ENOCH_ASSET_PATH__ placeholder")
    worker.write_text(code.replace("__ENOCH_ASSET_PATH__", rel, 1), encoding="utf-8")
    print("enoch: staged %d bytes" % dest.stat().st_size)

# The Where Do the Dead Go? packet is staged the same way, under its own random path.
DEAD_DEFAULT = "/workspace/thebook-stream/products/guide-private/where-do-the-dead-go.pdf"


def stage_dead(site):
    import secrets
    pdf = Path(os.environ.get("DEAD_PDF") or DEAD_DEFAULT)
    worker = site / "_worker.js"
    if not pdf.is_file():
        print("dead: no PDF at %s; the Where Do the Dead Go? download will answer guide_not_configured" % pdf,
              file=sys.stderr)
        return
    rel = "/g/%s/%s" % (secrets.token_hex(16), "Where-Do-the-Dead-Go-Chronological-Study-Packet.pdf")
    dest = site / rel.lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdf, dest)
    code = worker.read_text(encoding="utf-8")
    if "__DEAD_ASSET_PATH__" not in code:
        raise SystemExit("dead: the worker has no __DEAD_ASSET_PATH__ placeholder")
    worker.write_text(code.replace("__DEAD_ASSET_PATH__", rel, 1), encoding="utf-8")
    print("dead: staged %d bytes" % dest.stat().st_size)

# The They Hated the Worship For Pastors packet is staged the same way, under its own random path.
WORSHIP_DEFAULT = "/workspace/thebook-stream/products/guide-private/they-hated-the-worship.pdf"


def stage_worship(site):
    import secrets
    pdf = Path(os.environ.get("WORSHIP_PDF") or WORSHIP_DEFAULT)
    worker = site / "_worker.js"
    if not pdf.is_file():
        print("worship: no PDF at %s; the They Hated the Worship download will answer guide_not_configured" % pdf,
              file=sys.stderr)
        return
    rel = "/g/%s/%s" % (secrets.token_hex(16), "They-Hated-the-Worship-For-Pastors-Sermon-Packet.pdf")
    dest = site / rel.lstrip("/")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pdf, dest)
    code = worker.read_text(encoding="utf-8")
    if "__WORSHIP_ASSET_PATH__" not in code:
        raise SystemExit("worship: the worker has no __WORSHIP_ASSET_PATH__ placeholder")
    worker.write_text(code.replace("__WORSHIP_ASSET_PATH__", rel, 1), encoding="utf-8")
    print("worship: staged %d bytes" % dest.stat().st_size)

def manifest(site):
    from blake3 import blake3
    files = {}
    for p in sorted(site.rglob("*")):
        if p.is_file() and p.name not in SKIP:
            rel = "/" + p.relative_to(site).as_posix()
            b64 = base64.b64encode(p.read_bytes()).decode()
            ext = p.suffix.lstrip(".")
            h = blake3((b64 + ext).encode()).hexdigest()[:32]
            files[rel] = (h, p, b64, mimetypes.guess_type(p.name)[0] or "application/octet-stream")
    return files

def upload(files, jwt):
    hashes = sorted({v[0] for v in files.values()})
    missing = set(call("POST", API + "/pages/assets/check-missing", jwt, {"hashes": hashes})["result"])
    todo = {}
    for h, p, b64, ct in files.values():
        if h in missing:
            todo[h] = {"key": h, "value": b64, "metadata": {"contentType": ct}, "base64": True}
    batch, size = [], 0
    def flush():
        nonlocal batch, size
        if batch:
            call("POST", API + "/pages/assets/upload", jwt, batch)
            batch, size = [], 0
    for item in todo.values():
        if batch and (size + len(item["value"]) > 30_000_000 or len(batch) >= 1000):
            flush()
        batch.append(item); size += len(item["value"])
    flush()
    call("POST", API + "/pages/assets/upsert-hashes", jwt, {"hashes": hashes})
    return len(todo), len(hashes)

def deploy(site, project, token, account, branch="main"):
    files = manifest(site)
    jwt = call("GET", f"{API}/accounts/{account}/pages/projects/{project}/upload-token", token)["result"]["jwt"]
    n_up, n_all = upload(files, jwt)
    man = {k: v[0] for k, v in files.items()}
    b = uuid.uuid4().hex
    parts = [("manifest", json.dumps(man)), ("branch", branch)]
    body = b"".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'.encode() for n, v in parts)
    # _headers and _routes.json must be sent as FILE parts (with a filename), the way wrangler
    # does. As plain form fields the API accepts them and silently ignores them, which is how
    # the header rules went unapplied until now (sw.js was not no-cache, no HSTS).
    for name, ctype in (("_headers", "text/plain"), ("_routes.json", "application/json")):
        if (site / name).exists():
            body += (f'--{b}\r\nContent-Disposition: form-data; name="{name}"; filename="{name}"\r\n'
                     f'Content-Type: {ctype}\r\n\r\n').encode() + (site / name).read_bytes() + b"\r\n"
    if (site / "_worker.js").exists():
        body += (f'--{b}\r\nContent-Disposition: form-data; name="_worker.js"; filename="_worker.js"\r\n'
                 f'Content-Type: application/javascript+module\r\n\r\n').encode() + (site / "_worker.js").read_bytes() + b"\r\n"
    body += f"--{b}--\r\n".encode()
    r = call("POST", f"{API}/accounts/{account}/pages/projects/{project}/deployments", token, body, f"multipart/form-data; boundary={b}")
    return n_up, n_all, r["result"]["url"], r["result"].get("environment")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="build in a scratch copy first (default)")
    ap.add_argument("--dir", help="deploy an already-built dir instead of building")
    ap.add_argument("--project", default="thebookandme")
    ap.add_argument("--stage-only", action="store_true")
    ap.add_argument("--branch", default="main",
                    help="'main' is PRODUCTION. Any other branch name makes a preview deployment "
                         "at <branch>.<project>.pages.dev that does not touch production.")
    ap.add_argument("--scratch", default="/tmp/thebook-site-build")
    ap.add_argument("--no-indexnow", action="store_true",
                    help="skip telling IndexNow (Bing, Yandex, Seznam, Naver) about changed pages")
    a = ap.parse_args()
    repo = Path(__file__).resolve().parent.parent
    site = Path(a.dir) if a.dir else stage(repo, Path(a.scratch))
    if a.stage_only:
        print(site); sys.exit(0)
    token, account = os.environ["CLOUDFLARE_API_TOKEN"], os.environ["CLOUDFLARE_ACCOUNT_ID"]
    up, total, url, env = deploy(site, a.project, token, account, a.branch)
    print(f"uploaded {up} new of {total} unique files -> {url} ({env or 'unknown'} environment, branch {a.branch})")
    # Production only, and never fatal: the deploy has already succeeded. Pages whose sitemap
    # lastmod is within the last two days, so a normal deploy sends a handful of URLs, not 2,850.
    if a.branch == "main" and not a.no_indexnow:
        import datetime
        since = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        r = subprocess.run([sys.executable, str(repo / "tools" / "indexnow_ping.py"),
                            "--sitemap", str(site / "sitemap.xml"), "--docs", str(site),
                            "--since", since], capture_output=True, text=True)
        print("indexnow:", (r.stdout.strip().splitlines() or ["no output"])[-1],
              "" if r.returncode == 0 else "(failed, deploy unaffected)")
