// SPDX-License-Identifier: Apache-2.0
// Judge the skipped tests in a Playwright junit.xml against lib/expected-skips.json.
//   node check-skips.mjs <junit.xml> <expected-skips.json> "<--project=a --project=b>"
// Fails (exit 1) when: a test was skipped that is not listed; a listed test (whose project ran) is missing from the
// report; or a listed test failed. A listed test that ran and passed is only reported (the entry is stale).
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const decode = (s) => s.replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&');
const attr = (tag, name) => {
  const m = new RegExp(`\\s${name}="([^"]*)"`).exec(tag);
  return m ? decode(m[1]) : '';
};

/** Every <testcase> in a junit report: { name, classname, state: passed|skipped|failed }. */
export function parseJunit(xml) {
  const cases = [];
  const re = /<testcase\b([^>]*?)(\/>|>([\s\S]*?)<\/testcase>)/g;
  for (let m; (m = re.exec(xml)); ) {
    const body = m[3] ?? '';
    const state = /<(failure|error)\b/.test(body) ? 'failed' : /<skipped\b/.test(body) ? 'skipped' : 'passed';
    cases.push({ name: attr(m[1], 'name'), classname: attr(m[1], 'classname'), state });
  }
  return cases;
}

/** Problems found (empty when the report is acceptable) and notes. */
export function judge(cases, expected, projectsRun) {
  const problems = [];
  const notes = [];
  const matches = (c, e) => `${c.classname} ${c.name}`.includes(e.file) && c.name.includes(e.title);
  const claimed = new Set();
  for (const e of expected) {
    if (!e.file || !e.title || !e.reason || !e.project) problems.push(`expected-skips.json entry needs project, file, title and reason: ${JSON.stringify(e)}`);
  }
  for (const e of expected) {
    if (!projectsRun.includes(e.project)) continue;
    const found = cases.filter((c) => matches(c, e));
    if (found.length === 0) problems.push(`expected-skip test is missing from the report: ${e.file} > ${e.title}`);
    for (const c of found) {
      claimed.add(c);
      if (c.state === 'failed') problems.push(`expected-skip test ran and failed: ${e.file} > ${e.title}`);
      if (c.state === 'passed') notes.push(`expected-skip test ran and passed (remove its entry): ${e.file} > ${e.title}`);
    }
  }
  for (const c of cases) {
    if (c.state === 'skipped' && !claimed.has(c)) problems.push(`unexpected skipped test: ${c.classname} > ${c.name}`);
  }
  return { problems, notes };
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const [junitPath, listPath, projectArgs = ''] = process.argv.slice(2);
  const cases = parseJunit(readFileSync(junitPath, 'utf8'));
  const expected = JSON.parse(readFileSync(listPath, 'utf8')).skips ?? [];
  const projectsRun = projectArgs.split(/\s+/).filter(Boolean).map((a) => a.replace(/^--project=/, ''));
  const { problems, notes } = judge(cases, expected, projectsRun);
  const skipped = cases.filter((c) => c.state === 'skipped').length;
  console.log(`[e2e] ${cases.length} tests in the report, ${skipped} skipped, ${expected.length} expected skip(s) listed`);
  for (const n of notes) console.log(`[e2e] note: ${n}`);
  for (const p of problems) console.error(`[e2e] ${p}`);
  if (problems.length) {
    console.error('[e2e] failing: a test must not silently skip (tests/e2e/lib/expected-skips.json lists the only allowed skips)');
    process.exit(1);
  }
}
