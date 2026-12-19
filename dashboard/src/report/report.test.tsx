// SPDX-License-Identifier: Apache-2.0
// Report a problem: the browser half. Planted secrets in every part the browser captures (the typed line, the
// route, the action ring and the picture of the view) never leave it; form contents and typed keys are never
// captured; the button is the owner's and files through POST /v1/system/reports.
import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ActionRing, RING_SIZE, describeClick, watchActions } from './actionRing';
import { R, redactText } from './redact';
import { cleanClone, viewSvg } from './snapshot';

vi.mock('./snapshot', async (orig) => {
  const real = await orig<typeof import('./snapshot')>();
  return { ...real, captureView: vi.fn(async () => 'data:image/jpeg;base64,/9j/4AAQSkZJRg==') };
});

// Built from parts so the repo's own secret scanner (gitleaks) does not take these test values for real keys.
const STRIPE = ['sk_', 'live_', '51HbQ2eZvKYlo2C0', 'aB1cD2eF3gH4'].join('');
const URL_TOKEN = ['AbC123', 'xyz789'].join('');
const OM_PAT = ['om_', 'pat_', '9f8e7d6c5b4a3928', '1706f5e4d3c2b1a0'].join('');
const PEM_BODY = ['MIIEvQIBADAN', 'BgkqhkiG9w0BAQEFAASC'].join('');
const AWS = ['wJalrXUtnFEMI', '/K7MDENG'].join('');

// The same planted secrets as core/tests/test_reports.py, and the secret value inside each.
const SECRETS = {
  cookie: ['Cookie: om_session=s3ss10nC00k1eValue; theme=dark', 's3ss10nC00k1eValue'],
  setCookie: ['Set-Cookie: sid=Zx9Qm2Lp7Rt4Vw8Yb3Nc6Hd1Kf5Gj0; HttpOnly', 'Zx9Qm2Lp7Rt4Vw8Yb3Nc6Hd1Kf5Gj0'],
  authorization: ['Authorization: Bearer dev-owner-token-change-me', 'dev-owner-token-change-me'],
  bearer: ['sent bearer abcDEF123456ghiJKL7890', 'abcDEF123456ghiJKL7890'],
  omToken: ['om_ses_Q2hhbmdlTWVQbGVhc2VUaGlzSXNBVG9rZW4', 'Q2hhbmdlTWVQbGVhc2VUaGlzSXNBVG9rZW4'],
  apiKey: [`api_key=${STRIPE}`, STRIPE],
  password: ['password: "correct horse battery staple"', 'battery staple'],
  passwordSingle: ["db_password = 'two words here'", 'words here'],
  joinCode: ['join with 7KQ4-M2XP-9D3F please', '7KQ4-M2XP-9D3F'],
  joinQr: ['onemind-join:v2?c=7KQ4M2XP9D3F&h=hub.local', '7KQ4M2XP9D3F'],
  recoveryCode: ['my code is ABCDE-FGHJK', 'ABCDE-FGHJK'],
  recoveryKey: ['cbdefghi-jklnrtuv-cbdefghi-jklnrtuv-cbdefghi-jklnrtuv-cbdefghi-jklnrtuv', 'cbdefghi-jklnrtuv'],
  urlKey: [`https://hub.local/v1/files?access_${'token'}=${URL_TOKEN}&page=2`, URL_TOKEN],
  urlCode: ['/auth/callback?code=4f3e2d1c0b9a&state=zz99yy88', '4f3e2d1c0b9a'],
  env: ['AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY', 'wJalrXUtnFEMI'],
  envQuoted: ['NATS_TOKEN="n4ts-t0ken-value"', 'n4ts-t0ken-value'],
  boxCode: ['box_code=482913', '482913'],
  pem: [`-----BEGIN PRIVATE KEY-----\n${PEM_BODY}\n-----END PRIVATE KEY-----`, PEM_BODY],
  hexToken: [`token ${'a1b2c3d4'.repeat(8)}`, 'a1b2c3d4'.repeat(8)],
  randomToken: ['x-hub Zk3Lq9Rp2Tm7Vn4Wb8Xc1Yd6Hf0Gj5Sa', 'Zk3Lq9Rp2Tm7Vn4Wb8Xc1Yd6Hf0Gj5Sa'],
} satisfies Record<string, [string, string]>;
const VALUES = Object.values(SECRETS).map(([, v]) => v);
const clean = (text: string) => { for (const v of VALUES) expect(text, `leaked ${v}`).not.toContain(v); };

describe('redactText', () => {
  for (const [name, [line, value]] of Object.entries(SECRETS)) {
    it(`masks ${name}`, () => {
      const out = redactText(line);
      expect(out).not.toContain(value);
      expect(out).toContain(R);
    });
  }
  it('leaves ordinary text readable', () => {
    const text = 'GET /v1/photos?page=2&album=summer 200 in 12 ms; commit ebdd07dba1234567890abcdef1234567890abcd; hello-world about-faces';
    expect(redactText(text)).toBe(text);
  });
});

describe('the action ring', () => {
  afterEach(() => { document.body.innerHTML = ''; });

  it('keeps only the last RING_SIZE actions', () => {
    const ring = new ActionRing();
    for (let i = 0; i < RING_SIZE + 20; i++) ring.record('click', `button: ${i}`);
    expect(ring.list()).toHaveLength(RING_SIZE);
    expect(ring.list().at(-1)?.target).toBe(`button: ${RING_SIZE + 19}`);
  });

  it('records labels, never field contents or typed keys', async () => {
    const u = userEvent.setup();
    document.body.innerHTML = `
      <form aria-label="Sign in"><input id="pw" type="password" aria-label="Password"><textarea aria-label="Notes"></textarea>
      <button type="submit">Go</button></form>
      <button aria-label="Open album">x</button>
      <button>Show code 7KQ4-M2XP-9D3F</button>
      <div data-report-private><button>Private thing</button></div>`;
    const ring = new ActionRing();
    const stop = watchActions(ring);
    document.querySelector('form')!.addEventListener('submit', (e) => e.preventDefault());
    await u.click(screen.getByLabelText('Password'));
    await u.keyboard('hunter2-secret');
    await u.click(screen.getByLabelText('Notes'));
    await u.keyboard(`my AWS_SECRET_ACCESS_${'KEY'}=${AWS}`);
    await u.click(screen.getByRole('button', { name: 'Open album' }));
    await u.click(screen.getByRole('button', { name: /Show code/ }));
    await u.click(screen.getByRole('button', { name: 'Private thing' }));
    await u.click(screen.getByRole('button', { name: 'Go' }));
    window.dispatchEvent(new ErrorEvent('error', { message: `fetch failed ${SECRETS.authorization[0]}` }));
    stop();
    const all = JSON.stringify(ring.list());
    expect(all).not.toContain('hunter2');
    expect(all).not.toContain('wJalrXUtnFEMI');
    expect(all).not.toContain('Private thing');
    clean(all);
    expect(ring.list().map((a) => `${a.kind}|${a.target}`)).toEqual([
      'click|password field', 'click|text box', 'click|button: Open album', `click|button: Show code ${R}`,
      'click|button: Go', 'submit|form: Sign in', 'error|fetch failed Authorization: Bearer [redacted]',
    ]);
  });

  it('a click on a field says only what kind of field it is', () => {
    document.body.innerHTML = '<input type="email" value="typed-address-value" aria-label="Email">';
    expect(describeClick(document.querySelector('input'))).toBe('email field');
  });
});

describe('the picture of the view', () => {
  afterEach(() => { document.body.innerHTML = ''; });

  it('is drawn from a copy with every form blanked and every planted secret masked', () => {
    document.body.innerHTML = `
      <main data-token="${OM_PAT}">
        <h1>Add a device</h1>
        ${Object.values(SECRETS).map(([line]) => `<p>${line.replace(/</g, '&lt;')}</p>`).join('')}
        <a href="/files?access_${'token'}=${URL_TOKEN}">files</a>
        <img src="/thumb?${'token'}=${URL_TOKEN}" alt="x">
        <input type="password" value="hunter2-secret"><input type="text" value="typed-value-42" placeholder="ph-secret">
        <textarea>draft with hunter2-secret</textarea>
        <select><option selected>chosen-secret</option></select>
        <div contenteditable="true">editable hunter2-secret</div>
        <div data-report-private>owner-only-private-text</div>
        <script>var leaked = "script-secret";</script>
        <iframe src="/app?key=frame-secret"></iframe>
      </main>`;
    (document.querySelector('input[type=text]') as HTMLInputElement).value = 'live-typed-secret';
    const svg = viewSvg(document, 1280, 800);
    clean(svg);
    for (const s of ['hunter2-secret', 'typed-value-42', 'live-typed-secret', 'ph-secret', 'chosen-secret', 'owner-only-private-text',
      'script-secret', 'frame-secret', 'om_pat_', '/thumb', 'href=', 'src=']) expect(svg).not.toContain(s);
    expect(svg).toContain('Add a device');
    expect(svg).toContain(R);
    expect(svg.startsWith('<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="800"><foreignObject')).toBe(true);
  });

  it('leaves the report dialog out', () => {
    document.body.innerHTML = '<div class="om-dialog-backdrop"><div role="dialog"><div data-report-ui>the dialog</div></div></div><p>page</p>';
    const copy = cleanClone(document.body);
    expect(copy.textContent).toBe('page');
  });
});

describe('the Report a problem button', () => {
  type Sent = { path: string; method: string; body: unknown; headers: Headers };
  let sent: Sent[];
  beforeEach(() => {
    sent = [];
    vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
      const url = new URL(String(input), window.location.origin);
      sent.push({ path: url.pathname, method: init?.method ?? 'GET', body: init?.body ? JSON.parse(String(init.body)) : undefined, headers: new Headers(init?.headers) });
      if (url.pathname === '/v1/system/reports' && init?.method === 'POST') {
        return Response.json({ id: 'rpt_1765641900000_0123456789ab', created_at: '2026-12-13T16:05:00Z', summary: 'x', route: '/', actions: 1, errors: 0, has_screenshot: true }, { status: 201 });
      }
      return Response.json({ error: 'not_found', message: 'no' }, { status: 404 });
    }));
  });
  afterEach(() => { vi.unstubAllGlobals(); window.sessionStorage.clear(); });

  async function renderAs(role: 'owner' | 'adult') {
    const { App } = await import('../App');
    const { MockApi } = await import('../api/mock');
    const { SessionProvider } = await import('../session');
    window.sessionStorage.setItem('onemind.token', 'owner-demo');
    render(<MemoryRouter initialEntries={['/settings?tab=network']}><SessionProvider deps={{ mock: false, makeApi: () => new MockApi('owner-demo'), knownPrincipal: () => ({ id: `test-${role}`, kind: 'person', role }) }}><App mock={false} /></SessionProvider></MemoryRouter>);
  }

  it('files the owner\'s line with the route, the actions and the picture, redacted, through POST /v1/system/reports', async () => {
    const u = userEvent.setup();
    await renderAs('owner');
    const button = await screen.findByRole('button', { name: 'Report a problem' });
    await u.click(button);
    const line = await screen.findByLabelText('What went wrong?');
    await u.type(line, `the network page froze ${SECRETS.joinCode[0]} ${SECRETS.authorization[0]}`);
    await u.click(screen.getByRole('button', { name: 'Save report' }));
    await waitFor(() => expect(sent.some((s) => s.method === 'POST')).toBe(true));
    const post = sent.find((s) => s.method === 'POST')!;
    expect(post.path).toBe('/v1/system/reports');
    expect(post.headers.get('Idempotency-Key')).toBeTruthy();
    const body = post.body as { summary: string; route: string; actions: Array<{ kind: string; target: string }>; screenshot: string };
    clean(JSON.stringify(body));
    expect(body.summary).toContain('the network page froze');
    expect(body.summary).toContain(R);
    expect(body.route).toBe('/settings?tab=network');
    expect(body.actions.some((a) => a.kind === 'navigate' && a.target === '/settings?tab=network')).toBe(true);
    expect(JSON.stringify(body.actions)).not.toContain('network page froze');
    expect(body.screenshot.startsWith('data:image/jpeg;base64,')).toBe(true);
    expect(await screen.findByText('Report saved on your hub')).toBeInTheDocument();
  });

  it('is not offered to anyone but the owner', async () => {
    await renderAs('adult');
    await act(async () => { await new Promise((r) => setTimeout(r, 50)); });
    expect(screen.queryByRole('button', { name: 'Report a problem' })).toBeNull();
  });
});
