// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import type { components, LegacyBriefing } from '@onemind/sdk';
import { Link } from 'react-router';
import { StatusPill } from '@onemind/ui';
import type { HubFreshness } from '../../data/hub';
import { formatDate } from '../../i18n';
import { useGateway } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { useShell } from '../../shell/Shell';
import { readAgentRuns } from '../legacy/agentRuns';

const HUB_LABELS: Record<HubFreshness, string> = {
  live: 'Hub data current', stale: 'Hub data is stale', offline: 'Hub data overdue', unknown: 'Waiting for hub data',
};

export function HubDataStatus({ freshness }: { freshness: HubFreshness }) {
  return <StatusPill tone={freshness === 'live' ? 'ok' : freshness === 'unknown' ? 'neutral' : 'warn'} label={HUB_LABELS[freshness]} />;
}

function ReportTime({ value, label }: { value?: string | null; label: string }) {
  const date = value ? formatDate(value, { dateStyle: 'medium', timeStyle: 'short' }) : '';
  return date && <> · {label} <time dateTime={value ?? undefined}>{date}</time></>;
}

export function BriefingDetails({ report, refreshFailed }: { report?: LegacyBriefing; refreshFailed: boolean }) {
  if (!report) return refreshFailed ? <p className="om-hint">Briefing unavailable.</p> : null;
  return <>
    <p className="om-hint">
      {report.worded_by === 'legacy' ? 'Worded by Legacy' : 'From hub records'}
      <ReportTime value={report.generated_at} label="Generated" />
      {refreshFailed && ' · Last successful briefing'}
    </p>
    {report.sections?.length > 0 && <details>
      <summary>Briefing sources</summary>
      <ul>
        {report.sections.map(section => <li key={section.id}>
          <strong>{section.title} · {section.source}</strong>
          <ul>{section.lines.map((line, index) => <li key={index}>
            {line.text}<ReportTime value={line.as_of} label="Reported" />
          </li>)}</ul>
        </li>)}
      </ul>
    </details>}
  </>;
}

export function AgentWork({ agents }: { agents: components['schemas']['AgentView'][] }) {
  const { role } = useShell();
  const { person } = useSignedIn();
  if (role !== 'owner') return <p className="om-hint">Run history is available to the hub owner.</p>;
  return <OwnerAgentWork key={person} agents={agents} />;
}

function OwnerAgentWork({ agents }: { agents: components['schemas']['AgentView'][] }) {
  const [selected, select] = useState('legacy');
  const names = [...new Set(['legacy', ...agents.map(agent => agent.id.replace(/^agent:/, ''))])];
  const agent = names.includes(selected) ? selected : 'legacy';
  return <>
    <label>Run history for{' '}
      <select className="om-overview-agent-select" value={agent} onChange={event => select(event.target.value)}>
        {names.map(name => <option key={name} value={name}>{name}</option>)}
      </select>
    </label>
    <RunningEntries key={agent} agent={agent} />
  </>;
}

function RunningEntries({ agent }: { agent: string }) {
  const client = useGateway(useSignedIn().token);
  const { data, error, loading } = usePoll(() => readAgentRuns(client, agent), 30_000);
  if (error?.status === 403) return <p role="status">Run history is unavailable for this account.</p>;
  if (error || data?.state === 'unavailable') return <p role="status">The agent run ledger is unavailable right now.</p>;
  if (data?.state === 'off') return <p role="status">The hub has no message bus to record agent runs.</p>;
  if (loading || !data) return <p role="status">Reading the agent run ledger…</p>;
  const running = data.runs.filter(run => run.state === 'running');
  if (!running.length) return <p className="om-hint">No running entries in the ledger.</p>;
  return <>
    <p className="om-hint">{running.length} {running.length === 1 ? 'run' : 'runs'} recorded as running.</p>
    <ul className="om-overview-rows">
      {running.map(run => <li key={run.run_id}>
        <span>Running<ReportTime value={run.started_at} label="Started" /></span>
      </li>)}
    </ul>
  </>;
}

const AUDIT_LABELS = new Map([
  ['geo.site_created', 'Site created'],
  ['geo.asset_positioned', 'Asset placed on map'],
]);

export function AuditFeedEntry({ entry, sites }: { entry: components['schemas']['AuditRecord']; sites: components['schemas']['GeoSite'][] }) {
  const event = entry.event.replace(/[._]+/g, ' ');
  const label = AUDIT_LABELS.get(entry.event) ?? event.charAt(0).toUpperCase() + event.slice(1);
  const place = sites.find(site => site.id === entry.data?.site_id);
  return <li>
    <time dateTime={entry.ts}>{formatDate(entry.ts, { hour: 'numeric', minute: '2-digit' })}</time>
    <Link to={`/activity?entry=${entry.seq}`}>{label}</Link>
    {place && <span>{place.name}</span>}
  </li>;
}
