'use strict';

module.exports = async function discover(tally, ctx) {
  const page = await ctx.browser.newPage({ viewport: { width: 390, height: 844 } });
  const errors = [];
  page.on('pageerror', error => errors.push(String(error)));
  try {
    const response = await page.goto(ctx.base + 'discover/', { waitUntil: 'domcontentloaded' });
    tally.check('Discover is a real static page', !!response && response.status() === 200,
      response ? 'HTTP ' + response.status() : 'no response');
    tally.check('Discover explains its source-first purpose',
      (await page.locator('h1').textContent()).includes('Follow the evidence'));
    tally.check('Six institution-backed collection/platform leads render',
      await page.locator('.research-card').count() === 6);
    tally.check('Existing library pathways are linked',
      await page.locator('a[href="/contents/"]').count() > 0 &&
      await page.locator('a[href="/threads/"]').count() > 0 &&
      await page.locator('a[href="/timeline/"]').count() > 0);

    tally.check('Five research projects render',
      await page.locator('.agenda-card').count() === 5);

    tally.check('P52 links back to the existing John work page',
      await page.locator('#audit-rylands-p52 a[href="/read/john/"]').count() === 1);

    tally.check('P52 links to its full research dossier',
      await page.locator('#audit-rylands-p52 a[href="/data/research/dossiers/p52.json"]').count() === 1);

    tally.check('MRAH O.0343 links to its full research dossier',
      await page.locator('#audit-mrah-o343-enki-journey a[href="/data/research/dossiers/mrah-o343-enki-journey.json"]').count() === 1);

    tally.check('BM 32544+BM 32644 links to its full research dossier',
      await page.locator('#audit-bm32544-32644-ancient-sumerian a[href="/data/research/dossiers/bm32544-32644-ancient-sumerian.json"]').count() === 1);

    tally.check('Ten named artifact audit targets render',
      await page.locator('#artifact-audits .artifact-card').count() === 10);

    tally.check('The Ananiah family network pilot renders with evidence boundaries',
      await page.locator('#network-ananiah-family-archive-elephantine').count() === 1 &&
      (await page.locator('#network-ananiah-family-archive-elephantine').textContent()).includes('adoption'));

    const search = page.locator('#research-search');
    await search.fill('Elephantine');
    tally.check('Research search narrows the register',
      await page.locator('.research-card:visible').count() === 1 &&
      (await page.locator('.research-card:visible').first().getAttribute('id')) === 'elephantine-texts-and-scripts');

    await search.fill('no matching archive name');
    tally.check('Research search explains an empty result',
      await page.locator('.research-card:visible').count() === 0 &&
      await page.locator('#research-empty').isVisible());

    await search.fill('Pilti');
    tally.check('Research search finds a named person in the family network',
      await page.locator('#network-ananiah-family-archive-elephantine:visible').count() === 1);

    await search.fill('P52');
    tally.check('Research search also finds a named manuscript audit',
      await page.locator('#artifact-audits .artifact-card:visible').count() === 1);

    await search.fill('P272762');
    tally.check('Research search finds the new Enki manuscript witness',
      await page.locator('#artifact-audits .artifact-card:visible').count() === 1 &&
      await page.locator('#audit-mrah-o343-enki-journey:visible').count() === 1);

    await search.fill('P562052');
    tally.check('Research search finds the newly edited bilingual tablet',
      await page.locator('#artifact-audits .artifact-card:visible').count() === 1 &&
      await page.locator('#audit-bm32544-32644-ancient-sumerian:visible').count() === 1);

    await search.fill('');
    tally.check('Clearing research search restores every lead and artifact',
      await page.locator('.research-card:visible').count() === 6 &&
      await page.locator('#artifact-audits .artifact-card:visible').count() === 10);

    const measureOverflow = () => page.evaluate(() => {
      const root = document.documentElement;
      const offenders = Array.from(document.querySelectorAll('body *'))
        .filter(el => !el.classList.contains('skip'))
        .map(el => {
          const r = el.getBoundingClientRect();
          return { el, left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width) };
        })
        .filter(x => x.width && (x.left < -1 || x.right > root.clientWidth + 1))
        .slice(0, 8)
        .map(x => x.el.tagName.toLowerCase() + '.' + String(x.el.className || '').split(' ')[0] +
          ' [' + x.left + ',' + x.right + ']');
      return { scroll: root.scrollWidth, client: root.clientWidth, offenders };
    });
    const overflow390 = await measureOverflow();
    tally.check('Discover has no horizontal overflow at 390px',
      overflow390.scroll <= overflow390.client + 1,
      JSON.stringify(overflow390));

    await page.setViewportSize({ width: 320, height: 740 });
    const overflow320 = await measureOverflow();
    tally.check('Discover has no horizontal overflow at 320px',
      overflow320.scroll <= overflow320.client + 1,
      JSON.stringify(overflow320));

    tally.check('Discover has no uncaught page errors', errors.length === 0, errors.join('; '));
  } finally {
    await page.close();
  }
};
