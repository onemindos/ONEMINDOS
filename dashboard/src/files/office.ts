// SPDX-License-Identifier: Apache-2.0
import type { components } from '@onemind/sdk';

export function postDocument(origin: string, frame: HTMLIFrameElement, grant: components['schemas']['WopiTokenGrant']) {
  let url: URL;
  let source: URL;
  try {
    url = new URL(grant.launch_url ?? '');
    source = new URL(url.searchParams.get('WOPISrc') ?? '');
  } catch {
    throw new Error('The hub returned an invalid office launch address.');
  }
  if (!frame.isConnected || !frame.name || url.protocol !== 'https:' || url.origin !== origin ||
      url.origin === window.location.origin || url.username || url.password || url.hash ||
      !/^\/browser\/[A-Za-z0-9_-]+\/cool\.html$/.test(url.pathname) || [...url.searchParams].length !== 1 ||
      source.protocol !== 'https:' || source.username || source.password || source.search || source.hash ||
      source.pathname !== grant.wopi_src || !/^\/v1\/files\/wopi\/files\/wf_[a-f0-9]+$/.test(source.pathname)) {
    throw new Error('The hub returned an invalid office launch address.');
  }
  if (!grant.access_token || !Number.isSafeInteger(grant.access_token_ttl) || grant.access_token_ttl <= 0) {
    throw new Error('The hub returned an invalid office session.');
  }
  const form = document.createElement('form');
  form.hidden = true;
  form.method = 'post';
  form.target = frame.name;
  form.action = url.href;
  for (const [name, value] of Object.entries({
    access_token: grant.access_token, access_token_ttl: String(grant.access_token_ttl),
  })) {
    const input = document.createElement('input');
    input.type = 'hidden';
    input.name = name;
    input.value = value;
    form.append(input);
  }
  document.body.append(form);
  try { form.submit(); } finally { form.remove(); }
}
