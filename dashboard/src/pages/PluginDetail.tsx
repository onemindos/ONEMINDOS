// SPDX-License-Identifier: Apache-2.0
// Plugins > one plugin: what it is (GET /v1/plugins/{id}), the commands it offers (GET .../tools) and its settings
// (GET .../settings, POST .../settings). A settings change never applies here: it files a request that waits in
// Approvals, pinned to the installed plugin build, so an owner sees exactly what changes (D-027).
import { useState } from 'react';
import { Link } from 'react-router';
import { Button, Card } from '@onemind/ui';
import type { OneMindApi } from '../api/client';
import { ApiError } from '../api/types';
import { NoteLine, useOp } from '../lib/ownerOp';
import { usePoll } from '../lib/hooks';
import { uuidv4 } from '../lib/uuid';
import { href } from '../shell/routes';

export type PluginApi = Pick<OneMindApi, 'plugin' | 'pluginTools' | 'pluginSettings' | 'requestPluginSettings' | 'hubOffsetMs'>;

type Field = { key: string; label: string; help?: string; type: 'string' | 'integer' | 'number' | 'boolean'; choices?: unknown[] };
const DAY_MS = 24 * 3600 * 1000;

/** The simple fields of the plugin's settings schema; anything nested stays as it is and is said so. */
export function fieldsOf(schema: Record<string, unknown>): { fields: Field[]; skipped: string[] } {
  const props = (schema.properties && typeof schema.properties === 'object' ? schema.properties : {}) as Record<string, Record<string, unknown>>;
  const fields: Field[] = [];
  const skipped: string[] = [];
  for (const [key, p] of Object.entries(props)) {
    const type = p?.type;
    if (type === 'string' || type === 'integer' || type === 'number' || type === 'boolean') {
      fields.push({ key, type, label: typeof p.title === 'string' ? p.title : key, help: typeof p.description === 'string' ? p.description : undefined, choices: Array.isArray(p.enum) ? p.enum : undefined });
    } else skipped.push(typeof p?.title === 'string' ? p.title : key);
  }
  return { fields, skipped };
}

export function PluginDetail({ api, id, name }: { api: PluginApi; id: string; name: string }) {
  const one = usePoll(() => (api.plugin ? api.plugin(id) : Promise.reject(new Error('unsupported'))), 30_000);
  const tools = usePoll(() => (api.pluginTools ? api.pluginTools(id) : Promise.reject(new Error('unsupported'))), 30_000);
  const places = (one.data?.slots ?? []).filter((s) => s.declared).length;
  return <section aria-label={`${name} details`} className="dash-stack">
    <Card title="Details" level={3} variant="sunken">
      {one.data ? <p>{one.data.name}, version {one.data.installed_version ?? 'unknown'}, {places === 0 ? 'declares no places' : `shows up in ${places} ${places === 1 ? 'place' : 'places'}`}.</p>
        : <p role={one.error ? 'alert' : 'status'}>{one.error ? `Could not read this plugin: ${one.error.message}` : 'Loading…'}</p>}
    </Card>
    <Card title="Commands it offers" level={3} variant="sunken">
      {tools.data ? (tools.data.length === 0 ? <p>{name} offers no commands.</p> : <ul aria-label={`Commands of ${name}`}>
        {tools.data.map((t, i) => <li key={typeof t.name === 'string' ? t.name : i}><b>{typeof t.name === 'string' ? t.name : 'Unnamed command'}</b>{typeof t.description === 'string' ? ` — ${t.description}` : ''}</li>)}
      </ul>) : <p role={tools.error ? 'alert' : 'status'}>{tools.error ? `Could not read its commands: ${tools.error.message}` : 'Loading commands…'}</p>}
    </Card>
    <Settings api={api} id={id} name={name} />
  </section>;
}

function Settings({ api, id, name }: { api: PluginApi; id: string; name: string }) {
  const view = usePoll(() => (api.pluginSettings ? api.pluginSettings(id) : Promise.reject(new Error('unsupported'))), 0);
  const op = useOp();
  const [draft, setDraft] = useState<Record<string, unknown>>({});
  const [filed, setFiled] = useState<string>();
  const none = view.error instanceof ApiError && view.error.status === 409;
  const v = view.data;
  const { fields, skipped } = v ? fieldsOf(v.schema) : { fields: [], skipped: [] };
  const get = (f: Field) => (f.key in draft ? draft[f.key] : v?.settings[f.key]);
  const set = (key: string, val: unknown) => setDraft((d) => ({ ...d, [key]: val }));
  const changed = Object.keys(draft).length > 0;
  const send = async () => {
    if (!v || !api.requestPluginSettings) return;
    const expires = new Date(Date.now() + (api.hubOffsetMs() ?? 0) + DAY_MS).toISOString();
    const out = await op.run(() => api.requestPluginSettings!(id, { settings: { ...v.settings, ...draft }, bundle_sha256: v.bundle_sha256, idempotency_key: uuidv4(), expires_at: expires }), 'Request sent. Nothing changes until an owner approves it in Approvals.');
    if (out) { setFiled(out.id); setDraft({}); }
  };
  return <Card title="Settings" level={3} variant="sunken">
    {none ? <p>{name} has no settings of its own.</p> : !v ? <p role={view.error ? 'alert' : 'status'}>{view.error ? `Could not read its settings: ${view.error.message}` : 'Loading settings…'}</p> : <form onSubmit={(e) => { e.preventDefault(); void send(); }}>
      {fields.length === 0 && <p>{name} has no settings you can change here.</p>}
      {fields.map((f) => <p key={f.key}>{f.type === 'boolean'
        ? <label><input type="checkbox" checked={get(f) === true} onChange={(e) => set(f.key, e.target.checked)} /> {f.label}</label>
        : <label>{f.label}{f.choices
          ? <select value={String(get(f) ?? '')} onChange={(e) => set(f.key, e.target.value)}>{f.choices.map((c) => <option key={String(c)} value={String(c)}>{String(c)}</option>)}</select>
          : <input type={f.type === 'string' ? 'text' : 'number'} value={String(get(f) ?? '')} onChange={(e) => set(f.key, f.type === 'string' ? e.target.value : e.target.value === '' ? '' : Number(e.target.value))} />}</label>}
        {f.help && <small> {f.help}</small>}</p>)}
      {skipped.length > 0 && <p className="om-hint">Not shown here, kept as they are: {skipped.join(', ')}.</p>}
      {fields.length > 0 && <Button type="submit" disabled={op.busy || !changed}>Ask to change settings</Button>}
      <p className="om-hint">The change is a request an owner approves in Approvals. It is tied to this exact plugin build.</p>
    </form>}
    <NoteLine note={op.note} />
    {filed && <p><Link to={href.approval(filed)}>Open the request</Link></p>}
  </Card>;
}
