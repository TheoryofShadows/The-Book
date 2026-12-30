'use strict';

/* The half of the site a crawler can actually ask for.

   The reader is one page behind hash routes, and a fragment is never sent to
   a server: every work and every chapter lives at an address no crawler can
   request and no crawler can index. tools/build_pages.py writes the other
   half -- a plain page per chapter with the text really in the HTML -- and
   what is checked here is the two things that make those pages worth having.

   That the text is in the source, checked with every script aborted, because
   a crawler runs nothing and a page whose scripture arrives by JavaScript is
   a page with no scripture on it. And that the addresses are right: the
   printed chapter number rather than the reader's zero-based index, one
   address per chapter with none of them overwritten, and a chain of real
   anchors from the contents page to all 2,537 of them. */

const { runPython } = require('./harness');
const fs = require('fs');
const path = require('path');

/* Every index.html under docs/read, which is one per work plus one per
   chapter. Counting the files rather than trusting what the build printed:
   a slug rule that collides writes one file where two chapters were, and
   says nothing. */
function countPages(dir) {
  let n = 0;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) n += countPages(path.join(dir, entry.name));
    else if (entry.name === 'index.html') n++;
  }
  return n;
}

module.exports = async function crawlable(t, ctx) {
  const docs = path.join(ctx.root, 'docs');

  try {
    runPython([path.join(ctx.root, 'tools', 'build_pages.py'), docs],
                 { stdio: 'pipe' });
  } catch (e) {
    t.check('the page build runs', false, String(e.message).split('\n')[0]);
    return;
  }
  t.check('the page build runs', true);

  const manifest = JSON.parse(
    fs.readFileSync(path.join(docs, 'data', 'manifest.json'), 'utf8'));
  const expected = manifest.totals.works + manifest.totals.chapters;
  const written = countPages(path.join(docs, 'read'));
  t.check('one page per work and one per chapter, none of them lost',
          written === expected, written + ' of ' + expected);

  /* Jubilees opens with a prologue printed as chapter 0. The obvious slug
     rule -- the number, or the position when there is no number -- files it
     at chapter 1's address, where chapter 1 then lands on top of it: a
     chapter gone, and every count still plausible. */
  t.check('the Jubilees prologue has an address of its own',
          fs.existsSync(path.join(docs, 'read', 'jubilees', 'jubilees-prologue',
                                  'index.html')));

  /* Four shapes of chapter label, which need four different answers from
     chapter_heading(). Checked as built titles rather than by calling the
     function, because the title is the thing that gets indexed.

       prefix      the label opens with the work's name  (Jubilees)
       word run    the label repeats the title's first words, but is not a
                   prefix of the whole title  (the Enoch volumes, whose
                   page titles now say "1 Enoch Chapter 1" instead)
       borrowed    the label names the work without matching its opening
                   (the Testaments: "Judah 1" under "The Testament of Judah")
       degenerate  the label is the title and nothing else (Hermas's
                   "Similitude 1"), so dropping the repeat leaves nothing and
                   the title alone has to be the answer -- not a bare dash,
                   and not the number said twice.

     The last is the one with no margin: it is a single-chapter work, so
     there is no sibling page to notice a wrong answer by. */
  const SHAPES = [
    ['similitude-1/1', 'Similitude 1 – Read Along | The Book and Me'],
    ['jubilees/jubilees-prologue', 'Jubilees Prologue – Read Along | The Book and Me'],
    ['jubilees/1', 'Jubilees 1 – Read Along | The Book and Me'],
    ['the-testament-of-judah/1', 'The Testament of Judah 1 – Read Along | The Book and Me'],
    ['1-enoch-the-book-of-the-watchers-chapters-1-36/1',
     '1 Enoch Chapter 1 – Read Along | The Book and Me'],
    ['genesis/1', 'Genesis 1 – Read Along | The Book and Me']
  ];
  const wrongly = SHAPES.filter(([where, want]) => {
    const html = fs.readFileSync(
      path.join(docs, 'read', where, 'index.html'), 'utf8');
    const got = (/<title>([^<]*)<\/title>/.exec(html) || [])[1];
    return got !== want;
  });
  t.check('a repeated work name is dropped without eating the chapter',
          wrongly.length === 0,
          wrongly.map(w => w[0]).join(', ') || SHAPES.length + ' shapes');

  const page = ctx.tally.watch(await ctx.browser.newPage(), 'crawlable');
  /* assets/analytics.js is let through: it writes nothing to the page, and on
     the test host it loads neither Google Analytics nor Clarity. Aborting it
     only logged "Failed to load resource" on every page checked here.
     assets/track.js is also let through: it only adds a click listener and
     writes nothing to the page. */
  /* A crawler runs nothing. Anything that only appears once a script has run
     is, to the thing being served here, not on the page at all. */
  await page.route(u => /\.js$/.test(u.pathname) && u.hostname !== 'static.cloudflareinsights.com' && !u.pathname.endsWith('/assets/analytics.js') && !u.pathname.endsWith('/assets/track.js'),
                   r => r.abort());

  await page.goto(ctx.base + 'read/genesis/1/');
  const body = await page.locator('body').innerText();
  t.check('the scripture is in the HTML with every script blocked',
          body.indexOf('In the beginning, God created') !== -1,
          body.slice(0, 40).replace(/\s+/g, ' '));

  t.check('the chapter has a title of its own',
          (await page.title()) === 'Genesis 1 – Read Along | The Book and Me', await page.title());

  const canonical = await page.getAttribute('link[rel=canonical]', 'href');
  t.check('and a canonical pointing at its own absolute address',
          canonical === 'https://thebookandme.com/read/genesis/1/',
          canonical);

  const lds = page.locator('script[type="application/ld+json"]');
  const ld = await lds.first().textContent();
  /* The second block is the breadcrumb trail Google shows in place of the
     bare address: The Book > Contents > Genesis > Genesis 1. */
  let crumb = null;
  try { crumb = JSON.parse(await lds.nth(1).textContent()); } catch (e) { /* reported below */ }
  t.check('and a breadcrumb trail ending at this chapter',
          !!crumb && crumb['@type'] === 'BreadcrumbList'
            && crumb.itemListElement.slice(-1)[0].item === 'https://thebookandme.com/read/genesis/1/',
          crumb ? crumb['@type'] : 'missing');
  let parsed = null;
  try { parsed = JSON.parse(ld); } catch (e) { /* reported by the check */ }
  t.check('the structured data parses and says what the page is',
          !!parsed && parsed['@type'] === 'Chapter' && parsed.name === 'Genesis 1',
          parsed ? parsed['@type'] : 'did not parse');

  /* The reader's hash routes count from zero, so #/read/genesis/1 is Genesis
     2. Carrying that into a public URL would put every chapter one address
     off its own name. */
  await page.goto(ctx.base + 'read/genesis/2/');
  const two = await page.locator('.reader').innerText();
  t.check('the address is the printed chapter, not the reader\'s index',
          two.indexOf('The heavens, the earth, and all their vast array') !== -1 &&
          two.indexOf('Now the serpent was more subtle') === -1,
          two.slice(0, 50).replace(/\s+/g, ' '));

  /* The threads are the argument. Thirteen of them, each following one
     question across eight hundred years of writing, and until now the only
     part of the site with no address a crawler could ask for or a preview
     could unfurl -- while 2,537 chapters, which are in every Bible ever
     printed, all had one. The passages have to be here with the scripts
     blocked for the same reason the scripture does. */
  await page.goto(ctx.base + 'threads/the-dead/');
  const thread = await page.locator('body').innerText();
  t.check('a thread is a real page, with its passages in the HTML',
          thread.indexOf('You dry bones, hear Yahweh') !== -1 &&
          thread.indexOf('Where do the dead go?') !== -1,
          thread.slice(0, 40).replace(/\s+/g, ' '));

  const stopLinks = await page.locator('a[href*="../read/"], a[href*="read/"]').count();
  t.check('and every stop links the chapter it quotes',
          stopLinks >= 10, stopLinks + ' links');

  t.check('the thread page names itself rather than the site',
          (await page.title()).indexOf('Where do the dead go?') === 0,
          await page.title());

  await page.goto(ctx.base + 'threads/');
  const hub = await page.locator('body').innerText();
  t.check('the threads hub lists all thirteen as real anchors',
          (await page.locator('.thread-list a').count()) === 13,
          await page.locator('.thread-list a').count() + ' of 13');

  const trumpetLinks = await page.locator('.thread-list a[href*="seven-trumpets"]').count();
  t.check('the seven-trumpets investigation is linked from the hub',
          trumpetLinks === 1, trumpetLinks + ' matching links');

  await page.goto(ctx.base + 'threads/seven-trumpets/');
  const trumpetThread = await page.locator('body').innerText();
  t.check('the seven-trumpets investigation has its own crawlable title',
          (await page.title()).indexOf('When will the seven trumpets of Revelation happen?') === 0,
          await page.title());
  const trumpetStopLinks = await page.locator('a[href*="../read/"], a[href*="read/"]').count();
  t.check('the new investigation links its evidence stops to source chapters',
          trumpetStopLinks >= 18, trumpetStopLinks + ' source links');
  const blastOrder = [
    'The first sounded', 'The second angel sounded',
    'The third angel sounded', 'The fourth angel sounded',
    'The fifth angel sounded', 'The sixth angel sounded',
    'The seventh angel sounded'
  ].map(label => trumpetThread.indexOf(label));
  t.check('the seven-trumpets thread preserves all seven blasts in order and does not invent a date',
          blastOrder.every((position, i) => position >= 0 &&
            (i === 0 || position > blastOrder[i - 1])) &&
          trumpetThread.indexOf('no year, date, or calculation') !== -1 &&
          trumpetThread.indexOf('Seal up the things which the seven thunders said') !== -1,
          blastOrder.join(', ') + ' | ' + trumpetThread.slice(-180));

  // The seven-trumpets checks above leave the browser on that thread's page,
  // so go back to the hub before looking for the tablets link on it.
  await page.goto(ctx.base + 'threads/');
  const tabletsHubLinks = page.locator('.thread-list a').filter({
    hasText: 'Where are the tablets of the Ten Commandments?'
  });
  const tabletsLinks = await tabletsHubLinks.count();
  const tabletsHref = tabletsLinks === 1
    ? await tabletsHubLinks.first().getAttribute('href') : '(no unique title link)';
  t.check('the tablets investigation is linked from the hub',
          tabletsLinks === 1 && tabletsHref.includes('ten-commandments-tablets'),
          tabletsLinks + ' title links; href=' + tabletsHref);

  await page.goto(ctx.base + 'threads/ten-commandments-tablets/');
  const tabletsThread = await page.locator('body').innerText();
  t.check('the tablets investigation has its own crawlable title',
          (await page.title()).indexOf('Where are the tablets of the Ten Commandments?') === 0,
          await page.title());
  const tabletsStopLinks = await page.locator('a[href*="../read/"], a[href*="read/"]').count();
  t.check('the tablets investigation links its evidence stops to source chapters',
          tabletsStopLinks >= 14, tabletsStopLinks + ' source links');
  t.check('the tablets thread distinguishes the replacement tablets, later traditions, and the unknown physical location',
          tabletsThread.indexOf('replacement set') !== -1 &&
          tabletsThread.indexOf('2 Maccabees') !== -1 &&
          tabletsThread.indexOf('present location of the replacement tablets') !== -1,
          tabletsThread.slice(-240));
  const tabletsSourceLinks = await page.locator('.thread-sources a[href^="https://"]').count();
  t.check('the tablets thread publishes its research sources as links',
          tabletsSourceLinks >= 5, tabletsSourceLinks + ' research sources');


  /* The one thread that reaches furthest back reads its span off the eras it
     actually touches. Its third stop is the Isaiah apocalypse, which this
     volume files in Section II with the rest of Isaiah 1-39, so reading the
     ends of the list gave "IV to IX" for a thread that runs II to IX. */
  t.check('and says how far each one travels, from the eras it reaches',
          hub.indexOf('II to IX') !== -1, hub.slice(0, 60).replace(/\s+/g, ' '));

  /* The axis, which the reader draws as positioned bars: a crawler sees no
     canvas and neither does anybody with the stylesheet off, so the same
     reordering is written out in words. */
  await page.goto(ctx.base + 'timeline/');
  const axis = await page.locator('body').innerText();
  t.check('the timeline is a real page with the ranges in words',
          /760.760.750 BCE|760-750 BCE|760–750 BCE/.test(axis) &&
          axis.indexOf('Amos') !== -1,
          axis.slice(0, 50).replace(/\s+/g, ' '));
  t.check('and says which of its ranges are not one date',
          /are not one date/.test(axis));

  /* Two hops from here to any chapter in the library: this page links every
     work, and every work page links every one of its chapters. */
  await page.goto(ctx.base + 'contents/');
  const links = await page.locator('a[href*="read/"]').count();
  /* The page now also lists the library As a story and in Canonical order
     behind its switch, so a work can be linked more than once. What has to
     hold is that every work is a real anchor, and that the plain list in
     the HTML still links each of them. */
  const linked = await page.locator('a[href*="read/"]').evaluateAll(as =>
    new Set(as.map(a => (a.getAttribute('href').match(/read\/([^\/#?]+)/) || [])[1]).filter(Boolean)).size);
  const listed = await page.locator('details.pv-static a[href*="read/"]').count();
  t.check('the contents page links every work as a real anchor',
          linked === manifest.totals.works && (listed === manifest.totals.works || links === manifest.totals.works),
          linked + ' works linked, ' + listed + ' in the plain list, of ' + manifest.totals.works);

  await page.goto(ctx.base + 'read/genesis/1/');
  await page.locator('.pager a[rel=next]').click();
  await page.waitForLoadState('load');
  t.check('and next really walks to the next chapter',
          page.url().endsWith('/read/genesis/2/'), page.url());

  await page.close();

  const BASE_URL = 'https://thebookandme.com';

  /* The sitemap is the list handed to a crawler that has not found the
     contents page. A URL in it with nothing behind it is a 404 reported by
     the site about itself. */
  const xml = fs.readFileSync(path.join(docs, 'sitemap.xml'), 'utf8');
  const locs = (xml.match(/<loc>([^<]+)<\/loc>/g) || [])
    .map(m => m.replace(/<\/?loc>/g, ''));
  /* The root, the contents hub, the timeline, the threads hub, and one page
     per thread -- on top of the work and chapter pages. The threads were the
     last part of the site with no address a crawler could ask for, which was
     the wrong way round: the chapters are in every Bible and the threads are
     the thing this arrangement exists to make possible. */
  const threads = JSON.parse(
    fs.readFileSync(path.join(docs, 'data', 'threads.json'), 'utf8'));
  // root + contents + timeline + threads hub, then the four information pages
  // (about, contact, privacy, press), then the Stories page, then the Enoch
  // reading plan, then seven Enoch study pages (the hub, five sections of
  // 1 Enoch, and Genesis 6 beside the Watchers), then the shorts briefs,
  // then the podcast feed, then the Bible study resources page, then the map
  // guide page, then one page per thread.
  // Then the places hub and one page per place the build wrote. The places
  // are counted from the output rather than written down here, because how
  // many places earn a page follows the data (build_pages.select_places).
  const placesDir = path.join(docs, 'places');
  const places = fs.existsSync(placesDir)
    ? fs.readdirSync(placesDir).filter(d =>
        fs.existsSync(path.join(placesDir, d, 'index.html')))
    : [];
  // Plus the podcast episode list page at /podcast/, and Paul's journeys at
  // /journeys/paul/.
  // Plus /enoch/quoted-in-the-bible/ (Stage 3).
  const enochQuoted = fs.existsSync(path.join(docs, 'enoch', 'quoted-in-the-bible', 'index.html')) ? 1 : 0;
  const enochFaq = fs.existsSync(path.join(docs, 'enoch-faq', 'index.html')) ? 1 : 0;
  const journeys = fs.existsSync(path.join(docs, 'journeys', 'paul', 'index.html')) ? 1 : 0;
  // Plus /support/, listed while it is open for contributions (not noindex).
  const supportFile = path.join(docs, 'support', 'index.html');
  const support = fs.existsSync(supportFile) &&
    !fs.readFileSync(supportFile, 'utf8').includes('content="noindex"') ? 1 : 0;
  const extras = 2 + 2 + 4 + 1 + 1 + 7 + 1 + 1 + 1 + 1 + 1 + journeys + enochQuoted + enochFaq + support + threads.length +
    (places.length ? 1 + places.length : 0);
  t.check('the sitemap lists the root, the hubs, the threads and every page',
          locs.length === expected + extras,
          locs.length + ' of ' + (expected + extras));
  t.check('the places hub and every place page are listed',
          places.length === 0 ||
          (locs.indexOf(BASE_URL + '/places/') !== -1 &&
           places.every(d => locs.indexOf(BASE_URL + '/places/' + d + '/') !== -1)),
          places.length + ' place pages');
  t.check('the Stories page is listed',
          locs.indexOf(BASE_URL + '/stories/') !== -1);
  t.check('the Enoch study pages are listed',
          locs.indexOf(BASE_URL + '/enoch/') !== -1 &&
          locs.indexOf(BASE_URL + '/enoch/watchers/') !== -1 &&
          locs.indexOf(BASE_URL + '/enoch/and-genesis-6/') !== -1 &&
          locs.indexOf(BASE_URL + '/enoch/quoted-in-the-bible/') !== -1);
  t.check('the shorts briefs page is listed',
          locs.indexOf(BASE_URL + '/shorts/') !== -1);
  t.check('the podcast episode list is listed',
          locs.indexOf(BASE_URL + '/podcast/') !== -1);
  t.check('the podcast feed is listed',
          locs.indexOf(BASE_URL + '/podcast.xml') !== -1);
  t.check('the timeline and every thread are among them',
          locs.indexOf(BASE_URL + '/timeline/') !== -1 &&
          locs.indexOf(BASE_URL + '/threads/') !== -1 &&
          threads.every(x => locs.indexOf(BASE_URL + '/threads/' + x.id + '/') !== -1),
          threads.length + ' threads');
  t.check('the about, contact, privacy and press pages are listed',
          ['about', 'contact', 'privacy', 'press'].every(
            x => locs.indexOf(BASE_URL + '/' + x + '/') !== -1),
          'four information pages');
  t.check('and lists nothing twice',
          new Set(locs).size === locs.length,
          (locs.length - new Set(locs).size) + ' duplicates');

  const BASE = BASE_URL;
  const missing = locs.filter(u => {
    let rel = u.slice(BASE.length).replace(/^\//, '');
    if (rel === '') rel = 'index.html';
    const file = path.join(docs, rel);
    return !fs.existsSync(file) && !fs.existsSync(path.join(file, 'index.html'));
  });
  t.check('and every address in it has a file behind it',
          missing.length === 0, missing.slice(0, 3).join(', '));

  const robots = fs.readFileSync(path.join(docs, 'robots.txt'), 'utf8');
  const robotsPrefix = 'Disallow: ' + new URL(BASE).pathname.replace(/\/$/, '');
  t.check('robots.txt points at the sitemap and keeps crawlers off the 13 MB copy',
          robots.indexOf(BASE + '/sitemap.xml') !== -1 &&
          /* The path the site is served from, which is nothing at all on the
             custom domain and was /The-Book on the project Pages address.
             robots.txt paths are site-relative, so the rule has to follow
             whatever BASE says rather than name a prefix of its own.
             Pages serves the file at /the-book, so that pretty URL has to
             be disallowed as well as the .html address. */
          robots.indexOf(robotsPrefix + '/the-book.html') !== -1 &&
          robots.indexOf(robotsPrefix + '/the-book\n') !== -1);

  t.check('there is a 404 page for the addresses that are not there',
          fs.existsSync(path.join(docs, '404.html')));

  /* /exodus/31 is how people share a chapter; the page lives at
     /read/exodus/31/. The 404 sends the short form on, so it has to load
     the script that does it, from the root, at any depth. */
  t.check('the 404 page forwards short chapter addresses',
          fs.readFileSync(path.join(docs, '404.html'), 'utf8')
            .indexOf('src="/assets/short-link.js"') !== -1 &&
          fs.existsSync(path.join(docs, 'assets', 'short-link.js')));
};
