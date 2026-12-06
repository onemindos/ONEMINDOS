// SPDX-License-Identifier: Apache-2.0
// OneMCP (founder app list, 2026-12-06): the owner's console for the box's own MCP server (GET /v1/mcp/overview):
// where it listens, every tool it can serve with its scope, which tools each agent's scopes show it, a switch per tool,
// and the audit of agents' calls (GET /v1/mcp/calls, tool and outcome only). Switching a tool off is immediate (it only
// takes reach away); switching it back on only FILES mcp.tool.enable in Approvals. No agent can reach any of this.
// Outside MCP servers are not proxied (docs/leap/dev/MCP.md non-goal): outside tools come in as an approved app install.
import { useState } from 'react';
import { Link } from 'react-router';
import { OneMindError, type components } from '@onemind/sdk';
import { Button, Card, StatusPill } from '@onemind/ui';
import { useGateway } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { Load } from './parts';
import { asApiError } from './records';

type Overview = components['schemas']['McpOverview'];
type McpTool = components['schemas']['McpTool'];
type McpCall = components['schemas']['McpCall'];

const SOURCE_WORDS: Record<string, string> = { core: 'OneMind', builtin: 'Built-in app', records: 'Built-in app records', app: 'Installed app' };
const OUTCOME_TONE: Record<string, 'ok' | 'warn' | 'bad' | 'neutral'> = { ok: 'ok', refused: 'warn', denied: 'bad', error: 'bad' };

export function OneMCP() {
  const { token, person, mock } = useSignedIn();
  if (mock) return <p className="om-note">OneMCP reads a real box. Sign in to one to manage its MCP server.</p>;
  return <LiveMcp key={person} token={token} />;
}

function LiveMcp({ token }: { token: string }) {
  const sdk = useGateway(token);
  const overview = usePoll(async () => (await sdk.call<Overview>({ method: 'GET', path: '/v1/mcp/overview' }).catch((e) => { throw asApiError(e); })), 30_000);
  const [agent, setAgent] = useState('');
  const calls = usePoll(async () => (await sdk.call<McpCall[]>({ method: 'GET', path: `/v1/mcp/calls?limit=50${agent ? `&agent=${encodeURIComponent(agent)}` : ''}` }).catch((e) => { throw asApiError(e); })), 15_000);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [filed, setFiled] = useState<{ id: string; tool: string }>();
  const [shown, setShown] = useState<string>();

  const switchOff = async (t: McpTool) => {
    if (busy) return;
    setBusy(true); setError(''); setFiled(undefined);
    try { await sdk.call<unknown>({ method: 'POST', path: `/v1/mcp/tools/${encodeURIComponent(t.name)}/disable` }); await overview.reload(); }
    catch (e) { setError(e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };
  const askOn = async (t: McpTool) => {
    if (busy) return;
    setBusy(true); setError(''); setFiled(undefined);
    try {
      const a = await sdk.call<{ id?: string }>({ method: 'POST', path: `/v1/mcp/tools/${encodeURIComponent(t.name)}/enable`, headers: { 'Idempotency-Key': uuidv4() } });
      if (typeof a.id === 'string') setFiled({ id: a.id, tool: t.name });
    } catch (e) { setError(e instanceof OneMindError && e.status === 409 ? e.message : e instanceof Error ? e.message : String(e)); }
    finally { setBusy(false); }
  };

  return <section aria-label="OneMCP" className="dash-stack">
    <Load res={overview} what="Loading the MCP server">{(o) => <>
      <Card title="This box's MCP server">
        <dl className="om-facts">
          <div><dt>Address</dt><dd>{o.server.endpoint} on this box</dd></div>
          <div><dt>Ways in</dt><dd>{o.server.transports.join(' · ')}</dd></div>
          <div><dt>Protocol</dt><dd>{o.server.protocol_versions.join(', ')}</dd></div>
          <div><dt>Agents</dt><dd>{o.kill_switch === true ? 'Stopped: every agent is refused' : o.kill_switch === false ? 'Allowed' : 'Unknown'} · <Link to="/agents">Agents and the stop switch</Link></dd></div>
        </dl>
        <p className="om-note">Connect Claude Code, Claude Desktop or Hermes with <code>onemind mcp config claude-code</code> (or <code>claude-desktop</code>, <code>hermes</code>): the agent gets its own token, reads, and asks. It can never approve. Outside tools come in as an app you install from the Market, which you approve like any install; the box does not pass agents through to outside MCP servers.</p>
      </Card>
      <Card title="Tools">
        <ul aria-label="MCP tools">{o.tools.map((t) => <li key={t.name}>
          <strong>{t.title}</strong> <code>{t.name}</code> · {SOURCE_WORDS[t.source] ?? t.source}{t.app_id ? ` (${t.app_id})` : ''} · {t.effect === 'read' ? 'reads' : 'asks for a change'} · needs <code>{t.scope}</code>{' '}
          <StatusPill tone={!t.enabled ? 'bad' : t.available ? 'ok' : 'neutral'} label={!t.enabled ? 'off' : t.available ? 'on' : 'its app is off'} />{' '}
          {t.enabled
            ? <Button size="sm" variant="ghost" disabled={busy} onClick={() => void switchOff(t)}>Switch off</Button>
            : <Button size="sm" variant="secondary" disabled={busy} onClick={() => void askOn(t)}>Ask to switch on</Button>}
        </li>)}</ul>
        <p className="om-note">Switching a tool off takes it away from every agent at once. Switching it back on gives agents more, so it waits in Approvals.</p>
        {filed && <p role="status">Switching {filed.tool} on: waiting for an owner. <Link to={href.approval(filed.id)}>Open it in Approvals</Link></p>}
        {error && <p role="alert" className="om-note om-tone-bad">{error}</p>}
      </Card>
      <Card title="Agents and what they see">
        {o.agents.length === 0 ? <p>No agent has a credential for this box yet.</p> : <ul aria-label="MCP agents">{o.agents.map((a) => <li key={a.id}>
          <strong>{a.id}</strong> · {a.source === 'file' ? 'set up on the box' : `token${a.names.length > 1 ? 's' : ''}: ${a.names.join(', ')}`} · sees {a.tools.length} tool{a.tools.length === 1 ? '' : 's'}
          {a.last_used_at && <> · last used {new Date(a.last_used_at).toLocaleString()}</>}{' '}
          <Button size="sm" variant="ghost" aria-expanded={shown === a.id} onClick={() => setShown(shown === a.id ? undefined : a.id)}>{shown === a.id ? 'Hide' : 'Show tools and scopes'}</Button>
          {shown === a.id && <dl className="om-facts">
            <div><dt>Tools</dt><dd>{a.tools.join(', ') || 'none'}</dd></div>
            <div><dt>Scopes</dt><dd>{a.scopes.join(', ')}</dd></div>
          </dl>}
        </li>)}</ul>}
      </Card>
    </>}</Load>
    <Card title="Agents' calls">
      <p>
        <label htmlFor="mcp-agent">Agent</label>{' '}
        <input id="mcp-agent" className="om-input" value={agent} onChange={(e) => setAgent(e.target.value.trim())} placeholder="every agent" autoComplete="off" />
      </p>
      <Load res={calls} what="Loading the call log">{(rows) => rows.length === 0 ? <p>No calls yet.</p> : <ul aria-label="MCP calls">{rows.map((c, i) => <li key={`${c.seq ?? i}`}>
        {c.ts ? new Date(c.ts).toLocaleString() : ''} · {c.agent ?? 'owner'} · {c.event === 'mcp.call' ? <code>{c.tool ?? '?'}</code> : c.event === 'authz.denied' ? `refused at the door${c.tool ? `: ${c.tool}` : ''}` : `${c.event === 'mcp.tool.disabled' ? 'switched off' : 'switched on'}: ${c.tool ?? ''}`}
        {c.outcome && <> <StatusPill tone={OUTCOME_TONE[c.outcome] ?? 'neutral'} label={c.outcome} /></>}
      </li>)}</ul>}</Load>
      <p className="om-note">Only the tool and the outcome are kept, never what an agent sent or got back. The full record is in the audit log.</p>
    </Card>
  </section>;
}
