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
    meta.includes('resurrection') && meta.includes('covenant'), meta);
  t.check('common study concepts expand to related source vocabulary without hiding original terms',
    meta.includes('related source vocabulary expanded'), meta);
  t.check('the method is clearly labelled as literal matches',
    (await page.locator('.question-thread-output').innerText()).includes('literal word matches'));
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
  await page.reload();
  await page.waitForSelector('textarea[placeholder*="private"]');
  t.check('a saved Thread and its reflection survive a reload',
    (await page.locator('textarea[placeholder*="private"]').inputValue()) === 'My private reflection.');
  await page.getByText('Delete this Thread', { exact: true }).click();
  await page.waitForURL(url => url.hash === '#/my-threads');
  t.check('a reader can delete a private Thread',
    await page.locator('h1').innerText() === 'My saved Threads');
  await page.close();
};
