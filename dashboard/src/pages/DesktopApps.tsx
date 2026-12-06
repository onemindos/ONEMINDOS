// SPDX-License-Identifier: Apache-2.0
// Desktop apps from Flathub (issue #1097, D-026, D-027): trust Flathub once, search it, ask to install, update or
// remove an app, open an installed one on the box's own screen (or in the browser stream). Reads GET /v1/desktop-apps
// and /search. Trusting the source, the desktop install shorthand and the other desktop actions all file requests for
// owner approval (founder 2026-12-06: "app downloads go through the gateway, with trusted-source rules"). Every app
// runs in its own sandbox with one folder of its own. While the box cannot run Flatpak the screen says so. Apps with
// no native Linux build yet (Hermes Desktop) are named honestly with the path that works today.
import { useState } from 'react';
import { Link } from 'react-router';
import { OneMind, OneMindError, type components, type paths } from '@onemind/sdk';
import { Button, Card, PageHeader } from '@onemind/ui';
import { ApiError } from '../api/types';
import { usePoll } from '../lib/hooks';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { href } from '../shell/routes';
import { Load } from './parts';
import { useGateway } from '../lib/gateway';

type Rec = Record<string, unknown>;
function record(v: unknown, what: string): Rec {
  if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error(`The hub returned an invalid ${what}.`);
  return v as Rec;
}
function list(v: unknown, what: string) {
  if (!Array.isArray(v)) throw new Error(`The hub returned an invalid ${what}.`);
  return v.map((x) => record(x, what));
}
function text(v: unknown, missing = '') { return typeof v === 'string' && v ? v : missing; }
function apiError(e: unknown) {
  return e instanceof OneMindError ? new ApiError(e.status, e.status === 401 ? 'unauthenticated' : e.status === 403 ? 'permission_denied' : 'unknown', e.message, e.reason) : e;
}
async function call(client: OneMind, method: 'GET' | 'POST', path: string, body?: unknown) {
  try { return await client.call<unknown>({ method, path, body }); } catch (e) { throw apiError(e); }
}

export function DesktopApps() {
  const { token, person, mock } = useSignedIn();
  return mock ? <><PageHeader title="Desktop apps" /><p role="status">Connect to a real hub to manage desktop apps. Demo mode has no Flathub.</p></> : <LiveDesktopApps key={person} token={token} />;
}

function LiveDesktopApps({ token }: { token: string }) {
  const { canDecide } = useSignedIn();
  const client = useGateway(token);
  const status = usePoll(async () => {
    const s = record(await call(client, 'GET', '/v1/desktop-apps'), 'desktop apps status');
    return { service: record(s.service, 'desktop apps status'), installed: list(s.installed, 'desktop apps status'), stream: record(s.stream, 'desktop apps status'),
      curated: s.curated === undefined ? [] : list(s.curated, 'desktop apps status'),
      notNative: s.not_native === undefined ? [] : list(s.not_native, 'desktop apps status') };
  }, 30_000);
  const [q, setQ] = useState('');
  const [appId, setAppId] = useState('');
  const [results, setResults] = useState<Rec[]>();
  const [filed, setFiled] = useState<{ id: string; what: string }>();
  const [failed, setFailed] = useState<string>();
  const [busy, setBusy] = useState(false);

  const run = async (job: () => Promise<void>, what: string) => {
    setBusy(true); setFailed(undefined); setFiled(undefined);
    try { await job(); } catch (e) { setFailed(`${what}: ${e instanceof Error ? e.message : String(e)}`); } finally { setBusy(false); }
  };
  const search = () => run(async () => {
    const r = record(await call(client, 'GET', `/v1/desktop-apps/search?q=${encodeURIComponent(q.trim())}`), 'search result');
    setResults(list(r.results, 'search result'));
  }, 'Search failed');
  const ask = (verb: 'install' | 'update' | 'remove', id: string) => run(async () => {
    const fields = { idempotency_key: uuidv4(), expires_at: new Date(Date.now() + 24 * 3600_000).toISOString() };
    const body: paths['/v1/actions']['post']['requestBody']['content']['application/json'] = verb === 'install'
      ? { ...fields, type: 'app.install', params: { kind: 'desktop', app_id: id } }
      : { ...fields, type: `desktop.app.${verb}`, params: { app_id: id } };
    const a = record(await call(client, 'POST', '/v1/actions', body), 'action');
    if (typeof a.id !== 'string') throw new Error('The hub returned an invalid action.');
    setFiled({ id: a.id, what: `${verb} ${id}` });
  }, `Could not ask to ${verb}`);
  const trust = (verb: 'trust' | 'untrust') => run(async () => {
    const body: paths['/v1/actions']['post']['requestBody']['content']['application/json'] = {
      idempotency_key: uuidv4(), expires_at: new Date(Date.now() + 24 * 3600_000).toISOString(),
      type: `desktop.source.${verb}`, params: { source: 'flathub' },
    };
    const a = record(await call(client, 'POST', '/v1/actions', body), 'action');
    if (typeof a.id !== 'string') throw new Error('The hub returned an invalid action.');
    setFiled({ id: a.id, what: verb === 'trust' ? 'trust Flathub' : 'stop trusting Flathub' });
  }, verb === 'trust' ? 'Could not ask to trust Flathub' : 'Could not ask to stop trusting Flathub');
  const launch = (id: string, where: 'screen' | 'stream') => run(async () => {
    const action = await client.call<components['schemas']['Action']>({
      method: 'POST', path: `/v1/desktop-apps/${encodeURIComponent(id)}/launch?where=${where}`,
      headers: { 'Idempotency-Key': uuidv4() }, retry: true,
    });
    setFiled({ id: action.id, what: `open ${id} ${where === 'screen' ? 'on the box screen' : 'in the browser stream'}` });
  }, 'Could not ask to open the app');

  return <div className="dash-stack">
    <PageHeader title="Desktop apps" lede="Install native apps from Flathub and open them on the box's own screen. Each app has a sandbox with its own folder. Trusting Flathub, installs, updates, removals and launches require owner approval." />
    <Button onClick={() => void status.reload()}>Refresh desktop apps</Button>
    {filed && <p role="status">Request {filed.id} to {filed.what} is waiting for an owner. <Link to={href.approval(filed.id)}>Open request in Approvals</Link></p>}
    {status.data?.stream.installed === true && <Link to="/apps/desktop-apps">Open the desktop session</Link>}
    {failed && <p className="om-note om-tone-bad" role="status">{failed}</p>}
    <Load res={status} what="Loading desktop apps">{(s) => {
      const available = s.service.available === true;
      const owner = canDecide === 'yes';
      const trusted = Array.isArray(s.service.trusted_sources) && s.service.trusted_sources.includes('flathub');
      const streamOn = s.stream.installed === true;
      return <>
        {!available && <p className="om-note om-tone-warn" role="note">Desktop apps are not available yet: {text(s.service.message, 'the box reports no Flatpak service.')}</p>}
        {available && !trusted && <Card title="Trust Flathub first">
          <p>Flathub is not a trusted source on this box yet. Nothing can be downloaded from it until an owner approves trusting it, once. After that each install is still its own request.</p>
          {owner && <Button disabled={busy} onClick={() => void trust('trust')}>Ask to trust Flathub</Button>}
        </Card>}
        {available && trusted && <Card title="Find an app">
          <form onSubmit={(e) => { e.preventDefault(); if (q.trim().length >= 2) void search(); }}>
            <label htmlFor="flathub-q">Search Flathub</label>{' '}
            <input id="flathub-q" type="search" value={q} minLength={2} maxLength={64} onChange={(e) => setQ(e.target.value)} />{' '}
            <Button type="submit" disabled={busy || q.trim().length < 2}>Search</Button>
          </form>
          {results && (results.length === 0 ? <p>No app matches that search.</p> : <ul aria-label="Search results">{results.map((a) => {
            const id = text(a.app_id);
            const icon = text(a.icon_png);
            return <li key={id}>
              {icon && <img src={`data:image/png;base64,${icon}`} alt="" width={24} height={24} />}
              {text(a.name, id)} · {id} · {text(a.version, 'no version')} · {text(a.summary, 'no description')}
              {a.installed === true ? ' · installed' : owner ? <> <Button disabled={busy} onClick={() => void ask('install', id)}>Ask to install {text(a.name, id)}</Button></> : null}
            </li>;
          })}</ul>)}
        </Card>}
        {available && s.curated.length > 0 && <Card title="Browsers">
          <p>Checked on Flathub: who published each one and its licence. Each install still waits for an owner.</p>
          <ul aria-label="Suggested browsers">{s.curated.map((a) => {
            const id = text(a.app_id);
            const green = a.risk === 'green';
            return <li key={id}>
              {text(a.name, id)} · {id} · {text(a.licence)} · <span className={`om-note om-tone-${green ? 'good' : 'warn'}`}>{green ? `Verified by ${text(a.verified_by)}` : text(a.note, 'Not verified on Flathub')}</span>
              {a.installed === true ? ' · installed' : owner && trusted ? <> <Button disabled={busy} onClick={() => void ask('install', id)}>Ask to install {text(a.name, id)}</Button></> : null}
            </li>;
          })}</ul>
        </Card>}
        {available && owner && trusted && <Card title="Install by app ID">
          <p id="flathub-first-install">Flathub is a trusted source on this box. Search can show app IDs while details are unavailable.</p>
          <form onSubmit={(e) => { e.preventDefault(); if (appId.trim()) void ask('install', appId.trim()); }}>
            <label htmlFor="flathub-app-id">Flatpak app ID</label>{' '}
            <input id="flathub-app-id" value={appId} onChange={(e) => setAppId(e.target.value)} maxLength={255}
              aria-describedby="flathub-first-install" required />{' '}
            <Button type="submit" disabled={busy || !appId.trim()}>Request install</Button>
          </form>
        </Card>}
        {available && (s.installed.length === 0 ? <p>No desktop apps are installed.</p> : <Card title="Installed">
          <ul aria-label="Installed desktop apps">{s.installed.map((a) => {
            const id = text(a.app_id);
            return <li key={id}>
              {text(a.name, id)} · {id} · {text(a.version, 'no version')} · its folder: <code>{text(a.folder, 'none')}</code>{a.update_available === true ? ' · update waiting' : ''}
              {owner && <>
                {' '}<Button disabled={busy} onClick={() => void launch(id, 'screen')}>Ask to open {text(a.name, id)} on the box screen</Button>
                {streamOn && <> <Button disabled={busy} onClick={() => void launch(id, 'stream')}>Ask to open {text(a.name, id)} in the browser stream</Button></>}
                {a.update_available === true && <> <Button disabled={busy} onClick={() => void ask('update', id)}>Ask to update {text(a.name, id)}</Button></>}
                {' '}<Button variant="ghost" disabled={busy} onClick={() => void ask('remove', id)}>Ask to remove {text(a.name, id)}</Button>
              </>}
            </li>;
          })}</ul>
        </Card>)}
        {available && <p role="note">Sandbox for every app: {Array.isArray(s.service.sandbox) ? s.service.sandbox.map((x) => text(x)).join('; ') : 'one folder of its own'}. Removing an app keeps its folder. Installed apps also appear in the box screen's Apps launcher.</p>}
        {s.notNative.length > 0 && <Card title="Not available as a native app yet">
          <ul aria-label="Not available as native apps">{s.notNative.map((a) => {
            const alt = text(a.alternative_app);
            return <li key={text(a.name)}>
              <strong>{text(a.name)}</strong>: {text(a.why)} <span className="om-hint">(checked {text(a.checked)})</span>
              <br />{text(a.alternative)}{' '}
              {alt && (a.alternative_installed === true
                ? <Link to={`/apps/${encodeURIComponent(alt)}`}>Open {text(a.alternative_name, alt)}</Link>
                : <Link to={href.app(alt)}>See {text(a.alternative_name, alt)} in the Market</Link>)}
            </li>;
          })}</ul>
        </Card>}
        {available && owner && trusted && s.installed.length === 0 && <p><Button variant="ghost" disabled={busy} onClick={() => void trust('untrust')}>Ask to stop trusting Flathub</Button></p>}
      </>;
    }}</Load>
  </div>;
}
