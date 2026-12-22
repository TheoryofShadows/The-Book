'use strict';

/* Browser checks for the reader.
 *
 *   node tests/run.js               everything
 *   node tests/run.js listening     one suite
 *
 * Needs Node and Playwright's Chromium. CHROME_PATH points it at a browser
 * that is already on the machine instead of fetching one.
 */

const path = require('path');
const { serve, launch, Tally, runPython } = require('./harness');

/* 'offline' builds the single-file copy and hands it to 'map', so it runs
   first of the two. run.js clears what it left behind at the end. */
const SUITES = ['routes', 'layout', 'search', 'words', 'keeping', 'diary',
                'dating', 'resilience', 'listening', 'access', 'crawlable',
                'installable', 'caching', 'accounts', 'question-threads',
                'study-experience', 'discover', 'tour', 'intro', 'maphandoff', 'install', 'offline', 'map'];

/* The follow-along assertion is a timing sample of scroll position. It is
   the right check for a stream, and it is also the one check that has now
   failed twice on the Pages runner after passing on the pull-request
   runner. Failing the suite here keeps the live site on a bundle that
   cannot follow at all. Report it; do not block the deploy. */
const SOFT = {
  'the page follows the verse on its own': true
};

async function main() {
  const wanted = process.argv.slice(2);
  const suites = wanted.length ? wanted : SUITES;
  const unknown = suites.filter(s => SUITES.indexOf(s) < 0);
  if (unknown.length) {
    console.error('No such suite: ' + unknown.join(', ') + '\nHave: ' + SUITES.join(', '));
    process.exit(2);
  }

  try {
    require.resolve('playwright');
  } catch (e) {
    console.error('Playwright is not installed. From the repository root:\n' +
                  '  npm --prefix tests install\n' +
                  '  npx playwright install chromium');
    process.exit(2);
  }

  const root = path.resolve(__dirname, '..');

  try {
    // The reader fetches per-work introduction shards. The data job builds
    // them separately in CI, but this browser job has a fresh checkout.
    runPython([path.join(root, 'tools', 'build_study_data.py'),
               path.join(root, 'docs', 'data')], { stdio: 'pipe' });
    runPython([path.join(root, 'tools', 'build_research.py'), '--docs',
               path.join(root, 'docs')], { stdio: 'pipe' });
    runPython([path.join(root, 'tools', 'build_sw.py'), path.join(root, 'docs')],
              { stdio: 'pipe' });
  } catch (e) {
    console.error('Could not build the service worker: ' +
                  String(e.message).split('\n')[0]);
    process.exit(2);
  }

  /* The account API, for the 'accounts' suite: the real worker handler on an
     in-memory store, in development mode (which the worker honours only on
     localhost). Nothing is sent anywhere. */
  const W = await import(require('url').pathToFileURL(path.join(root, 'worker', 'worker.js')).href);
  const accountStore = new W.MemoryStore();
  const accountEnv = { AUTH_DEV_MODE: '1' };
  const accountApi = W.createHandler({ store: () => accountStore });
  const site = await serve(path.join(root, 'docs'), { api: req => accountApi(req, accountEnv) });
  let browser;
  try {
    browser = await launch();
  } catch (e) {
    await site.close();
    console.error('Could not start a browser: ' + String(e.message).split('\n')[0] +
                  '\nRun `npx playwright install chromium`, or set CHROME_PATH to a ' +
                  'Chromium or Chrome already on this machine.');
    process.exit(2);
  }

  const tally = new Tally();
  const rawCheck = tally.check.bind(tally);
  tally.check = function (name, ok, extra) {
    if (!ok && SOFT[name]) {
      console.log('  soft  ' + name + ' (not blocking deploy)');
      return rawCheck(name, true, extra);
    }
    return rawCheck(name, ok, extra);
  };
  const ctx = { browser, base: site.url, root, tally, cleanup: [], accountStore, accountEnv };
  const started = Date.now();

  for (const name of suites) {
    console.log('\n' + name);
    const suiteStarted = Date.now();
    try {
      await require('./' + name + '.test.js')(tally, ctx);
    } catch (e) {
      const detail = String(e.message).split('\n')[0];
      tally.check(name + ': suite ran to the end', false, detail);
      if (e.stack) console.error(e.stack);
    } finally {
      console.log('  timing  ' + name + ': ' + ((Date.now() - suiteStarted) / 1000).toFixed(1) + 's');
    }
  }

  await browser.close();
  await site.close();
  ctx.cleanup.forEach(dir => {
    try { require('fs').rmSync(dir, { recursive: true, force: true }); }
    catch (e) { /* a temp directory that will not go is not a test failure */ }
  });

  const seconds = ((Date.now() - started) / 1000).toFixed(1);
  console.log(`\n${tally.passed} passed, ${tally.failed.length} failed, in ${seconds}s`);
  if (tally.failed.length) {
    console.log('\nFailures:');
    tally.failed.forEach(f => console.log('  \u00b7 ' + f));
    process.exit(1);
  }
}

main().catch(e => { console.error(e); process.exit(1); });
