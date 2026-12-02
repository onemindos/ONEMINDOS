// SPDX-License-Identifier: Apache-2.0
// The picture of a link graph (Cytoscape.js, MIT, bundled by npm so it works offline). It only decorates the
// list beside it: every node is reachable from that list with the keyboard and a screen reader.
import { useEffect, useRef } from 'react';
import type { Graph } from './graphData';

export function GraphCanvas({ graph, focus, onOpen }: { graph: Graph; focus: string; onOpen: (nodeId: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const open = useRef(onOpen);
  open.current = onOpen;
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    let stop = () => {};
    let gone = false;
    void import('cytoscape').then(({ default: cytoscape }) => {
      if (gone) return;
      const css = getComputedStyle(el);
      const color = (name: string, fallback: string) => css.getPropertyValue(name).trim() || fallback;
      const text = color('--om-color-text', '#222'), accent = color('--om-color-accent', '#4a3fb0'), line = color('--om-color-border', '#999');
      try {
        const cy = cytoscape({
          container: el,
          elements: [
            ...graph.nodes.map((n) => ({ data: { id: n.id, label: n.title || 'Untitled', own: n.id === focus ? 1 : 0, open: n.link ? 1 : 0 } })),
            ...graph.edges.map((e, i) => ({ data: { id: `e${i}`, source: e.source, target: e.target, label: e.rel } })),
          ],
          layout: { name: 'cose', animate: false },
          userZoomingEnabled: true,
          style: [
            { selector: 'node', style: { label: 'data(label)', color: text, 'font-size': 11, 'background-color': line, 'text-valign': 'bottom', 'text-margin-y': 4 } },
            { selector: 'node[open = 1]', style: { 'background-color': accent } },
            { selector: 'node[own = 1]', style: { width: 34, height: 34, 'border-width': 3, 'border-color': text } },
            { selector: 'edge', style: { width: 1.5, 'line-color': line, 'curve-style': 'bezier' } },
          ],
        });
        cy.on('tap', 'node', (ev) => open.current(String(ev.target.id())));
        stop = () => cy.destroy();
      } catch { /* no canvas (a test, an old webview): the list beside it still shows everything */ }
    }).catch(() => {});
    return () => { gone = true; stop(); };
  }, [graph, focus]);
  return <div ref={box} className="graph-canvas" aria-hidden="true" />;
}
