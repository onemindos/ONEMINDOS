// SPDX-License-Identifier: Apache-2.0
// GET /v1/graph (the relation graph of one item, core search index). The route is not in the committed
// spec until the graph route lands, so the answer is checked here, never trusted as a type.
import type { OneMind } from '@onemind/sdk';
import { asApiError } from './records';

export type GraphNode = { id: string; kind: string; type: string; title: string; link: string | null };
export type GraphEdge = { source: string; target: string; rel: string };
export type Graph = { nodes: GraphNode[]; edges: GraphEdge[]; truncated: boolean };

export const GRAPH_LIMIT = 300;
export const GRAPH_ITEM = /^[a-z][a-z0-9_.-]{0,62}:[^\s]{1,200}$/;

const text = (v: unknown) => typeof v === 'string' ? v : undefined;

export async function loadGraph(sdk: OneMind, item: string): Promise<Graph> {
  if (!GRAPH_ITEM.test(item)) throw new Error('That is not an item this hub can draw links for.');
  let body: unknown;
  try {
    body = await sdk.call<unknown>({ method: 'GET', path: `/v1/graph?item=${encodeURIComponent(item)}&depth=1&limit=${GRAPH_LIMIT}` });
  } catch (e) { throw asApiError(e); }
  const b = body as { nodes?: unknown; edges?: unknown; truncated?: unknown } | null;
  if (!b || !Array.isArray(b.nodes) || !Array.isArray(b.edges)) throw new Error('The hub returned an invalid link graph.');
  const nodes = b.nodes.flatMap((n: Record<string, unknown>): GraphNode[] => {
    const id = text(n?.id), title = text(n?.title);
    return id && title !== undefined ? [{ id, title, kind: text(n.kind) ?? 'item', type: text(n.type) ?? 'item', link: text(n.link) ?? null }] : [];
  }).slice(0, GRAPH_LIMIT);
  const known = new Set(nodes.map((n) => n.id));
  const edges = b.edges.flatMap((e: Record<string, unknown>): GraphEdge[] => {
    const source = text(e?.source), target = text(e?.target), rel = text(e?.rel);
    return source && target && rel && known.has(source) && known.has(target) ? [{ source, target, rel }] : [];
  });
  return { nodes, edges, truncated: b.truncated === true };
}

const VERB: Record<string, string> = { at: 'is at', on: 'is on', tag: 'is tagged', link: 'links to', in: 'is in', mentions: 'mentions' };
export const relWords = (rel: string) => VERB[rel] ?? rel;
