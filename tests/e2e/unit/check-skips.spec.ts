// SPDX-License-Identifier: Apache-2.0
/** Unit tests for harness/check-skips.mjs: only the named tests may skip on the harness run (no hub, no browser). */
import { expect, test } from '@playwright/test';
import { judge, parseJunit, type ExpectedSkip } from '../harness/check-skips.mjs';

const LISTED: ExpectedSkip = { project: 'golden', file: '03d-backup.spec.ts', title: 'whole-box backup', reason: 'no destination' };
const case_ = (name: string, state: 'ok' | 'skipped' | 'failure', file = 'specs/01-a.spec.ts') =>
  `<testcase name="${name}" classname="${file}" time="1">${state === 'skipped' ? '<skipped/>' : state === 'failure' ? '<failure message="x">y</failure>' : ''}</testcase>`;
const xml = (...c: string[]) => `<testsuites><testsuite name="x">${c.join('')}</testsuite></testsuites>`;

test('parses passed, skipped and failed cases, including self-closing ones', () => {
  const cases = parseJunit(xml(case_('a', 'ok'), case_('b', 'skipped'), case_('c', 'failure'), '<testcase name="d" classname="e"/>'));
  expect(cases.map((c) => c.state)).toEqual(['passed', 'skipped', 'failed', 'passed']);
});

test('the one listed skip is accepted', () => {
  const cases = parseJunit(xml(case_('ok one', 'ok'), case_('whole-box backup', 'skipped', 'specs/03d-backup.spec.ts')));
  expect(judge(cases, [LISTED], ['golden']).problems).toEqual([]);
});

test('any other skipped test fails', () => {
  const cases = parseJunit(xml(case_('whole-box backup', 'skipped', 'specs/03d-backup.spec.ts'), case_('Market', 'skipped')));
  expect(judge(cases, [LISTED], ['golden']).problems).toEqual([expect.stringMatching(/unexpected skipped test.*Market/)]);
});

test('a listed test that is missing or failed fails; one that passes is a note', () => {
  expect(judge(parseJunit(xml(case_('x', 'ok'))), [LISTED], ['golden']).problems).toEqual([expect.stringMatching(/missing/)]);
  expect(judge(parseJunit(xml(case_('whole-box backup', 'failure', 'specs/03d-backup.spec.ts'))), [LISTED], ['golden']).problems)
    .toEqual([expect.stringMatching(/ran and failed/)]);
  const passed = judge(parseJunit(xml(case_('whole-box backup', 'ok', 'specs/03d-backup.spec.ts'))), [LISTED], ['golden']);
  expect(passed.problems).toEqual([]);
  expect(passed.notes).toHaveLength(1);
});

test('a listed test of a project that did not run is not required', () => {
  expect(judge(parseJunit(xml(case_('x', 'ok'))), [LISTED], ['spatial']).problems).toEqual([]);
});
