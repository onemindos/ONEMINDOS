// SPDX-License-Identifier: Apache-2.0
import { useLayoutEffect, useMemo, useRef, type MouseEvent } from 'react';
import { HtmlRenderer, Parser } from 'commonmark';
import { taskOn } from './writing';

const parser = new Parser();
const renderer = new HtmlRenderer({ safe: true });
const placed = new HtmlRenderer({ safe: true, sourcepos: true });

function renderNote(source: string, tasks?: 'open' | 'fixed') {
  const root = parser.parse(source);
  const walker = root.walker();
  let event;
  while ((event = walker.next())) {
    const { node, entering } = event;
    if (entering && node.type === 'heading') node.level = Math.min(node.level + 2, 6);
    if (entering || (node.type !== 'link' && node.type !== 'image')) continue;
    // Keep image descriptions as text. Opening a note must never load a remote image.
    if (node.type === 'link' && node.destination) {
      try {
        const target = new URL(node.destination, window.location.href);
        if (target.protocol === 'http:' || target.protocol === 'https:' || target.protocol === 'mailto:') {
          node.destination = target.href;
          continue;
        }
      } catch { /* A malformed link is displayed as text. */ }
    }
    while (node.firstChild) node.insertBefore(node.firstChild);
    node.unlink();
  }
  // CommonMark's safe renderer suppresses raw HTML and escapes text/attributes.
  if (!tasks) return renderer.render(root);
  // CommonMark has no checklists. `<li` in this output is always the renderer's own, never the note's text,
  // so the box goes where an item starts with [ ] or [x] and the source line says the same.
  const lines = source.split(/\r\n|\n|\r/);
  return placed.render(root).replace(/<li data-sourcepos="(\d+):[^"]*">(\n<p[^>]*>)?\[[ xX]\] ([^\n]*)/g, (whole, line: string, open: string | undefined, rest: string) => {
    const on = taskOn(lines[Number(line) - 1] ?? '');
    if (on === undefined) return whole;
    const name = rest.replace(/<[^>]*>/g, '').trim() || 'Item';
    return `<li class="notes-task">${open ?? ''}<input type="checkbox" data-line="${line}" aria-label="${name}"${on ? ' checked' : ''}${tasks === 'fixed' ? ' disabled' : ''}> ${rest}`;
  });
}

export function Markdown({ source }: { source: string }) {
  const html = useMemo(() => renderNote(source), [source]);
  return <div className="notes-markdown" dangerouslySetInnerHTML={{ __html: html }} />;
}

/** A note as it reads, with its checklists. `onTick` gets the line of the text a box stands on. */
export function NoteMarkdown({ source, onTick }: { source: string; onTick?: (line: number) => void }) {
  const fixed = !onTick;
  const html = useMemo(() => renderNote(source, fixed ? 'fixed' : 'open'), [source, fixed]);
  const root = useRef<HTMLDivElement>(null);
  const ticked = useRef<string | undefined>(undefined);
  // A tick draws the text again; the box that was pressed keeps the focus.
  useLayoutEffect(() => {
    if (ticked.current) root.current?.querySelector<HTMLElement>(`[data-line="${ticked.current}"]`)?.focus();
    ticked.current = undefined;
  }, [html]);
  const click = (e: MouseEvent) => {
    const box = e.target;
    if (!onTick || !(box instanceof HTMLInputElement) || !box.dataset.line) return;
    e.preventDefault(); // The text decides what is ticked, not the box.
    ticked.current = box.dataset.line;
    onTick(Number(box.dataset.line));
  };
  return <div ref={root} className="notes-markdown" onClick={click} dangerouslySetInnerHTML={{ __html: html }} />;
}
