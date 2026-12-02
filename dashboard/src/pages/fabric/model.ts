// SPDX-License-Identifier: Apache-2.0
import type { OneMindEvent } from '@onemind/sdk';
import type { FabricSummary } from '@onemind/ui';

export const GROUPS = {
  node: 'Nodes',
  agent: 'AI agents',
  app: 'Apps and bridges',
  asset: 'Assets',
  actor: 'Other actors',
} as const;
type Group = keyof typeof GROUPS;

export interface Origin {
  key: string;
  label: string;
  group: Group;
  legacy: boolean;
}

export interface WireEvent {
  type: string;
  time?: string;
  subject?: string;
  actor?: string;
  origin?: Origin;
}

function text(value: unknown): string | undefined {
  return typeof value === 'string' && value.trim() ? value : undefined;
}

function origin(group: Group, id: string): Origin {
  const legacy = group === 'agent' && (id === 'legacy' || id === 'agent:legacy');
  const name = group === 'agent' ? id.replace(/^agent:/, '') : id;
  return { key: `${group}:${name}`, label: legacy ? 'Legacy' : name, group, legacy };
}

type Data = Record<string, unknown>;
function record(value: unknown): Data | undefined {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Data : undefined;
}

function originOf(event: OneMindEvent, source: Data | undefined): Origin | undefined {
  const actor = text(event.actor_id);
  const agent = text(event.subject?.agent_id);
  if (actor?.startsWith('agent:')) return origin('agent', actor);
  if (agent) return origin('agent', agent);
  const sourceId = text(source?.id);
  if (sourceId && source?.kind === 'node') return origin('node', sourceId);
  if (sourceId && (source?.kind === 'app' || source?.kind === 'bridge')) return origin('app', sourceId);
  if (sourceId && source?.kind === 'device') return origin('asset', sourceId);
  if (actor) return origin('actor', actor);
  const nodeId = text(event.subject?.node_id);
  if (event.type === 'node.status' && nodeId) return origin('node', nodeId);
}

function subjectOf(event: OneMindEvent, datapoint: Data | undefined): string | undefined {
  const nats = text(datapoint?.nats_subject);
  if (nats) return nats;
  const parts = Object.entries(event.subject ?? {})
    .filter(([key, value]) => (key.endsWith('_id') || key === 'field') && text(value))
    .map(([key, value]) => `${key}=${value}`);
  return parts.length ? parts.join(' · ') : undefined;
}

export function wireEvent(event: OneMindEvent): WireEvent | undefined {
  if (!text(event.type) || event.type.startsWith('stream.')) return;
  if (event.type === 'asset.value' && event.data?.snapshot === true) return;
  const asset = event.type === 'asset.value' ? record(event.data?.datapoint) : undefined;
  const datapoint = asset?.schema === 'onemind.datapoint/v1' ? asset : undefined;
  return {
    type: event.type === 'audit.appended' ? text(event.data?.event) ?? event.type : event.type,
    time: text(event.ts),
    subject: subjectOf(event, datapoint),
    actor: text(event.actor_id),
    origin: originOf(event, record(datapoint?.source)),
  };
}

export function connectedNodes(fabric: FabricSummary | undefined) {
  return fabric?.nodes.filter(node => node.state === 'online' && node.leaf_link === 'up') ?? [];
}

const MAX_ORIGINS = 12;

export function shownOrigins(rows: readonly WireEvent[], nodes: ReturnType<typeof connectedNodes>): Origin[] {
  const result = new Map<string, Origin>();
  for (const row of rows) {
    if (row.origin && !result.has(row.origin.key)) result.set(row.origin.key, row.origin);
  }
  for (const node of nodes) {
    const endpoint = origin('node', node.node_id);
    result.set(endpoint.key, { ...endpoint, label: node.hostname || node.node_id });
  }
  const groups = Object.keys(GROUPS);
  return [...result.values()]
    .sort((a, b) => Number(b.legacy) - Number(a.legacy))
    .slice(0, MAX_ORIGINS)
    .sort((a, b) => groups.indexOf(a.group) - groups.indexOf(b.group));
}
