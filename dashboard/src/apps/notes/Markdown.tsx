// SPDX-License-Identifier: Apache-2.0
import { useMemo } from 'react';
import { HtmlRenderer, Parser } from 'commonmark';

const parser = new Parser();
const renderer = new HtmlRenderer({ safe: true });

function renderNote(source: string) {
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
  return renderer.render(root);
}

export function Markdown({ source }: { source: string }) {
  const html = useMemo(() => renderNote(source), [source]);
  return <div className="notes-markdown" dangerouslySetInnerHTML={{ __html: html }} />;
}
