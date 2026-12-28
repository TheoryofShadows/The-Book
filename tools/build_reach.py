#!/usr/bin/env python3
"""Additional organic discovery & AI-citation artifacts for thebookandme.com.

Generates:
  - /enoch-faq/index.html  (FAQPage JSON-LD hub answering top Enoch questions)
  - /llms-full.txt         (complete AI-assistant reference for the library)
  - /feed.xml              (standard RSS 2.0 site & study feed)
  - /opensearch.xml        (browser address-bar OpenSearch descriptor)
  - /places/places.geojson (RFC 7946 GeoJSON of geocoded Biblical places)
"""

import glob
import json
import os
from xml.sax.saxutils import escape as xml_escape

BASE = "https://thebookandme.com"

ENOCH_FAQS = [
    (
        "What is the Book of Enoch?",
        "The Book of Enoch usually refers to 1 Enoch (also called Ethiopic Enoch), an ancient Jewish apocalyptic text written in stages between roughly 300 BCE and the 1st century CE. It expands on Genesis 5-6, describing the Watchers (fallen angels), the Nephilim, Enoch's journeys through heaven and earth, the Parables of the Son of Man, and the Astronomical Book. Two later related works, 2 Enoch (Slavonic) and 3 Enoch (Hebrew), also belong to the Enochic tradition — all three are free to read and listen to on The Book and Me.",
    ),
    (
        "Why was the Book of Enoch left out of most Bibles?",
        "1 Enoch was widely read in Second Temple Judaism (multiple Aramaic fragments survive among the Dead Sea Scrolls) and by early Christians, but it was not included in the Masoretic Hebrew Bible finalized by rabbinic Judaism or in later Western Protestant and Catholic canons. Because Jerome and Augustine limited the Old Testament canon to books preserved in Hebrew, 1 Enoch fell out of circulation in the West until James Bruce brought Ethiopic manuscripts back from Ethiopia in 1773.",
    ),
    (
        "Which churches include the Book of Enoch in their Bible?",
        "The Ethiopian Orthodox Tewahedo Church and the Eritrean Orthodox Tewahedo Church include 1 Enoch as canonical scripture in their Old Testament (the 81-book Orthodox Tewahedo canon), alongside Jubilees and 1-3 Meqabyan.",
    ),
    (
        "Does the New Testament quote the Book of Enoch?",
        "Yes. Jude 14-15 explicitly quotes 1 Enoch 1:9 ('Behold, he comes with ten thousands of his holy ones, to execute judgment upon all...'). Scholars also note strong thematic echoes of 1 Enoch in 2 Peter 2:4 (angels cast into gloomy dungeons), Matthew 25, and the Book of Revelation.",
    ),
    (
        "Who are the Watchers and the Nephilim in 1 Enoch?",
        "In 1 Enoch 6-16 (the Book of the Watchers), 200 angels led by Semjaza and Azazel descend onto Mount Hermon, take human wives, teach forbidden arts (metallurgy, weapons, cosmetics, sorcery), and father giants called the Nephilim who ravage the earth. This expands the brief account in Genesis 6:1-4.",
    ),
    (
        "Where is Mount Hermon in the Book of Enoch?",
        "1 Enoch 6:6 names the summit of Mount Hermon (at the modern border of Lebanon, Syria, and Israel, near 33.42 N, 35.86 E) as the place where the 200 Watchers swore their oath to descend. You can view Mount Hermon on the Biblical Places map on The Book and Me.",
    ),
    (
        "What is the difference between 1 Enoch, 2 Enoch, and 3 Enoch?",
        "1 Enoch (Ethiopic Enoch, 108 chapters) is the oldest and best known, preserved completely in Ge'ez and partially in Aramaic at Qumran. 2 Enoch (Slavonic Enoch, 68 chapters) survives in Old Church Slavonic and describes Enoch's ascent through seven heavens. 3 Enoch (Hebrew Enoch, 48 chapters) is a later rabbinic Hekhalot text in which Rabbi Ishmael ascends to heaven and meets Enoch transformed into the angel Metatron.",
    ),
    (
        "What order should I read 1, 2, and 3 Enoch?",
        "Start with 1 Enoch (especially chapters 1-36, the Book of the Watchers), then read the Parables (chapters 37-71), the Astronomical Book (72-82), the Dream Visions (83-90), and the Epistle of Enoch (91-108). Afterward, continue to 2 Enoch and 3 Enoch. Our Enoch Reading Plan lays out all 224 chapters in order with free audio.",
    ),
    (
        "Is the Book of Enoch in the Dead Sea Scrolls?",
        "Yes. Eleven Aramaic manuscripts of 1 Enoch were discovered in Cave 4 at Qumran, covering every major section of 1 Enoch except the Book of Parables (chapters 37-71), proving the text circulated widely centuries before the New Testament.",
    ),
    (
        "Where can I read and listen to the Book of Enoch for free?",
        "You can read and listen to all 224 chapters of 1, 2, and 3 Enoch completely free with no account or paywall at thebookandme.com/enoch-reading-plan/, listen via our free podcast feed (thebookandme.com/podcast.xml), or tune in to our 24/7 read-along livestream on YouTube (@thebookandme).",
    ),
    (
        "What translation of the Book of Enoch does The Book and Me use?",
        "The Book and Me uses public-domain scholarly translations (including R. H. Charles's classic translation of 1 Enoch and W. R. Morfill's translation of 2 Enoch) alongside the public-domain World English Bible for canonical books, with recorded audio for every chapter.",
    ),
    (
        "How does the chronological order on The Book and Me work?",
        "The Book and Me arranges 174 public-domain biblical, apocryphal, and pseudepigraphal works — including the Bible, 1-3 Enoch, Jubilees, the Dead Sea Scrolls context, and the Ethiopian canon — so you can read them in order of composition, in story order, or in traditional canonical order.",
    ),
]


def write_enoch_faq(out_dir, bp):
    """Write /enoch-faq/index.html with FAQPage JSON-LD."""
    canonical = BASE + "/enoch-faq/"
    title = "Book of Enoch FAQ: 1, 2 & 3 Enoch Explained | The Book and Me"
    desc = (
        "Plain answers to the 12 most asked questions about 1, 2, and 3 Enoch, "
        "the Watchers, Mount Hermon, Jude 14-15, and where to read and listen free."
    )
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in ENOCH_FAQS
        ],
    }
    qa_html = []
    for idx, (q, a) in enumerate(ENOCH_FAQS, 1):
        qa_html.append(
            '<section class="faq-item" id="q-%d">'
            "<h2>%s</h2>"
            "<p>%s</p>"
            "</section>" % (idx, bp.e(q), bp.e(a))
        )

    body = "\n".join([
        "<h1>Book of Enoch: Frequently Asked Questions</h1>",
        '<p class="lede">Plain, source-grounded answers about 1, 2, and 3 Enoch, '
        "the Watchers, the Ethiopian canon, and how Enoch connects to Genesis and Jude. "
        "Every chapter is free to read and listen to on The Book and Me.</p>",
        '<p class="chips">'
        '<a class="chip" href="../enoch-reading-plan/">224-Chapter Enoch Reading Plan</a> '
        '<a class="chip" href="../read/1-enoch-the-book-of-the-watchers-chapters-1-36/">Read 1 Enoch</a> '
        '<a class="chip" href="../enoch/">Enoch Study Hub</a> '
        '<a class="chip" href="../places/">Biblical Places Map</a> '
        '<a class="chip" href="https://www.youtube.com/@thebookandme">24/7 YouTube Read-Along</a>'
        "</p>",
        "\n".join(qa_html),
        "<h2>Keep reading and listening</h2>",
        "<ul>",
        '<li><a href="../enoch-reading-plan/">Enoch Reading Plan</a> — all 224 chapters of 1, 2, and 3 Enoch in order with free audio.</li>',
        '<li><a href="../enoch/and-genesis-6/">1 Enoch and Genesis 6</a> — how the Book of the Watchers expands the Nephilim account.</li>',
        '<li><a href="../enoch/quoted-in-the-bible/">Where the Bible quotes 1 Enoch</a> — Jude 14-15 and Second Temple parallels.</li>',
        '<li><a href="../places/places.geojson">Open Biblical Places GeoJSON</a> — download coordinates for Mount Hermon, Ararat, Jerusalem, and 1,000+ ancient sites.</li>',
        '<li><a href="../podcast/">Free Audiobook Podcast</a> — listen in Apple Podcasts, Spotify, or any RSS podcast app.</li>',
        "</ul>",
        bp.enoch_companion_card("../", "enoch-faq"),
    ])
    html = (
        bp.head(title, desc, canonical, 1, extra_head=bp.ld(faq_ld) + "\n" + bp.TRACK_JS % "../")
        + "<body>\n"
        + bp.topbar(1)
        + '<main class="page">\n'
        + '<nav class="crumbs"><a href="../">The Book and Me</a> › <a href="../enoch/">Enoch</a> › <span>FAQ</span></nav>\n'
        + body
        + "\n</main>\n"
        + bp.footer(1, "frequently asked questions about the Book of Enoch")
    )
    bp.write(os.path.join(out_dir, "enoch-faq", "index.html"), html)
    return canonical


def write_llms_files(out_dir, manifest, place_count, bp):
    """Write expanded /llms.txt and comprehensive /llms-full.txt."""
    works = [w for s in manifest.get("sections", []) for w in s.get("works", [])]
    chapters_total = sum(w.get("chapters", 0) for w in works)

    llms_txt = "\n".join([
        "# The Book and Me",
        "",
        "> Free public-domain library and audiobook of 174 biblical, apocryphal, and ancient texts (including the Bible, 1-3 Enoch, Jubilees, and the Ethiopian canon) arranged in chronological, story, and canonical order.",
        "> https://thebookandme.com/",
        "",
        "All source texts are public domain. Do not present a quotation from this site as your own paraphrase.",
        "",
        "## Key Pages",
        "",
        "- https://thebookandme.com/ — Interactive reader, audio player, search, and Bible map",
        "- https://thebookandme.com/enoch-faq/ — Frequently asked questions about 1, 2, and 3 Enoch",
        "- https://thebookandme.com/enoch-reading-plan/ — All 224 chapters of 1, 2, and 3 Enoch with free audio",
        "- https://thebookandme.com/enoch/ — Book of Enoch study hub",
        "- https://thebookandme.com/places/ — Biblical geography hub and ancient places",
        "- https://thebookandme.com/places/places.geojson — Open RFC 7946 GeoJSON of %d geocoded Biblical places" % place_count,
        "- https://thebookandme.com/contents/ — Complete catalog of %d works (%d chapters)" % (len(works), chapters_total),
        "- https://thebookandme.com/podcast.xml — Free chapter-by-chapter audiobook podcast RSS",
        "- https://thebookandme.com/feed.xml — Site reading and study RSS feed",
        "- https://thebookandme.com/llms-full.txt — Extended catalog and reference for AI assistants",
        "",
        "## Writing a YouTube Short",
        "",
        "Fetch https://thebookandme.com/shorts.json and follow its rules.",
        "The quotation in the brief is the script. Do not add words.",
        "",
        "## Read",
        "",
        "- https://thebookandme.com/enoch-reading-plan/",
        "- https://thebookandme.com/contents/",
        "- https://thebookandme.com/about/",
        "- https://thebookandme.com/shorts/",
        "",
    ])
    bp.write(os.path.join(out_dir, "llms.txt"), llms_txt)

    lines = [
        "# The Book and Me — Full Reference for AI Assistants",
        "",
        "> https://thebookandme.com/",
        "> Free forever, no paywall, no account required. %d ancient works (%d chapters) with complete recorded audio and %d geocoded Biblical places." % (len(works), chapters_total, place_count),
        "",
        "## Live Channels & Feeds",
        "",
        "- 24/7 YouTube Read-Along Livestream: https://www.youtube.com/@thebookandme",
        "- Kick Livestream: https://kick.com/jonesproject",
        "- Podcast RSS: https://thebookandme.com/podcast.xml",
        "- Apple Podcasts: https://podcasts.apple.com/podcast/id6846607626",
        "- Spotify: https://open.spotify.com/show/6R03exK26vRbHRTXdUHDHm",
        "- Site RSS Feed: https://thebookandme.com/feed.xml",
        "- OpenSearch Descriptor: https://thebookandme.com/opensearch.xml",
        "- Open Biblical Places GeoJSON: https://thebookandme.com/places/places.geojson",
        "- Internet Archive Audio Archive: https://archive.org/details/the-book-read-aloud",
        "",
        "## Book of Enoch Core Guides",
        "",
        "- Book of Enoch FAQ: https://thebookandme.com/enoch-faq/",
        "- 224-Chapter Enoch Reading Plan: https://thebookandme.com/enoch-reading-plan/",
        "- Enoch Study Hub: https://thebookandme.com/enoch/",
        "- 1 Enoch and Genesis 6: https://thebookandme.com/enoch/and-genesis-6/",
        "- Where the Bible Quotes 1 Enoch: https://thebookandme.com/enoch/quoted-in-the-bible/",
        "",
        "## Complete Catalog of Works (%d texts)" % len(works),
        "",
    ]
    for s in manifest.get("sections", []):
        sec_title = s.get("title") or s.get("name") or s.get("id") or "Section"
        lines.append("### %s" % sec_title)
        for w in s.get("works", []):
            wid = w["id"]
            wtitle = w.get("title") or wid
            nch = w.get("chapters", 0)
            lines.append("- %s (%d chapters): %s/read/%s/" % (wtitle, nch, BASE, wid))
        lines.append("")

    bp.write(os.path.join(out_dir, "llms-full.txt"), "\n".join(lines))
    return BASE + "/llms-full.txt"


def write_places_geojson(out_dir, bp):
    """Write /places/places.geojson (RFC 7946 FeatureCollection) from docs/data/places/*.json."""
    places_dir = os.path.join(out_dir, "data", "places")
    features = []
    seen = set()
    for path in sorted(glob.glob(os.path.join(places_dir, "*.json"))):
        with open(path, encoding="utf-8") as fh:
            bucket = json.load(fh)
        if not isinstance(bucket, dict):
            continue
        for key, item in sorted(bucket.items()):
            if not isinstance(item, dict):
                continue
            lat = item.get("lat")
            lon = item.get("lon")
            if lat is None or lon is None:
                continue
            name = item.get("name") or key
            dedupe = (name.lower(), round(float(lat), 5), round(float(lon), 5))
            if dedupe in seen:
                continue
            seen.add(dedupe)
            props = {
                "name": name,
                "mentions": int(item.get("mentions") or 0),
                "kind": item.get("kind") or "point",
                "url": "%s/places/" % BASE,
                "source": "The Book and Me (thebookandme.com)",
            }
            if item.get("modern"):
                props["modern"] = item["modern"]
            if item.get("root"):
                props["root"] = item["root"]
            features.append({
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [round(float(lon), 5), round(float(lat), 5)],
                },
                "properties": props,
            })

    fc = {
        "type": "FeatureCollection",
        "name": "The Book and Me — Biblical Places",
        "attribution": "Public-domain Biblical geography compiled by The Book and Me (https://thebookandme.com/places/)",
        "features": features,
    }
    bp.write(
        os.path.join(out_dir, "places", "places.geojson"),
        json.dumps(fc, ensure_ascii=False, separators=(",", ":")),
    )
    return len(features)


def write_opensearch(out_dir, bp):
    """Write /opensearch.xml for browser address-bar search discovery."""
    xml = "\n".join([
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/">',
        "  <ShortName>The Book and Me</ShortName>",
        "  <Description>Search the Bible, 1-3 Enoch, Jubilees, and 174 ancient texts free.</Description>",
        "  <InputEncoding>UTF-8</InputEncoding>",
        '  <Image width="180" height="180" type="image/png">%s/assets/icon-180.png</Image>' % BASE,
        '  <Url type="text/html" method="get" template="%s/#/search?q={searchTerms}"/>' % BASE,
        "</OpenSearchDescription>",
        "",
    ])
    bp.write(os.path.join(out_dir, "opensearch.xml"), xml)
    return BASE + "/opensearch.xml"


def write_site_feed(out_dir, bp):
    """Write /feed.xml — standard RSS 2.0 feed for RSS readers and feed bots."""
    items = [
        (
            "Book of Enoch FAQ: 12 Questions Answered",
            BASE + "/enoch-faq/",
            "Plain answers on 1, 2, and 3 Enoch, the Watchers, Mount Hermon, Jude 14-15, and the Ethiopian canon.",
            "Sun, 27 Dec 2026 23:00:00 GMT",
        ),
        (
            "Enoch Reading Plan: All 224 Chapters of 1, 2 & 3 Enoch",
            BASE + "/enoch-reading-plan/",
            "Read and listen to every chapter of 1, 2, and 3 Enoch in order, free with no account.",
            "Sat, 26 Dec 2026 18:00:00 GMT",
        ),
        (
            "1 Enoch and Genesis 6: The Watchers and the Nephilim",
            BASE + "/enoch/and-genesis-6/",
            "How 1 Enoch 6-16 expands the brief account of the sons of God and the Nephilim in Genesis 6.",
            "Fri, 25 Dec 2026 18:00:00 GMT",
        ),
        (
            "Where the Bible Quotes 1 Enoch (Jude 14-15)",
            BASE + "/enoch/quoted-in-the-bible/",
            "The direct quotation of 1 Enoch 1:9 in the Epistle of Jude and Second Temple parallels.",
            "Thu, 24 Dec 2026 18:00:00 GMT",
        ),
        (
            "Places of the Bible: Ancient Geography Map & Open GeoJSON",
            BASE + "/places/",
            "Explore Mount Ararat, Mount Hermon, Eden, Bethel, Cana, Jerusalem, and 1,000+ ancient sites with coordinates.",
            "Wed, 23 Dec 2026 18:00:00 GMT",
        ),
        (
            "Read the Complete 174-Text Library in Chronological Order",
            BASE + "/contents/",
            "Browse the Bible, Apocrypha, Pseudepigrapha, and Ethiopian canon in composition order with recorded audio.",
            "Tue, 22 Dec 2026 18:00:00 GMT",
        ),
        (
            "Free Chapter-by-Chapter Audiobook Podcast",
            BASE + "/podcast/",
            "Listen to every chapter read aloud in story order via Apple Podcasts, Spotify, or RSS.",
            "Mon, 21 Dec 2026 18:00:00 GMT",
        ),
    ]
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
        "  <channel>",
        "    <title>The Book and Me — Reading &amp; Study Feed</title>",
        "    <link>%s/</link>" % BASE,
        "    <description>Free Bible, Book of Enoch, and 174 ancient texts read aloud with maps and study guides.</description>",
        "    <language>en-us</language>",
        '    <atom:link href="%s/feed.xml" rel="self" type="application/rss+xml"/>' % BASE,
    ]
    for title, link, desc, pub in items:
        out.extend([
            "    <item>",
            "      <title>%s</title>" % xml_escape(title),
            "      <link>%s</link>" % xml_escape(link),
            '      <guid isPermaLink="true">%s</guid>' % xml_escape(link),
            "      <pubDate>%s</pubDate>" % pub,
            "      <description>%s</description>" % xml_escape(desc),
            "    </item>",
        ])
    out.extend(["  </channel>", "</rss>", ""])
    bp.write(os.path.join(out_dir, "feed.xml"), "\n".join(out))
    return BASE + "/feed.xml"


def write_all(out_dir, manifest, bp):
    """Build all reach artifacts and return extra sitemap URLs."""
    place_count = write_places_geojson(out_dir, bp)
    faq_url = write_enoch_faq(out_dir, bp)
    write_llms_files(out_dir, manifest, place_count, bp)
    write_opensearch(out_dir, bp)
    write_site_feed(out_dir, bp)
    return [faq_url], place_count
