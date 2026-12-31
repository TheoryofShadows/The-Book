import datetime
import importlib.util
import json
import os
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_daily_verse", ROOT / "tools" / "build_daily_verse.py")
daily = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daily)


class HomeParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_main = False
        self.first = None
        self.banner = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "main" and a.get("id") == "main":
            self.in_main = True
            return
        if self.in_main and self.first is None:
            self.first = (tag, a)
        if a.get("id") == "daily-verse":
            self.depth = 1
            self.banner.append((tag, a))
        elif self.depth:
            self.banner.append((tag, a))
            if tag == "div":
                self.depth += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        if self.depth and tag == "div":
            self.depth -= 1
        if tag == "main":
            self.in_main = False


class DailyVerse(unittest.TestCase):
    def test_generated_output_is_current(self):
        result = subprocess.run(
            ["python3", str(ROOT / "tools" / "build_daily_verse.py"), "--check"],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_a_year_of_verses_comes_from_site_data(self):
        verses = daily.collect()
        refs = json.loads((ROOT / "source" / "daily-verses.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(verses), 365)
        self.assertEqual(len({v["text"] for v in verses}), len(verses))
        manifest = json.loads((ROOT / "docs/data/manifest.json").read_text(encoding="utf-8"))
        works = {w["id"]: w for s in manifest["sections"] for w in s["works"]}
        cache = {}
        for verse, ref in zip(verses, refs):
            _, _, wid, slug, _ = verse["url"].split("/")
            self.assertTrue(verse["url"].startswith("/read/"))
            work = works[wid]
            self.assertIn(slug, work["slugs"])
            self.assertEqual(work["source"], "web")
            if wid not in cache:
                cache[wid] = json.loads((ROOT / "docs/data/works" / (wid + ".json")).read_text(encoding="utf-8"))
            chapter = cache[wid]["chapters"][work["slugs"].index(slug)]
            self.assertEqual(chapter["n"], ref[1])
            a, _, b = ref[2].partition("-")
            expected = " ".join(v["t"] for v in chapter["verses"] if int(a) <= v["v"] <= int(b or a))
            self.assertEqual(verse["text"], expected)

    def test_static_banner_is_first_in_homepage_main(self):
        page = (ROOT / "docs/index.html").read_text(encoding="utf-8")
        parser = HomeParser()
        parser.feed(page)
        self.assertEqual(parser.first[1].get("id"), "daily-verse")
        self.assertEqual(page.count('id="daily-verse"'), 1)
        block = page.split(daily.START, 1)[1].split(daily.END, 1)[0]
        self.assertIn(daily.banner_html(daily.collect()[0]).split(daily.START, 1)[1].split(daily.END, 1)[0], block)
        self.assertIn("<section", block)
        sections = [a for t, a in parser.banner if t == "section"]
        self.assertEqual(sections[0]["aria-labelledby"], "daily-verse-title")
        links = [a["href"] for t, a in parser.banner if t == "a"]
        self.assertEqual(links, [daily.collect()[0]["url"]])
        self.assertNotRegex(block.lower(), r"amazon\.|donate|/tip|adsbygoogle")

    @unittest.skipUnless(shutil.which("node"), "Node is needed to run the browser script")
    def test_selection_uses_local_day_and_survives_rerendering(self):
        code = r"""
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const app=fs.readFileSync(process.argv[1],'utf8');
const source=app.split('/* daily-verse-script:start */')[1].split('/* daily-verse-script:end */')[0];
const RealDate=Date;
let clock=[2027,0,1,0,5];
class FakeDate extends RealDate {
 constructor(...args){ if(args.length) super(...args); else super(...clock); }
}
function run(zone){ throw new Error(); }
const nodes={};
for(const k of ['[data-daily-text]','[data-daily-ref]','[data-daily-link]'])
 nodes[k]={textContent:'',attrs:{},setAttribute(k,v){this.attrs[k]=v;}};
const banner={hidden:false,querySelector(k){return nodes[k];}};
const listeners={};
const ctx={Date:FakeDate,Math,console,window:{},location:{hash:''},
 document:{getElementById(){return banner;},addEventListener(k,f){listeners[k]=f;}},
 setTimeout(){return 1;},clearTimeout(){}};
ctx.window.addEventListener=(k,f)=>listeners[k]=f;
vm.createContext(ctx);vm.runInContext(source,ctx);
function show(){
 const parent={insertBefore(el){assert.strictEqual(el,banner);}};
 ctx.window.BookDailyVerse.attach(parent);
 return [nodes['[data-daily-text]'].textContent,nodes['[data-daily-ref]'].textContent,nodes['[data-daily-link]'].attrs.href];
}
const seen=new Set();
for(let day=1;day<=365;day++){
 clock=[2027,0,day,0,5];seen.add(show()[0]);
 clock=[2027,0,day,23,55];
 assert.strictEqual(show()[0],show()[0]);
}
assert.strictEqual(seen.size,365);
clock=[2028,11,31,12,0];show();
const leap=show();
clock=[2027,11,31,12,0];assert.notDeepStrictEqual(show(),leap);
clock=[2027,0,1,0,5];
const first=show();
console.log(JSON.stringify({first,leap}));
"""
        output = None
        for tz in ("America/New_York", "Pacific/Kiritimati", "America/Los_Angeles", "Asia/Tokyo"):
            result = subprocess.run(
                ["node", "-e", code, str(ROOT / "docs/assets/app.js")],
                capture_output=True, text=True, env=dict(os.environ, TZ=tz))
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(result.stdout)
            if output is not None:
                self.assertEqual(data, output)
            output = data
        verses = daily.collect()
        self.assertEqual(output["first"], [verses[0]["text"], verses[0]["ref"], verses[0]["url"]])
        if len(verses) == 366:
            self.assertEqual(output["leap"], [verses[-1]["text"], verses[-1]["ref"], verses[-1]["url"]])


if __name__ == "__main__":
    unittest.main()
