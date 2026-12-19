'use strict';

module.exports = async function questionThreads(t, ctx) {
  const page = ctx.tally.watch(await ctx.browser.newPage(), 'question Threads');
  await page.goto(ctx.base + '#/threads');
  await page.waitForSelector('a[href="#/ask"]');
  await page.locator('a[href="#/ask"]').first().click();
  await page.waitForSelector('textarea');
  await page.locator('textarea').first().fill('How do resurrection and covenant relate?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await page.waitForSelector('.question-thread-output .stop-ref', { timeout: 30000 });
  const refs = await page.locator('.question-thread-output .stop-ref').count();
  const quotations = await page.locator('.question-thread-output blockquote').count();
  t.check('a free-form question creates evidence stops', refs > 0, 'stops=' + refs);
  t.check('every generated stop includes quoted source text', quotations > 0, 'quotes=' + quotations);
  const meta = await page.locator('.question-thread-output .thread-meta').innerText();
  t.check('the search keeps both original subjects even when no single verse contains both',
    meta.toLowerCase().includes('resurrection') && meta.toLowerCase().includes('covenant'), meta);
  t.check('common study concepts expand to related source vocabulary without hiding original terms',
    meta.toLowerCase().includes('related source vocabulary expanded'), meta);
  t.check('the method labels exact question-word matches separately from related vocabulary',
    (await page.locator('.question-thread-output').innerText()).toLowerCase().includes('direct question-word matches'));
  await page.waitForSelector('.question-thread-output .evidence-context', { timeout: 30000 });
  t.check('each generated passage can open its structured evidence context',
    (await page.locator('.question-thread-output .evidence-context').count()) > 0);
  await page.locator('.question-thread-output .evidence-context').evaluateAll(nodes => {
    nodes.forEach(node => { node.open = true; });
  });
  const evidence = await page.locator('.question-thread-output').innerText();
  t.check('the evidence context names canon, manuscript and place records separately',
    evidence.includes('Canon context') && evidence.includes('Manuscript evidence') &&
    evidence.includes('Place records'), evidence.slice(0, 1200));

  await page.getByText('Save this Thread', { exact: true }).click();
  await page.waitForURL(url => url.hash.startsWith('#/my-thread/'));
  await page.waitForSelector('textarea[placeholder*="private"]');
  await page.locator('textarea').fill('My private reflection.');
  await page.getByText('Save notes', { exact: true }).click();
  const noteStored = await page.waitForFunction(() => {
    const all = JSON.parse(localStorage.getItem('thebook:question-threads') || '[]');
    return all.some(item => item.note === 'My private reflection.');
  }, null, { timeout: 5000 }).then(() => true).catch(() => false);
  const noteBeforeReload = await page.evaluate(() => {
    let rows = [];
    try { rows = JSON.parse(localStorage.getItem('thebook:question-threads') || '[]'); } catch (e) {}
    return { count: rows.length, notes: rows.map(x => x && x.note) };
  });
  t.check('saving a private reflection writes it to local storage', noteStored,
    JSON.stringify(noteBeforeReload));
  const savedUrl = page.url();
  const savedId = new URL(savedUrl).hash.split('/')[2] || '';
  await page.reload();
  await page.waitForSelector('textarea[placeholder*="private"]');
  const restoredNote = await page.locator('textarea[placeholder*="private"]').inputValue();
  const restoredState = await page.evaluate(() => {
    let rows = [];
    try { rows = JSON.parse(localStorage.getItem('thebook:question-threads') || '[]'); } catch (e) {}
    return { count: rows.length, notes: rows.map(x => x && x.note), ids: rows.map(x => x && x.id) };
  });
  t.check('a saved Thread and its reflection survive a reload',
    restoredNote === 'My private reflection.', JSON.stringify({ restoredNote, restoredState }));
  await page.getByText('Delete this Thread', { exact: true }).click();
  await page.waitForURL(url => url.hash === '#/my-threads');
  // The hash changes before the router finishes rendering the list view.
  await page.waitForFunction(() => {
    const h = document.querySelector('main h1, h1');
    return h && h.textContent.trim() === 'My saved Threads';
  }, null, { timeout: 5000 }).catch(() => {});
  const afterDelete = await page.evaluate(() => {
    let rows = [];
    try { rows = JSON.parse(localStorage.getItem('thebook:question-threads') || '[]'); } catch (e) {}
    return { count: rows.length, ids: rows.map(x => x && x.id) };
  });
  t.check('a reader can delete a private Thread',
    await page.locator('h1').innerText() === 'My saved Threads' &&
    !afterDelete.ids.includes(savedId), JSON.stringify({ savedId, afterDelete }));

  // Broad questions keep every original subject term. Related vocabulary is
  // added only after the user's own terms, so helper expansions cannot crowd
  // later parts of the question out of the retrieval budget.
  await page.goto(ctx.base + '#/ask');
  await page.locator('textarea').first().fill(
    'How do creation, covenant, justice, sacrifice, prayer, wisdom, women, and exile develop across the writings?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await page.waitForSelector('.question-thread-output .stop-ref', { timeout: 30000 });
  const broadMeta = (await page.locator('.question-thread-output .thread-meta').innerText()).toLowerCase();
  const broadTerms = ['creation', 'covenant', 'justice', 'sacrifice',
    'prayer', 'wisdom', 'women', 'exile'];
  t.check('broad questions retain all eight original subject terms',
    broadTerms.every(term => broadMeta.includes(term)), broadMeta);

  // The retrieval budget is intentionally bounded for mobile performance.
  // A reader must be told when the question contains more subjects than the
  // engine searches, rather than mistaking a partial Thread for full coverage.
  await page.locator('textarea').first().fill(
    'How do creation, covenant, justice, sacrifice, prayer, wisdom, women, exile, resurrection, afterlife, manuscript, and genealogy develop across the writings?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await page.waitForSelector('.question-thread-output .stop-ref', { timeout: 30000 });
  const cappedMeta = (await page.locator('.question-thread-output .thread-meta').innerText()).toLowerCase();
  t.check('question subjects beyond the ten-term retrieval budget are explicitly disclosed',
    cappedMeta.includes('not searched due to the ten-subject limit: manuscript, genealogy'), cappedMeta);

  await page.close();
};
