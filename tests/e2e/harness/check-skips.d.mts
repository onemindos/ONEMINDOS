// SPDX-License-Identifier: Apache-2.0
export interface JunitCase { name: string; classname: string; state: 'passed' | 'skipped' | 'failed' }
export interface ExpectedSkip { project: string; file: string; title: string; reason: string }
export function parseJunit(xml: string): JunitCase[];
export function judge(cases: JunitCase[], expected: ExpectedSkip[], projectsRun: string[]): { problems: string[]; notes: string[] };
