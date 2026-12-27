// SPDX-License-Identifier: Apache-2.0
// What the writing bar does to the text: plain Markdown in, plain Markdown out.

/** Replace `from`..`to` with `insert`, then select `start`..`end`. */
export interface Change { from: number; to: number; insert: string; start: number; end: number }
export type Mark = 'heading' | 'bold' | 'italic' | 'bullets' | 'numbers' | 'checks' | 'quote' | 'link';

const TASK = /^((?:\s|>)*(?:[-+*]|\d+[.)])\s+)\[([ xX])\](?=\s)/;
/** Whether the checklist item on this line is ticked; undefined when the line is no checklist item. */
export function taskOn(line: string): boolean | undefined {
  const found = TASK.exec(line);
  return found ? found[2] !== ' ' : undefined;
}

/** The text with the checklist item on this line (counted from 1) ticked, or no longer ticked. */
export function tick(text: string, line: number): string {
  const parts = text.split(/(\r\n|\n|\r)/); // Every second part is a line end, kept as it is.
  const at = (line - 1) * 2;
  const on = taskOn(parts[at] ?? '');
  if (on === undefined) return text;
  parts[at] = parts[at]!.replace(TASK, `$1[${on ? ' ' : 'x'}]`);
  return parts.join('');
}

const LISTED = /^(\s*)(?:[-+*]\s+\[[ xX]\]\s+|[-+*]\s+|\d+[.)]\s+)/;
const LINE: Record<'heading' | 'bullets' | 'numbers' | 'checks' | 'quote', { has: RegExp; clear: RegExp; add: (n: number) => string }> = {
  heading: { has: /^#{1,6}\s+/, clear: /^#{1,6}\s+/, add: () => '## ' },
  quote: { has: /^>\s?/, clear: /^>\s?/, add: () => '> ' },
  bullets: { has: /^\s*[-+*]\s+(?!\[[ xX]\]\s)/, clear: LISTED, add: () => '- ' },
  numbers: { has: /^\s*\d+[.)]\s+/, clear: LISTED, add: (n) => `${n}. ` },
  checks: { has: /^\s*[-+*]\s+\[[ xX]\]\s+/, clear: LISTED, add: () => '- [ ] ' },
};

/** Put a mark on the selected text or lines; the same mark again takes it off. */
export function mark(text: string, start: number, end: number, kind: Mark): Change {
  const chosen = text.slice(start, end);
  if (kind === 'link') {
    const name = chosen || 'link';
    const address = start + name.length + 3;
    return { from: start, to: end, insert: `[${name}](https://)`, start: address, end: address + 'https://'.length };
  }
  if (kind === 'bold' || kind === 'italic') {
    const sign = kind === 'bold' ? '**' : '_';
    const n = sign.length;
    if (text.slice(start - n, start) === sign && text.slice(end, end + n) === sign && start >= n) {
      return { from: start - n, to: end + n, insert: chosen, start: start - n, end: end - n };
    }
    return { from: start, to: end, insert: sign + chosen + sign, start: start + n, end: end + n };
  }
  const { has, clear, add } = LINE[kind];
  const from = text.lastIndexOf('\n', start - 1) + 1;
  const stop = text.indexOf('\n', end);
  const to = stop < 0 ? text.length : stop;
  const lines = text.slice(from, to).split('\n');
  const written = lines.filter((line) => line.trim());
  const off = written.length > 0 && written.every((line) => has.test(line));
  let n = 0;
  const insert = lines.map((line) => {
    if (!line.trim() && lines.length > 1) return line;
    const indent = kind === 'heading' || kind === 'quote' ? '' : /^\s*/.exec(line)![0];
    const bare = line.replace(clear, '').slice(clear.test(line) ? 0 : indent.length);
    return off ? indent + bare : indent + add(++n) + bare;
  }).join('\n');
  // One line: the cursor goes to its end, ready to write on. Several: they stay chosen.
  return { from, to, insert, start: lines.length > 1 ? from : from + insert.length, end: from + insert.length };
}

/** Enter in a list starts the next item; Enter on an empty item ends the list. */
export function nextItem(text: string, at: number): Change | undefined {
  const from = text.lastIndexOf('\n', at - 1) + 1;
  const line = text.slice(from, at);
  const found = /^(\s*)(?:([-+*])(\s+)(\[[ xX]\]\s+)?|(\d+)([.)])(\s+))/.exec(line);
  if (!found) return undefined;
  if (found[0] === line) return { from, to: at, insert: '', start: from, end: from };
  const [, indent = '', bullet, gap = ' ', box, number, sign, after] = found;
  const insert = `\n${indent}${bullet ? `${bullet}${gap}${box ? '[ ] ' : ''}` : `${Number(number) + 1}${sign}${after}`}`;
  return { from: at, to: at, insert, start: at + insert.length, end: at + insert.length };
}

/** A line as words: without the marks for headings, lists, checklists, quotes, links and emphasis. */
export function plainLine(line: string): string {
  return line.replace(/^(?:\s|>)*(?:#{1,6}\s+|(?:[-+*]|\d+[.)])\s+(?:\[[ xX]\](?:\s+|$))?)?/, '')
    .replace(/^[-*_=\s]+$/, '')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/[*~`]+|(?<![\p{L}\p{N}])_+|_+(?![\p{L}\p{N}])/gu, '')
    .trim();
}

export function countWords(text: string): number {
  return text.match(/[\p{L}\p{N}]+(?:['’-][\p{L}\p{N}]+)*/gu)?.length ?? 0;
}
