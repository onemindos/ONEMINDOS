// SPDX-License-Identifier: Apache-2.0
// Market 2.0 task 7 and Market 3.0 task 13 (D-026): bring any app. An owner pastes or uploads a Compose file, or
// names a Helm chart, and sees the plan before anything runs: what will run, its images, ports and storage, and the
// risks the box's checks and scan found. Planning installs nothing. The install is the ordinary app.install request,
// reviewed here and approved by a person in Approvals; an agent may ask, never approve.
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Button, PageHeader, StatusPill } from '@onemind/ui';
import type { DeployPlan } from '../../api/types';
import { errorText, useHub } from '../../data/hub';
import { useGateway } from '../../lib/gateway';
import { useSignedIn } from '../../session';
import { href } from '../../shell/routes';
import { useShell } from '../../shell/Shell';
import { AppRisk } from '../AppRisk';
import { StoreTabs } from '../Market';

type Source = 'compose' | 'helm';
const APP_ID = '[a-z]([-a-z0-9]{0,57}[a-z0-9])?';
const MAX_FILE = 256 * 1024;
const list = (ports: number[]) => (ports.length ? ports.join(', ') : 'none');

export function PlanView({ plan }: { plan: DeployPlan }) {
  const { workloads, services, storage } = plan.facts;
  const scan = plan.scan;
  const scanTone = scan?.result === 'pass' ? 'ok' : scan ? 'bad' : 'neutral';
  return <>
    <h2>{plan.verdict === 'ready' ? `${plan.name || plan.app_id} is ready to request` : 'Not ready'}</h2>
    <p>Source: {plan.source === 'compose' ? 'Compose file' : 'Helm chart'}.{plan.revision ? <> Revision {plan.revision}.</> : null}{' '}
      Scan: <StatusPill tone={scanTone} label={scan ? scan.result : 'not run'} /></p>
    {plan.refusals.length > 0 && <div role="alert"><p>Refused by the install sandbox rules:</p>
      <ul aria-label="Refusals">{plan.refusals.map((r, i) => <li key={i}>{r.rule}{r.service ? ` (${r.service})` : ''} {r.field}: {r.message}</li>)}</ul></div>}
    {plan.problems.length > 0 && <ul aria-label="Problems">{plan.problems.map((p) => <li key={p}>{p}</li>)}</ul>}
    {workloads.length > 0 && <section aria-label="What will run">
      <h3>What will run</h3>
      <table><thead><tr><th>Name</th><th>Kind</th><th>Image</th><th>Ports</th></tr></thead>
        <tbody>{workloads.map((w, i) => <tr key={i}><td>{w.name}{w.container && w.container !== w.name ? ` / ${w.container}` : ''}</td><td>{w.kind}</td><td><code>{w.image}</code></td><td>{list(w.ports)}</td></tr>)}</tbody></table>
    </section>}
    {(services.length > 0 || workloads.length > 0) && <section aria-label="Ports">
      <h3>Ports</h3>
      {services.length === 0 ? <p>No Service opens a port. Nothing outside the app can reach it.</p>
        : <ul>{services.map((s, i) => <li key={i}>{s.name}: {list(s.ports)} ({s.type}{s.type === 'ClusterIP' ? ', reached through the gateway only' : ''})</li>)}</ul>}
    </section>}
    {plan.verdict === 'ready' && <section aria-label="Storage">
      <h3>Storage</h3>
      {storage.length === 0 ? <p>No storage is claimed. The app keeps nothing across restarts.</p>
        : <ul>{storage.map((s, i) => <li key={i}>{s.name}: {s.size ?? 'size not stated'}</li>)}</ul>}
    </section>}
    {plan.scan?.checks && <p className="om-hint">Checks: {Object.entries(plan.scan.checks as Record<string, { result?: string }>).map(([k, v]) => `${k} ${v?.result ?? 'unknown'}`).join(', ')}.</p>}
    {plan.warnings.length > 0 && <><h3>Warnings</h3><ul aria-label="Warnings">{plan.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul></>}
    {plan.notes.map((n) => <p key={n} role="note">{n}</p>)}
  </>;
}

export function BringAnyApp() {
  const { api, canDecide, token, mock } = useSignedIn();
  const hub = useHub();
  const shell = useShell();
  const navigate = useNavigate();
  const sdk = useGateway(token);
  const notOwner = canDecide === 'no';
  const [source, setSource] = useState<Source>('compose');
  const [appId, setAppId] = useState('');
  const [name, setName] = useState('');
  const [compose, setCompose] = useState('');
  const [chart, setChart] = useState('');
  const [version, setVersion] = useState('');
  const [repo, setRepo] = useState('');
  const [plan, setPlan] = useState<DeployPlan>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const canPlan = source === 'compose' ? !!api.planCompose : !!api.planHelm;

  const load = async (file: File | undefined) => {
    if (!file) return;
    if (file.size > MAX_FILE) { setError(`That file is larger than ${MAX_FILE / 1024} KiB.`); return; }
    setError(undefined);
    setCompose(await file.text());
  };
  const check = async () => {
    if (notOwner || !canPlan) return;
    setBusy(true);
    setError(undefined);
    try {
      const base = { app_id: appId, ...(name ? { name } : {}) };
      setPlan(source === 'compose'
        ? await api.planCompose!({ ...base, compose })
        : await api.planHelm!({ ...base, chart: chart.trim(), version: version.trim(), ...(repo.trim() ? { repo: repo.trim() } : {}) }));
    } catch (e) {
      setPlan(undefined);
      setError(errorText(e).message);
    } finally {
      setBusy(false);
    }
  };
  const ready = plan?.verdict === 'ready' && plan.app_id && plan.action_type;
  // The same reviewed request as the Market's Install button: the exact plan is shown, then it waits in Approvals.
  const request = () => {
    if (!plan || !ready) return;
    void shell.requestApp(plan.action_type!, plan.app_id!).then((id) => id && navigate(href.approval(id)));
  };
  const askBlocked = hub.canRequest === 'no' ? 'Your account can look but not request installs. Ask the owner.' : undefined;

  return <>
    <PageHeader title="Bring any app" lede="Paste or upload a Compose file, or name a Helm chart. The box checks and scans it and shows you the plan. Nothing runs until an owner approves the install." />
    <StoreTabs current="bring" />
    {notOwner && <p role="note">Only an owner can plan an app. This account is not an owner, so the form cannot be sent.</p>}
    <form onSubmit={(e) => { e.preventDefault(); void check(); }}>
      <fieldset>
        <legend>Where the app comes from</legend>
        <label><input type="radio" name="source" checked={source === 'compose'} onChange={() => { setSource('compose'); setPlan(undefined); }} /> Compose file</label>{' '}
        <label><input type="radio" name="source" checked={source === 'helm'} onChange={() => { setSource('helm'); setPlan(undefined); }} /> Helm chart</label>
      </fieldset>
      <p><label>App id<input required pattern={APP_ID} maxLength={59} value={appId} onChange={(e) => setAppId(e.target.value)} /></label></p>
      <p><label>Display name (optional)<input maxLength={80} value={name} onChange={(e) => setName(e.target.value)} /></label></p>
      {source === 'compose' ? <>
        <p><label>Compose file<textarea required rows={12} maxLength={MAX_FILE} value={compose} onChange={(e) => setCompose(e.target.value)} /></label></p>
        <p><label>Or upload a file<input type="file" accept=".yml,.yaml,text/yaml,text/plain" onChange={(e) => void load(e.target.files?.[0])} /></label></p>
      </> : <>
        <p><label>Chart<input required maxLength={300} value={chart} onChange={(e) => setChart(e.target.value)} /></label><small>A chart name in the repository, or an oci:// reference.</small></p>
        <p><label>Version<input required minLength={5} maxLength={80} value={version} onChange={(e) => setVersion(e.target.value)} /></label><small>One exact version, never a range.</small></p>
        <p><label>Repository (https)<input type="url" pattern="https://.+" maxLength={300} value={repo} onChange={(e) => setRepo(e.target.value)} /></label></p>
      </>}
      <Button type="submit" disabled={busy || notOwner || !canPlan}>Check and plan</Button>
    </form>
    <p className="om-hint">Checking pins every image to the exact version the box finds, applies the install rules and scans the images. It installs nothing.</p>
    {!canPlan && <p role="alert">This gateway client cannot plan apps.</p>}
    {error && <p role="alert">{error}</p>}
    {plan && <section aria-label="Plan">
      <PlanView plan={plan} />
      {plan.verdict === 'ready' && plan.app_id && <section aria-label="Risks">
        <h3>Risks</h3>
        <AppRisk appId={plan.app_id} sdk={mock ? undefined : sdk} />
      </section>}
      {ready
        ? <p><Button variant="primary" onClick={request} disabled={!!askBlocked}>{plan.action_type === 'app.update' ? 'Review and request the update' : 'Review and request the install'}</Button>{' '}
          <span className="om-hint">{askBlocked ?? 'You see the exact plan first. An owner approves it in Approvals; an agent can ask but never approve.'}</span></p>
        : <p>Nothing was installed, and nothing can be requested until the problems above are fixed.</p>}
    </section>}
  </>;
}
