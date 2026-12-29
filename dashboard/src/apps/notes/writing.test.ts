// SPDX-License-Identifier: Apache-2.0
import { countWords, mark, nextItem, plainLine, taskOn, tick, type Change } from './writing';

const done = (text: string, { from, to, insert, start, end }: Change) => {
  const after = text.slice(0, from) + insert + text.slice(to);
  return `${after.slice(0, start)}[${after.slice(start, end)}]${after.slice(end)}`; // What is chosen stands in brackets.
};
/** Press a button of the writing bar; the text between the two bars is chosen. */
const press = (kind: Parameters<typeof mark>[3], marked: string) => {
  const [before = '', chosen = '', after = ''] = marked.split('|');
  const text = before + chosen + after;
  return done(text, mark(text, before.length, before.length + chosen.length, kind));
};

it.each([
  ['bold', 'a |word| b', 'a **[word]** b'],
  ['bold', 'a **|word|** b', 'a [word] b'],
  ['bold', '||', '**[]**'],
  ['italic', 'a |word| b', 'a _[word]_ b'],
  ['link', 'see |the plan|', 'see [the plan]([https://])'],
  ['link', '||', '[link]([https://])'],
  ['heading', 'Pl||an', '## Plan[]'],
  ['heading', '## Pl||an', 'Plan[]'],
  ['bullets', '||', '- []'],
  ['bullets', '|one\n\ntwo|', '[- one\n\n- two]'],
  ['numbers', '|one\ntwo|', '[1. one\n2. two]'],
  ['numbers', '|- one\n- two|', '[1. one\n2. two]'],
  ['checks', '- mi||lk', '- [ ] milk[]'],
  ['checks', '- [x] mi||lk', 'milk[]'],
  ['bullets', '- [ ] mi||lk', '- milk[]'],
  ['checks', '  mi||lk', '  - [ ] milk[]'],
  ['quote', '|one\ntwo|', '[> one\n> two]'],
] as const)('puts the mark for %s on %j', (kind, before, after) => expect(press(kind, before)).toBe(after));

it.each([
  ['- milk', '- milk\n- []'],
  ['- [x] milk', '- [x] milk\n- [ ] []'],
  ['  9. nine', '  9. nine\n  10. []'],
  ['one\n- ', 'one\n[]'],
  ['- [ ] ', '[]'],
])('goes on with the list after %j', (text, after) => expect(done(text, nextItem(text, text.length)!)).toBe(after));

it('leaves Enter alone outside a list', () => {
  expect(nextItem('plain', 5)).toBeUndefined();
  expect(nextItem('- milk\nplain', 12)).toBeUndefined();
});

it('ticks only the line that was pressed and keeps every other character, line ends included', () => {
  const text = '# List\r\n- [ ] milk\r\n  1. [X] eggs\n> - [ ] tea\n[ ] no item';
  expect(tick(text, 2)).toBe('# List\r\n- [x] milk\r\n  1. [X] eggs\n> - [ ] tea\n[ ] no item');
  expect(tick(text, 3)).toBe('# List\r\n- [ ] milk\r\n  1. [ ] eggs\n> - [ ] tea\n[ ] no item');
  expect(tick(tick(text, 4), 4)).toBe(text);
  expect(tick(text, 5)).toBe(text);
  expect(tick(text, 99)).toBe(text);
});

it('knows a checklist item from other lines', () => {
  expect([taskOn('- [ ] milk'), taskOn('* [x] milk'), taskOn('- milk'), taskOn('- [ ]milk'), taskOn('[x] milk')]).toEqual([false, true, undefined, undefined, undefined]);
});

it('shows a line as words in the list', () => {
  expect(['- [x] buy milk', '## The **plan**', '> 2. see [this](https://example.org)', '---', 'snake_case and _so_'].map(plainLine))
    .toEqual(['buy milk', 'The plan', 'see this', '', 'snake_case and so']);
  expect(countWords("Don't stop: 3 well-known words")).toBe(5);
});
