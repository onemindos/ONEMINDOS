// SPDX-License-Identifier: Apache-2.0
// Links: how one item relates to the others on this hub, from GET /v1/graph. The gateway drops every item
// this person may not see before answering, so nothing here decides who may see what. The list is the real
// interface (keyboard and screen reader); the picture on top is decoration. Tap or press Enter to open an item.
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { OneMind } from '@onemind/sdk';
import { ApiError } from '../api/types';
import { Card, EmptyState, PageHeader } from '@onemind/ui';
import { useSignedIn } from '../session';
import { searchHitPath } from '../shell/ask/hubSearch';
import { GraphCanvas } from './GraphCanvas';
import { loadGraph, relWords, type Graph as GraphData } from './graphData';

function why(e: unknown): string {
  if (e instanceof ApiError) {
    if (e.status === 404) return 'This hub cannot draw links yet, or that item no longer exists.';
    if (e.status === 503) return 'The search index is not ready yet. Try again in a minute.';
    if (e.status === 403) return 'You are not allowed to see links on this hub.';
    if (e.status === 422) return 'That item was not understood.';
    return e.message;
  }
  return e instanceof Error ? e.message : String(e);
}

export function Graph() {
  const { token, person, mock } = useSignedIn();
  if (mock) return <><PageHeader title="Links" lede="How your items relate." /><EmptyState icon="search" title="Links need a real hub">Demo mode has nothing to link. Connect to your hub to see how your items relate.</EmptyState></>;
  return <LiveGraph key={person} token={token} />;
}

function LiveGraph({ token }: { token: string }) {
  const sdk = useMemo(() => new OneMind({ baseUrl: window.location.origin, token, retries: 1 }), [token]);
  const [params] = useSearchParams();
  const item = params.get('item') ?? '';
  const navigate = useNavigate();
  const [graph, setGraph] = useState<GraphData>();
  const [error, setError] = useState('');
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    setGraph(undefined); setError('');
    if (!item) return;
    let current = true;
    loadGraph(sdk, item).then((g) => { if (current) setGraph(g); }, (e) => { if (current) setError(why(e)); });
    return () => { current = false; };
  }, [sdk, item]);
  const byId = useMemo(() => new Map((graph?.nodes ?? []).map((n) => [n.id, n])), [graph]);
  const rows = useMemo(() => (graph?.nodes ?? []).map((n) => ({
    node: n,
    to: n.link ? searchHitPath(n.link) : undefined,
    relations: (graph?.edges ?? []).flatMap((e) => e.source === n.id ? [`${relWords(e.rel)} ${byId.get(e.target)?.title || 'Untitled'}`]
      : e.target === n.id ? [`${byId.get(e.source)?.title || 'Untitled'} ${relWords(e.rel)} this`] : []),
  })), [graph, byId]);
  const arrows = (e: KeyboardEvent<HTMLUListElement>) => {
    if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    const stops = [...(list.current?.querySelectorAll<HTMLElement>('a, button') ?? [])];
    const at = stops.indexOf(document.activeElement as HTMLElement);
    const next = stops[Math.max(0, Math.min(stops.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1)))];
    if (next) { e.preventDefault(); next.focus(); }
  };
  const openNode = (id: string) => { const to = byId.get(id)?.link ? searchHitPath(byId.get(id)!.link!) : undefined; if (to) navigate(to); };
  return <div className="dash-stack">
    <PageHeader title="Links" lede="The items this one is connected to, from your own box. Items you are not allowed to see are never shown." />
    {!item && <EmptyState icon="search" title="Pick an item first">Search for something, then choose Show links on a result.</EmptyState>}
    {error && <p className="om-note om-tone-bad" role="alert">{error}</p>}
    {item && !graph && !error && <p role="status">Loading links…</p>}
    {graph && graph.nodes.length <= 1 && <EmptyState icon="search" title="Nothing is linked to this yet">Links appear when items share a place, a device or a tag.</EmptyState>}
    {graph && graph.nodes.length > 1 && <>
      <p role="status">{graph.nodes.length} {graph.nodes.length === 1 ? 'item' : 'items'}, {graph.edges.length} {graph.edges.length === 1 ? 'link' : 'links'}{graph.truncated ? '. Showing the closest ones only.' : '.'}</p>
      <Card title="Picture" as="section"><GraphCanvas graph={graph} focus={byId.has(item) ? item : ''} onOpen={openNode} /></Card>
      <Card title="Linked items" as="section">
        <ul ref={list} aria-label="Linked items" onKeyDown={arrows}>{rows.map(({ node, to, relations }) => <li key={node.id}>
          {to ? <Link to={to}>{node.title || 'Untitled'}</Link> : <strong>{node.title || 'Untitled'}</strong>} <span>({node.type})</span>
          {relations.length > 0 && <ul>{relations.map((r) => <li key={r}>{r}</li>)}</ul>}
        </li>)}</ul>
      </Card>
    </>}
  </div>;
}
