// SPDX-License-Identifier: Apache-2.0
// An invite link is <box>/signin#enrol=<code>, and the hub sends /signin on to this page. A browser keeps the part after
// "#" on that way and never sends it to a server. The code signs a person up, so it leaves the address bar at once: it is
// then in no bookmark, history entry or shared screen.

/** The invite code in the address, taken out of it. '' when there is none. */
export function takeInvite(): string {
  const url = new URL(window.location.href);
  const fragment = new URLSearchParams(url.hash.slice(1));
  const code = fragment.get('enrol') ?? '';
  if (!fragment.has('enrol')) return '';
  fragment.delete('enrol');
  url.hash = fragment.toString();
  window.history.replaceState(window.history.state, '', url);
  return code;
}
