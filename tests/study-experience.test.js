'use strict';

module.exports = async function studyExperience(t, ctx) {
  const page = ctx.tally.watch(await ctx.browser.newPage(), 'study experience');

  await page.goto(ctx.base + '#/read/1-enoch-the-book-of-the-watchers-chapters-1-36/5');
  await page.waitForSelector('.reader .v');
  await page.waitForSelector('.chapter-intro');
  const chapter = await page.locator('.chapter-intro').innerText();
  t.check('the interactive reader keeps the authored chapter introduction',
    chapter.includes('Watchers') && chapter.includes('Mount Hermon'), chapter.slice(0, 240));
  t.check('the chapter introduction includes its curated place note',
    chapter.includes('snow-capped mountain') && chapter.includes('Mount Hermon'), chapter.slice(0, 320));

  await page.goto(ctx.base + '#/read/jude/0');
  await page.waitForSelector('.reader .v');
  await page.waitForSelector('.chapter-intro');
  const jude = await page.locator('.chapter-intro').innerText();
  t.check('the reader falls back to a chapter introduction when no chapter note exists',
    jude.includes('Jude') && jude.includes('1 Enoch 1:9'), jude.slice(0, 260));
  await page.waitForSelector('.book-about');
  const about = await page.locator('.book-about').innerText();
  t.check('the first chapter also carries its authored work introduction',
    about.includes('one-chapter letter') && about.includes('World English Bible'), about.slice(0, 260));

  await page.close();
};
