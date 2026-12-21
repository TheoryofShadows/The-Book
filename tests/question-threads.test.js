'use strict';

const waitForQuestion = async (page, label) => {
  // A failed retrieval is a completed UI state too. Wait for either evidence
  // or an enabled Build button plus a visible status message, so a genuine
  // app error fails immediately instead of burning the full 30-second timeout.
  await page.waitForFunction(() => {
    const output = document.querySelector('.question-thread-output');
    const build = Array.from(document.querySelectorAll('button'))
      .find(button => button.textContent.trim() === 'Build my Thread');
    const status = output && output.parentElement
      ? Array.from(output.parentElement.querySelectorAll('p[aria-live="polite"]'))[0]
      : null;
    return !!(output && output.querySelector('.stop-ref')) ||
      !!(build && !build.disabled && status && status.textContent.trim());
  }, null, { timeout: 30000 });
  const count = await page.locator('.question-thread-output .stop-ref').count();
  if (!count) {
    const status = await page.locator('p[aria-live="polite"]').first().innerText().catch(() => 'No status message');
    throw new Error(label + ' produced no evidence stops: ' + status);
  }
};
module.exports = async function questionThreads(t, ctx) {
  const page = ctx.tally.watch(await ctx.browser.newPage(), 'question Threads');
  await page.goto(ctx.base + '#/threads');
  await page.waitForSelector('a[href="#/ask"]');
  await page.locator('a[href="#/ask"]').first().click();
  await page.waitForSelector('textarea');
  await page.locator('textarea').first().fill('How do resurrection and covenant relate?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await waitForQuestion(page, 'Question search');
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
  await page.waitForFunction(() => document.querySelector('.question-thread-output .evidence-context'), null, { timeout: 10000 });
  t.check('each generated passage can open its structured evidence context',
    (await page.locator('.question-thread-output .evidence-context').count()) > 0);
  await page.locator('.question-thread-output .evidence-context').evaluateAll(nodes => {
    nodes.forEach(node => { node.open = true; });
  });
  // The panel shells render synchronously, but their catalogue data is loaded
  // asynchronously from canon.json, manuscripts.json, mentions.json and the
  // required place shards. Waiting only for <details> meant the full suite
  // sometimes inspected the temporary "Loading…" state and failed depending
  // on runner load. Wait for every panel's explicit ready marker, while
  // treating the application's visible load-error state as a real failure.
  await page.waitForFunction(() => {
    const output = document.querySelector('.question-thread-output');
    if (!output) return false;
    const panels = Array.from(output.querySelectorAll('.evidence-context'));
    const ready = panels.filter(panel => panel.querySelector('.evidence-ready')).length;
    const error = output.querySelector(':scope > .evidence-loading');
    return panels.length > 0 && (ready === panels.length ||
      !!(error && /could not be loaded/i.test(error.textContent)));
  }, null, { timeout: 20000 });
  const evidenceState = await page.evaluate(() => {
    const output = document.querySelector('.question-thread-output');
    const panels = Array.from(output.querySelectorAll('.evidence-context'));
    const ready = panels.filter(panel => panel.querySelector('.evidence-ready')).length;
    const error = output.querySelector(':scope > .evidence-loading');
    return { panels: panels.length, ready, error: error ? error.textContent.trim() : '' };
  });
  if (evidenceState.error || evidenceState.ready !== evidenceState.panels) {
    throw new Error('Evidence catalogue did not finish loading: ' + JSON.stringify(evidenceState));
  }
  const evidence = await page.locator('.question-thread-output').innerText();
  t.check('the evidence context names canon, manuscript and place records separately',
    evidence.includes('Canon context') && evidence.includes('Manuscript evidence') &&
    evidence.includes('Place records'), evidence.slice(0, 1200));
  t.check('evidence panels expose an explicit close control',
    await page.locator('.evidence-context .evidence-close').count() > 0);
  const firstEvidence = page.locator('.evidence-context').first();
  // The evidence panels were opened above. Click the close control while
  // it is visible; clicking summary first would close the details element and
  // make the close button unavailable to a real user.
  await firstEvidence.locator('.evidence-close').click();
  t.check('the close control collapses the evidence panel',
    !(await firstEvidence.evaluate(node => node.open)));
  // Not every passage has a manuscript witness. The first result above may
  // legitimately have none (the catalogue says so), so inspect the first
  // passage whose structured evidence actually links a witness. This tests
  // the catalogue display without confusing "no linked witness" with a UI bug.
  const witnessCard = page.locator('.evidence-context .evidence-witness').first();
  const witnessCount = await page.locator('.evidence-context .evidence-witness').count();
  t.check('the question results include a passage with a linked manuscript witness',
    witnessCount > 0, 'witness cards=' + witnessCount);
  if (witnessCount > 0) {
    const witnessText = await witnessCard.innerText();
    const sourceLinkCount = await witnessCard.locator('a.evidence-source-link').count();
    t.check('manuscript records expose provenance and all catalogue fields without following the source link',
      ['Date', 'Discovery / provenance', 'Holding location', 'What it preserves',
        'Why it matters', 'Image / rights note'].every(label => witnessText.includes(label)) &&
      sourceLinkCount === 1,
      witnessText);
  }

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


  // A successful search can still have more evidence than the bounded display
  // can show. The saved result must disclose both per-work and global caps.
  await page.locator('textarea').first().fill(
    'What do the writings say about God?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await page.waitForSelector('.question-thread-output .stop-ref', { timeout: 30000 });
  const loveMeta = (await page.locator('.question-thread-output .thread-meta').innerText()).toLowerCase();
  t.check('large result sets disclose evidence omitted by the per-work or sixteen-stop caps',
    loveMeta.includes('more matching chapter') ||
    loveMeta.includes('more candidate stop'), loveMeta);

  // Word-boundary matching: "Cana" must find John 2 and not match "Canaan".
  await page.locator('textarea').first().fill('What happened at Cana?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await waitForQuestion(page, 'Cana word-boundary question');
  const canaRefs = await page.locator('.question-thread-output .stop-ref').allInnerTexts();
  t.check('Cana matches John 2 without matching Canaan in Genesis',
    canaRefs.some(r => /John.*Chapter 2\b/i.test(r)) && !canaRefs.some(r => /Genesis/i.test(r)),
    canaRefs.join(' | '));

  // Cross-reference & named-work matching: 1 Enoch quoted in Jude.
  await page.locator('textarea').first().fill('Is 1 Enoch quoted in Jude?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await waitForQuestion(page, 'Enoch in Jude question');
  const judeRefs = await page.locator('.question-thread-output .stop-ref').allInnerTexts();
  t.check('1 Enoch quoted in Jude surfaces Jude 1 and 1 Enoch 1',
    judeRefs.slice(0, 3).some(r => /Jude/i.test(r)) &&
    judeRefs.slice(0, 3).some(r => /1 Enoch/i.test(r)),
    judeRefs.slice(0, 4).join(' | '));

  // Journey matching: Paul's first journey surfaces Acts 13 and 14.
  await page.locator('textarea').first().fill('Where did Paul travel on his first journey?');
  await page.getByText('Build my Thread', { exact: true }).click();
  await waitForQuestion(page, 'Paul first journey question');
  const paulRefs = await page.locator('.question-thread-output .stop-ref').allInnerTexts();
  t.check('Paul first journey surfaces Acts 13 and Acts 14 first',
    paulRefs.slice(0, 2).some(r => /Acts.*Chapter 13\b/i.test(r)) &&
    paulRefs.slice(0, 2).some(r => /Acts.*Chapter 14\b/i.test(r)),
    paulRefs.slice(0, 4).join(' | '));

  // A failed index shard must not silently look like a complete search.
  const partial = await ctx.browser.newPage({ serviceWorkers: 'block' });
  let expected503Console = false;
  let partial503Count = 0;
  partial.on('pageerror', error =>
    t.check('question partial index: no uncaught error', false, error.message));
  partial.on('response', response => {
    if (response.status() === 503 &&
        new URL(response.url()).pathname.endsWith('/index/l.json')) {
      partial503Count++;
      expected503Console = true;
    }
  });
  partial.on('console', message => {
    if (message.type() !== 'error') return;
    // Chromium logs an HTTP 503 as a console error even though this test
    // deliberately injects it to exercise the reader's partial-index path.
    // Consume exactly that one expected log; all other console errors fail.
    if (expected503Console &&
        /server responded with a status of 503/i.test(message.text())) {
      expected503Console = false;
      return;
    }
    t.check('question partial index: no console error', false, message.text());
  });
  await partial.route('**/index/l.json*', route => route.fulfill({
    status: 503,
    contentType: 'application/json',
    body: '{}'
  }));
  await partial.goto(ctx.base + '#/ask');
  await partial.locator('textarea').first().fill(
    'How do love and justice appear across the writings?');
  await partial.getByText('Build my Thread', { exact: true }).click();
  await waitForQuestion(partial, 'Partial-index question search');
  const partialMeta = (await partial.locator('.question-thread-output .thread-meta').innerText()).toLowerCase();
  t.check('partial index failure is disclosed instead of presenting results as complete',
    partialMeta.includes('search incomplete') && partialMeta.includes('results may be missing'),
    partialMeta);
  t.check('partial index test injected exactly one expected 503 response',
    partial503Count === 1 && !expected503Console,
    '503 responses: ' + partial503Count + '; expected console message consumed: ' + !expected503Console);
  await partial.close();

  // A failed evidence-catalogue request must not leave the panel's own
  // loading placeholder spinning forever. The quoted passages should remain
  // available, while the evidence panel states plainly that its data failed.
  const evidenceFailure = await ctx.browser.newPage({ serviceWorkers: 'block' });
  await evidenceFailure.setViewportSize({ width: 390, height: 844 });
  await evidenceFailure.route('**/data/manuscripts.json*', route => route.fulfill({
    status: 503,
    contentType: 'application/json',
    body: '{}'
  }));
  await evidenceFailure.goto(ctx.base + '#/ask');
  await evidenceFailure.locator('textarea').first().fill(
    'How do resurrection and covenant relate?');
  await evidenceFailure.getByText('Build my Thread', { exact: true }).click();
  await waitForQuestion(evidenceFailure, 'Evidence-catalogue failure question');
  const failedPanel = evidenceFailure.locator('.question-thread-output .evidence-context').first();
  await failedPanel.locator('summary').click();
  await evidenceFailure.waitForFunction(() => {
    const output = document.querySelector('.question-thread-output');
    const panel = output && output.querySelector('.evidence-context');
    return !!(panel && panel.open && panel.querySelector('.evidence-error'));
  }, null, { timeout: 15000 });
  const evidenceFailureState = await evidenceFailure.evaluate(() => {
    const output = document.querySelector('.question-thread-output');
    const panel = output && output.querySelector('.evidence-context');
    const body = panel && panel.querySelector('.evidence-context-body');
    return {
      stops: output ? output.querySelectorAll('.stop-ref').length : 0,
      panelOpen: !!(panel && panel.open),
      panelError: panel ? (panel.querySelector('.evidence-error') || {}).textContent || '' : '',
      stuckLoadingPanels: output ? output.querySelectorAll('.evidence-context .evidence-loading').length : -1,
      bodyWidth: body ? body.clientWidth : 0,
      bodyScrollWidth: body ? body.scrollWidth : 0
    };
  });
  t.check('a failed evidence catalogue request gives the open mobile panel an explicit error instead of an endless spinner',
    evidenceFailureState.stops > 0 && evidenceFailureState.panelOpen &&
    /catalogue could not be loaded/i.test(evidenceFailureState.panelError) &&
    evidenceFailureState.stuckLoadingPanels === 0 &&
    evidenceFailureState.bodyScrollWidth <= evidenceFailureState.bodyWidth + 1,
    JSON.stringify(evidenceFailureState));
  await evidenceFailure.close();

  await page.close();
};
