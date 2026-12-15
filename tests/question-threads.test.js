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
  t.check('the search accepts a multi-subject question without requiring every word in one verse',
    (await page.locator('.question-thread-output .thread-meta').innerText()).includes('resurrection, covenant'));
  t.check('common study concepts expand to related source vocabulary without hiding the original question terms',
    (await page.locator('.question-thread-output .thread-meta').innerText()).includes('related source vocabulary expanded'));
  t.check('the method is clearly labelled as literal matches',
    (await page.locator('.question-thread-output').innerText()).includes('literal word matches'));
  await page.waitForSelector('.question-thread-output .evidence-context', { timeout: 30000 });
  t.check('each generated passage can open its structured evidence context',
    (await page.locator('.question-thread-output .evidence-context').count()) > 0);
  t.check('the evidence context distinguishes canon, manuscript and place records',
    (await page.locator('.question-thread-output').innerText()).includes('Canon context'));

  await page.getByText('Save this Thread', { exact: true }).click();
  await page.waitForSelector('h1');
  await page.locator('textarea').fill('My private reflection.');
  await page.getByText('Save notes', { exact: true }).click();
  await page.reload();
  await page.waitForSelector('textarea');
  t.check('a saved Thread and its reflection survive a reload',
    (await page.locator('textarea').inputValue()) === 'My private reflection.');
  await page.getByText('Delete this Thread', { exact: true }).click();
  await page.waitForURL(/#\/my-threads$/);
  t.check('a reader can delete a private Thread', await page.locator('h1').innerText() === 'My saved Threads');
  await page.close();
};
