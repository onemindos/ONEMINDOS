// SPDX-License-Identifier: Apache-2.0
// Settings > AI (worklist #33, #34; founder 2026-12-06: "We will use an API key for the model"). The owner picks the
// model provider, pastes an API key, tests it ("Connected: <model>"), picks the model and turns Legacy chat on.
// The key is sealed in this browser to the box (the same sealed input as Vault) and stored as a box secret; it is
// never shown again, only its last four characters. Saving files a request the owner approves in Approvals with
// the sensitive tier's check (password and authenticator code, or a passkey). Voice shows its real state.
// The written rule for the built-in AI: it may start installed apps without asking; everything else waits in
// Approvals. Turning that on asks for the proven key (the SDK's step-up), turning it off goes through at once.
// The CLI has the same: `onemind ai show|test|set|rules`.
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import type { components, OneMind } from '@onemind/sdk';
import { Button, Card, PageHeader, StatusPill, sealValues, type SecretsPublicKey } from '@onemind/ui';
import { usePoll } from '../lib/hooks';
import { sessionLapsed, useGateway, viaSdk } from '../lib/gateway';
import { keyErrorText } from '../lib/keyErrors';
import { uuidv4 } from '../lib/uuid';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';
import { href } from '../shell/routes';
import { Load } from './parts';

type View = components['schemas']['AIView'];
type Change = components['schemas']['AISettingsChange'];
type TestResult = components['schemas']['AITestResult'];
type Rule = components['schemas']['AIRule'];
type Action = components['schemas']['Action'];
type Note = { tone: 'ok' | 'bad'; text: string };

export function AISettings() {
  const { role } = useShell();
  const { token, mock, signOut } = useSignedIn();
  const notice = (text: string) => <><PageHeader title="AI" /><Card title="AI"><p role="status">{text}</p></Card></>;
  if (mock) return notice('Connect to a real hub to set up its AI. Demo mode has no model.');
  if (role === undefined) return notice('Checking who is signed in…');
  if (role !== 'owner') return notice('Only an owner can set up the AI.');
  return <Live token={token} signOut={signOut} />;
}

async function sealKey(client: OneMind, provider: string, value: string) {
  const key = await viaSdk(() => client.call<SecretsPublicKey>({ method: 'GET', path: '/v1/secrets/public-key' }));
  try {
    return await sealValues(key, `@ai/${provider}`, { provider: { api_key: value } });
  } catch {
    throw new Error('This browser could not seal the key. Use the CLI: onemind ai set --key');
  }
}

function Live({ token, signOut }: { token: string; signOut: () => void }) {
  const client = useGateway(token);
  const ai = usePoll(() => viaSdk(() => client.call<View>({ method: 'GET', path: '/v1/ai' })), 15_000);
  return <div className="dash-stack">
    <PageHeader title="AI" lede="The model Legacy answers with, its API key, voice, and what the built-in AI may do on its own." />
    <Load res={ai} what="Loading the AI settings">
      {(view) => <>
        <Provider key={`${view.version}-${view.pending_action_id ?? ''}`} client={client} view={view} signOut={signOut} reload={() => void ai.reload()} />
        <Card title="Legacy chat">
          <p><StatusPill tone={view.chat.state === 'ready' || view.chat.state === 'on_box' ? 'ok' : 'neutral'}
            label={view.chat.state === 'ready' ? 'On' : view.chat.state === 'on_box' ? 'On-box model' : 'Off'} /> {view.chat.message}</p>
        </Card>
        <Card title="Voice">
          <p><StatusPill tone={view.voice.available ? 'ok' : 'neutral'} label={view.voice.available ? 'Available' : 'Not available'} /> {view.voice.message}</p>
        </Card>
        <RuleCard client={client} rule={view.rule} signOut={signOut} reload={() => void ai.reload()} />
      </>}
    </Load>
  </div>;
}

function Provider({ client, view, signOut, reload }: { client: OneMind; view: View; signOut: () => void; reload: () => void }) {
  const [provider, setProvider] = useState(view.provider ?? view.providers[0]?.id ?? 'anthropic');
  const defaultModel = view.providers.find((p) => p.id === provider)?.default_model ?? '';
  const [model, setModel] = useState(view.model ?? defaultModel);
  const [chat, setChat] = useState(view.chat_enabled);
  const [models, setModels] = useState<TestResult['models']>([]);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>();
  const [filed, setFiled] = useState(view.pending_action_id ?? '');
  const [idem] = useState(uuidv4);

  const fail = (what: string, e: unknown) => {
    if (sessionLapsed(e)) { signOut(); return; }
    setNote({ tone: 'bad', text: `${what}: ${e instanceof Error ? keyErrorText(e) : 'it did not work'}` });
  };
  // The key is read from the field at the moment it is sealed, and the field is emptied once it is saved.
  const readKey = (form: HTMLFormElement, empty: boolean) => {
    const input = form.elements.namedItem('api_key');
    if (!(input instanceof HTMLInputElement)) return '';
    const value = input.value.trim();
    if (empty) input.value = '';
    return value;
  };

  async function test(form: HTMLFormElement) {
    const value = readKey(form, false);
    setBusy(true); setNote(undefined);
    try {
      const body = { provider, model: model || undefined, ...(value ? { sealed: await sealKey(client, provider, value) } : {}) };
      const result = await viaSdk(() => client.call<TestResult>({ method: 'POST', path: '/v1/ai/test', body, headers: { 'Idempotency-Key': uuidv4() } }));
      setModels(result.models);
      setNote({ tone: result.ok ? 'ok' : 'bad', text: result.message });
    } catch (e) { fail('Testing the key', e); } finally { setBusy(false); }
  }

  async function save(form: HTMLFormElement, clear = false) {
    const value = clear ? '' : readKey(form, true);
    setBusy(true); setNote(undefined);
    try {
      const body: Change = { provider, model: model || null, chat_enabled: clear ? false : chat, expected_version: view.version,
        key: clear ? 'clear' : value ? 'set' : 'keep', ...(value ? { sealed: await sealKey(client, provider, value) } : {}) };
      const action = await viaSdk(() => client.call<Action>({ method: 'POST', path: '/v1/ai/settings', body,
        headers: { 'Idempotency-Key': `${idem}-${clear ? 'clear' : value ? 'key' : 'keep'}-${model}-${String(chat)}` } }));
      setFiled(action.id);
      reload();
    } catch (e) { fail('Saving the AI settings', e); } finally { setBusy(false); }
  }

  const submit = (event: FormEvent<HTMLFormElement>) => { event.preventDefault(); void save(event.currentTarget); };
  const options = models.length ? models : model ? [{ id: model, display_name: model }] : [];
  return <Card title="Model provider">
    <form className="dash-form" onSubmit={submit}>
      <label>Provider{' '}<select value={provider} onChange={(e) => setProvider(e.target.value)}>
        {view.providers.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
      </select></label>
      <p>{view.key_set ? <>Key stored, ending in <strong>{view.key_last4}</strong>. It is never shown again.</> : 'No key stored yet.'}</p>
      <label>{view.key_set ? 'Replace the API key' : 'API key'}{' '}
        <input name="api_key" type="password" autoComplete="off" spellCheck={false} minLength={16} maxLength={512} />
      </label>
      <div className="dash-actions">
        <Button type="button" disabled={busy} onClick={(e) => void test(e.currentTarget.form!)}>Test key</Button>
      </div>
      <label>Model{' '}<select value={model} onChange={(e) => setModel(e.target.value)}>
        {!options.some((o) => o.id === model) && <option value={model}>{model || 'Test the key to list models'}</option>}
        {options.map((m) => <option key={m.id} value={m.id}>{m.display_name}</option>)}
      </select></label>
      <label><input type="checkbox" checked={chat} onChange={(e) => setChat(e.target.checked)} /> Turn Legacy chat on</label>
      <p className="om-hint">{view.data_notice} Offline, Legacy says plainly that the model needs the internet.</p>
      <div className="dash-actions">
        <Button type="submit" variant="primary" disabled={busy}>Save</Button>
        {view.key_set && <Button type="button" variant="ghost" disabled={busy} onClick={(e) => void save(e.currentTarget.form!, true)}>Remove key</Button>}
      </div>
      <p className="om-hint">Saving files a request. You approve it in Approvals with your password and authenticator code, or your passkey.</p>
    </form>
    {filed && <p role="status">Waiting for your approval. <Link to={href.approval(filed)}>Review in Approvals</Link></p>}
    {note && <p role="status" className={`om-note om-tone-${note.tone}`}>{note.text}</p>}
  </Card>;
}

function RuleCard({ client, rule, signOut, reload }: { client: OneMind; rule: Rule; signOut: () => void; reload: () => void }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<Note>();
  async function set(on: boolean) {
    setBusy(true); setNote(undefined);
    try {
      const next = await viaSdk(() => client.call<Rule>({ method: 'PUT', path: '/v1/ai/rules', body: { app_start: on }, headers: { 'Idempotency-Key': uuidv4() } }));
      setNote({ tone: 'ok', text: next.on ? 'The built-in AI may now start apps without asking.' : 'Starting apps waits for you again.' });
      reload();
    } catch (e) {
      if (sessionLapsed(e)) { signOut(); return; }
      setNote({ tone: 'bad', text: `Changing the rule: ${e instanceof Error ? keyErrorText(e) : 'it did not work'}` });
    } finally { setBusy(false); }
  }
  return <Card title="What the built-in AI may do">
    <ul>{rule.text.map((line) => <li key={line}>{line}</li>)}</ul>
    <p><StatusPill tone={rule.on ? 'ok' : 'neutral'} label={rule.on ? 'Starting apps: allowed' : 'Starting apps: asks you'} />
      {rule.on && rule.expires_at ? ` Until ${new Date(rule.expires_at).toLocaleDateString()}. Renew it here when it ends.` : ''}
      {rule.state === 'paused' ? ' The rule is paused: turn it on again to confirm it.' : ''}</p>
    <div className="dash-actions">
      {rule.on
        ? <Button type="button" disabled={busy} onClick={() => void set(false)}>Ask me before starting apps</Button>
        : <Button type="button" variant="primary" disabled={busy} onClick={() => void set(true)}>Let it start apps without asking</Button>}
    </div>
    <p className="om-hint">Allowing it asks for your proven key (or a passkey plus the code on the box’s screen). It is listed under <Link to="/settings/standing-approvals">Standing approvals</Link> and ends in one tap.</p>
    {note && <p role="status" className={`om-note om-tone-${note.tone}`}>{note.text}</p>}
  </Card>;
}
