// SPDX-License-Identifier: Apache-2.0
// Pure helpers for the tray popover: wording for status, errors and ages.
// No DOM and no Tauri here, so `node --test` can check them.

const ERRORS = {
  hub_needs_join:
    'The hub window opens only for a box joined with its join link or code, because that is what pins its certificate. Join it again that way.',
  needs_pinned_box: 'This box has no pinned certificate, so the hub window will not load it.',
  no_update_pending: 'That update is no longer ready. It will be checked again shortly.',
  update_endpoint_refused: 'The update address was refused because it is not HTTPS.',
  update_check_failed: 'Your box did not answer the update check. It is tried again in six hours.',
  update_download_refused: 'Your box named a download outside its own update files, so nothing was fetched.',
  unauthorized: 'The box did not accept this token. Create a new one on the box and try again.',
  unreachable: 'Cannot reach the box. Check that it is on and that this computer is on the same network.',
  needs_https:
    'This address uses plain HTTP, so your token would cross the network unencrypted. Use https://, or tick the box below if this box has no HTTPS yet.',
  invalid_address: 'That does not look like a box address. Example: onemind.local:8080',
  token_missing: 'Paste the token from your box.',
  not_a_onemind_box: 'Something answered at that address, but it is not a OneMind box.',
  keychain_unavailable: 'The system keychain is not available, so the token cannot be stored safely.',
  keychain_write_failed: 'The token could not be saved to the system keychain.',
  config_write_failed: 'The box list could not be saved.',
  bad_response: 'The box sent an answer this app does not understand. It may need an update.',
  open_failed: 'The system could not open that address.',
  unknown_box: 'This box is no longer in the list.',
  invalid_id: 'The box sent an id this app does not accept, so nothing was sent.',
  invalid_decision: 'Nothing was sent: unknown decision.',
  link_refused: 'That link points away from your box, so it was not opened.',
  http_404: 'The box no longer has this item.',
  permission_denied: 'This token may not do that. Only an owner can.',
  plan_changed: 'The plan changed after you looked at it. Nothing was sent; look at the new plan and try again.',
  invalid_box_name: 'The box name uses lower-case letters, digits and hyphens, 1 to 63 characters, and cannot start or end with a hyphen.',
  invalid_time_zone: 'Enter a time zone like Europe/Berlin, or UTC.',
  invalid_backup_choice: 'Pick USB disk, Another box, Cloud or Later.',
  destination_mismatch: 'That destination does not match the backup choice.',
  destination_not_allowed: 'A destination does not go with "Later".',
  unauthenticated: 'The box did not accept this token. Pair the box again.',
  rate_limited: 'The box asks to slow down. Try again in a minute.',
  unavailable: 'The box cannot do this right now. Try again shortly.',
  autostart_failed: 'The system would not change the start-at-login setting.',
  conflict: 'The box refused: the request is no longer in a state that can be decided.',
  join_missing: 'Paste the join link from your box, or type its code with the box address and fingerprint.',
  join_link_not_desktop: 'This join link is for another kind of device. On the box, make a link for a computer.',
  ca_pin_missing: 'Type the box fingerprint (64 letters and digits) shown next to the code. It proves the box is yours.',
  ca_mismatch: 'The box at that address does not have the certificate from the join link. Nothing was sent.',
  ca_invalid: 'The saved box certificate cannot be read. Remove the box and join it again.',
  password_missing: 'Enter your password.',
  invalid_path: 'Pick Auto, Home network, Mesh, Your domain or Relay.',
  touch_id_cancelled: 'Cancelled. Nothing was approved.',
  touch_id_unavailable:
    'This Mac cannot use Touch ID right now, and OneMind asks for it here. Nothing was approved. Turn on "Allow my Mac password" below if you want the password to stand in.',
  touch_id_not_enrolled: 'No fingerprint is set up on this Mac. Add one in System Settings, then approve again. Nothing was approved.',
  touch_id_lockout: 'Too many tries. Unlock the Mac with its password once, then approve again. Nothing was approved.',
  touch_id_failed: 'The Mac could not confirm it is you. Nothing was approved.',
  no_mesh_address: 'This box has no mesh address yet. Join it again with a link that includes one.',
  no_domain_address: 'Your box has no domain set for reaching it from anywhere. Turn on Reach from anywhere on the box.',
  no_relay_address: 'Your box has no relay set for reaching it from anywhere. Turn on Reach from anywhere on the box.',
  away_use_hub: 'Away from home over your domain or relay, open the box with Open hub. A browser cannot check the box certificate on that path.',
  away_files_home_or_mesh: 'Files open on your home network or through the mesh. Join the mesh to reach them from here.',
  // Joining this computer to the box's own mesh (src-tauri/src/meshjoin.rs).
  mesh_not_offered: 'This box does not offer joining its mesh yet. Update the box.',
  mesh_off: 'The mesh is off on your box. An owner turns it on in Network, Mesh.',
  mesh_label_invalid: 'Name this computer with letters, digits and spaces, up to 40 characters.',
  mesh_client_missing: 'Install the free Tailscale app first (open source). It is only the client: it signs in to your own box, with no Tailscale account.',
  mesh_key_gone: 'That key is no longer waiting: it was used, revoked, expired or the box restarted. Ask again.',
  mesh_key_collected: 'That key was already collected. Ask again for a new one.',
  mesh_key_refused: 'Your box refused the key (it is single use and lasts ten minutes). Ask again.',
  mesh_key_file: 'The key could not be handed to the Tailscale app safely, so nothing was sent. Ask again.',
  mesh_control_refused: 'The box sent a coordinator address this app does not accept, so nothing was run.',
  mesh_untrusted_ca: 'This computer does not trust your box yet. Do step 1 (Trust your box), install the profile in System Settings, then ask again.',
  mesh_control_unresolved: 'This computer cannot find your box\'s mesh coordinator. Join at home, or turn on Reach from anywhere on the box.',
  mesh_client_not_running: 'Open the Tailscale app so it is running, then ask again.',
  mesh_client_timeout: 'The Tailscale app did not answer in time. Check it is running, then ask again.',
  mesh_client_failed: 'The Tailscale app could not sign in to your box. Ask again; if it repeats, check the Tailscale app.',
  mesh_trust_unavailable: 'The box did not hand over its trust profile. Try again on your home network.',
  // The built-in mesh client (src-tauri/src/meshd.rs, cmd/onemind-meshd).
  meshd_off: 'Not reachable on your home network, and the built-in mesh is off. Turn on Mesh in this app\'s settings.',
  meshd_connecting: 'Not reachable on your home network. The built-in mesh is still connecting to your box.',
  meshd_needs_key: 'Your box needs to let this computer onto its mesh again: Away from home, Ask your box, then Connect.',
  meshd_error: 'Not reachable on your home network, and the built-in mesh stopped with an error (see Mesh in settings).',
  meshd_not_bundled: 'This build has no built-in mesh client.',
  meshd_not_joined: 'Join your box\'s mesh first: Away from home, Ask your box, then Connect.',
  meshd_start_failed: 'The built-in mesh client could not start. Restart the app; if it repeats, reinstall it.',
  meshd_proxy_invalid: 'The built-in mesh client gave an address this app does not accept, so it was not used.',
  mesh_state_dir: 'The app could not keep the mesh state in its own data folder.',
  mesh_ca_file: 'Your box\'s certificate could not be handed to the built-in mesh client. Join the box again.',
  mesh_start_failed: 'The built-in mesh client could not start its node.',
  mesh_proxy_failed: 'The built-in mesh client could not open its local door.',
  mesh_control_error: 'Your box\'s mesh coordinator refused or did not answer.',
  mesh_box_unknown: 'Connected, but your box\'s mesh did not say where the box is (hub.onemind.internal). Update the box.',
};

/** `message` is the box's own words, used when the code is one this app does not know. */
export function errorText(code, message = '') {
  if (!code) return '';
  if (ERRORS[code]) return ERRORS[code];
  if (code.startsWith('join_link_')) return 'That is not a OneMind join link. Copy the whole link from your box.';
  const m = /^http_(\d{3})$/.exec(code);
  if (m) return `The box answered with an error (${m[1]}).`;
  return message || 'Something went wrong.';
}

export function ago(fetchedAt, now = Date.now() / 1000) {
  if (!fetchedAt) return 'not checked yet';
  const s = Math.max(0, Math.round(now - fetchedAt));
  if (s < 10) return 'just now';
  if (s < 60) return `${s} s ago`;
  const m = Math.round(s / 60);
  if (m < 60) return `${m} min ago`;
  return `${Math.round(m / 60)} h ago`;
}

export function plural(n, one, many) {
  return `${n} ${n === 1 ? one : many}`;
}

/** Tone for a status tile: ok | warn | bad | neutral | agent. */
export function nodesTile(st) {
  if (!st.nodes_total) return { tone: 'neutral', value: '0', label: 'No nodes reporting' };
  const off = st.nodes_total - st.nodes_online;
  return {
    tone: off === 0 ? 'ok' : 'warn',
    value: `${st.nodes_online}/${st.nodes_total}`,
    label: off === 0 ? 'Nodes online' : `${plural(off, 'node', 'nodes')} offline`,
  };
}

export function approvalsTile(st) {
  const n = st.pending.length;
  return { tone: n ? 'agent' : 'ok', value: String(n), label: n ? 'Waiting for you' : 'Nothing to approve' };
}

export function updatesTile(st) {
  if (!st.updates) return { tone: 'neutral', value: '–', label: 'Updates not reported yet' };
  const u = st.updates;
  if (!u.available) return { tone: 'ok', value: '✓', label: 'Up to date' };
  return {
    tone: u.security ? 'bad' : 'warn',
    value: String(u.available),
    label: u.security ? 'Security update ready' : `${plural(u.available, 'update', 'updates')} ready`,
  };
}

const BACKUP = {
  ok: ['ok', 'Backed up'],
  verified: ['ok', 'Backup verified'],
  unverified: ['warn', 'Backup not verified'],
  stale: ['warn', 'Backup is old'],
  failing: ['bad', 'Backup failing'],
  none: ['bad', 'No backup yet'],
  not_configured: ['bad', 'Backups not set up'],
};

export function backupsTile(st, now = Date.now() / 1000) {
  if (!st.backups) return { tone: 'neutral', value: '–', label: 'Backups not reported yet' };
  const [tone, label] = BACKUP[st.backups.health] || ['neutral', 'Backup state unknown'];
  const last = st.backups.last_success_at ? Date.parse(st.backups.last_success_at) / 1000 : null;
  return { tone, value: tone === 'ok' ? '✓' : '!', label, detail: last ? `last ${ago(last, now)}` : undefined };
}

// ---- approvals (contract §12.3 risk classes, §12.4 approve; src-tauri/src/approvals.rs) ----

const RISK = {
  read: ['ok', 'Read only', 'It changes nothing that lasts.'],
  write: ['neutral', 'Reversible change', 'It changes something that can be undone.'],
  sensitive: ['warn', 'Widens access', 'It lets more run, or lets more people or apps reach something.'],
  destructive: ['bad', 'Can lose data', 'Data loss or downtime is possible.'],
  actuate: ['bad', 'Moves a device', 'It moves or switches a physical device.'],
};

export function riskInfo(risk) {
  const r = RISK[risk];
  if (!r) return { tone: 'neutral', label: 'Risk not reported', words: 'This box does not report a risk class yet.' };
  return { tone: r[0], label: r[1], words: r[2] };
}

export function actionTitle(d) {
  return d.target ? `${d.kind} · ${d.target}` : d.kind;
}

export function requesterText(d) {
  const who = d.requested_by || 'someone';
  return d.requester_kind ? `asked by ${who} (${d.requester_kind})` : `asked by ${who}`;
}

/** The requester's reason is their own words; an agent's words are marked as unchecked. */
export function reasonLabel(d) {
  const who = d.requested_by || 'the requester';
  if (d.requester_kind === 'person') return `Reason given by ${who}`;
  if (d.requester_kind) return `Reason given by ${who} (${d.requester_kind}), not checked by OneMind`;
  return `Reason given by ${who}, not checked by OneMind`;
}

export function expiresText(iso, now = Date.now() / 1000) {
  const t = iso ? Date.parse(iso) / 1000 : NaN;
  if (!Number.isFinite(t)) return '';
  const s = Math.round(t - now);
  if (s <= 0) return 'expired';
  if (s < 3600) return `expires in ${Math.max(1, Math.round(s / 60))} min`;
  if (s < 2 * 86400) return `expires in ${Math.round(s / 3600)} h`;
  return `expires in ${Math.round(s / 86400)} days`;
}

export function shortHash(h) {
  if (!h) return '';
  const [alg, hex] = h.includes(':') ? h.split(':', 2) : ['sha256', h];
  return `${alg}:${hex.slice(0, 12)}…`;
}

export function passkeyNote(d) {
  if (d.passkey === 'risk') return `${riskInfo(d.risk).words} It needs your passkey, so you approve it in your browser on the box's own page (Touch ID, Windows Hello or a security key).`;
  if (d.passkey === 'owner_passkey') return "You have a passkey on this box, so every approval needs it. You approve in your browser on the box's own page.";
  return 'No passkey is set up for this token yet, so this computer approves with its token. The box records the approval as "without passkey".';
}

export function confirmText(d) {
  return `Approve ${actionTitle(d)}? ${riskInfo(d.risk).words} Click "Confirm approve" to send it.`;
}

/** Result of `decide` (approvals.rs `Outcome`) in plain words, and the tone of its box. */
export function outcomeText(o) {
  switch (o && o.outcome) {
    case 'done':
      if (o.state === 'denied') return 'Denied. Nothing will change.';
      return o.approval === 'passkey' ? `Approved with your passkey (${o.state}).` : `Approved without passkey, with this computer's token (${o.state}).`;
    case 'browser':
      if (o.why === 'plan_unchecked') return 'This box wants the approval bound to a plan this app could not check. Nothing was approved here. Finish it in your browser.';
      return "This box asks for your passkey. Nothing was approved here. Finish it in your browser on the box's own page.";
    case 'plan_changed':
      return 'The request changed after you opened it, so nothing was approved. Check the new plan below and decide again.';
    case 'not_pending':
      return o.state === 'gone' ? 'This request is no longer on the box.' : `Nothing to do: the request is already ${String(o.state).replace(/_/g, ' ')}.`;
    case 'refused':
      return errorText(o.code, o.message);
    default:
      return '';
  }
}

export function outcomeTone(o) {
  const k = o && o.outcome;
  if (k === 'done') return 'ok';
  if (k === 'browser') return 'info';
  if (k === 'plan_changed' || k === 'not_pending') return 'warn';
  return 'bad';
}

// ---- inbox (contract §12.14; src-tauri/src/inbox.rs) ----

export function severityTone(sev) {
  return sev === 'critical' ? 'bad' : sev === 'warning' ? 'warn' : 'neutral';
}

export function itemAge(item, now = Date.now() / 1000) {
  const t = item.created_at ? Date.parse(item.created_at) / 1000 : NaN;
  return Number.isFinite(t) ? ago(t, now) : '';
}

/** Footer line: what needs the person, else how fresh the view is. */
export function footText(boxes) {
  if (!boxes.length) return 'Not paired yet';
  const pending = boxes.reduce((n, b) => n + ((b.status && b.status.pending.length) || 0), 0);
  const unread = boxes.reduce((n, b) => n + ((b.status && b.status.inbox && b.status.inbox.length) || 0), 0);
  const need = [pending ? `${pending} waiting for approval` : '', unread ? `${unread} unread` : ''].filter(Boolean);
  if (need.length) return need.join(' · ');
  const count = boxes.length === 1 ? '1 box' : `${boxes.length} boxes`;
  return boxes.some((b) => b.live) ? `${count} · live` : `${count} · checks every 20 s`;
}

/** Is this typed address plain HTTP to another machine? (mirrors address.rs) */
export function isInsecureAddress(input) {
  const raw = (input || '').trim().toLowerCase();
  if (!raw.startsWith('http://')) return false;
  const host = raw.slice(7).split(/[/:]/)[0];
  return !(host === 'localhost' || host.startsWith('127.') || raw.startsWith('http://[::1]'));
}

// ---- app updates (src-tauri/src/updates.rs; docs/UPDATER.md) ----

/** What the update strip shows, or null when there is nothing to show (off, or up to date). */
export function updateStrip(check) {
  const a = check && check.configured && check.available;
  if (!a || !a.version) return null;
  const dev = check.channel === 'dev' ? ' (dev channel)' : '';
  return {
    title: `Update available: OneMind ${a.version}${dev}`,
    detail: `You have ${a.current || 'an older version'}. Nothing installs until you click.`,
    notes: typeof a.notes === 'string' ? a.notes.trim().slice(0, 600) : '',
    action: 'Install and restart',
  };
}

/**
 * The quiet line about app updates when there is nothing to install: why they are off, or where they come from.
 * Updates come only from the owner's own box, signed with the owner's update key (src-tauri/src/updates.rs).
 */
export function updateNote(check) {
  if (!check) return null;
  if (check.note === 'key_missing') {
    return 'App updates are off until your update-signing key exists (made in the key ceremony, Step 5). Then they come from your own box, and this app checks your signature before installing.';
  }
  if (check.note === 'no_box') return 'App updates come from your own box. Join your box with its link to get them.';
  if (check.configured && !check.available && check.source) return `Up to date. Updates come from ${check.source}.`;
  return null;
}

// ---- "Needs you" and box health (D-016 home; src-tauri/src/api.rs parse_alerts, parse_os, parse_storage) ----

const SEV_RANK = { critical: 0, warning: 1, info: 2 };

/**
 * One list for everything a person has to look at: approvals first (they block someone), then open
 * alerts, worst first. An acknowledged alert is not counted (someone already saw it). `alertsServed`
 * says whether the box has an alerts route at all, so the popover can hide that part when it does not.
 */
export function needsYou(st) {
  const items = [];
  for (const p of st.pending || []) {
    items.push({ kind: 'approval', id: p.id, title: p.target ? `${p.kind} · ${p.target}` : p.kind, sub: `asked by ${p.requested_by || 'someone'}`, tone: 'agent' });
  }
  const open = (st.alerts || []).filter((a) => a.state === 'open').sort((a, b) => (SEV_RANK[a.severity] ?? 2) - (SEV_RANK[b.severity] ?? 2));
  for (const a of open) items.push({ kind: 'alert', id: a.id, title: a.title, sub: a.severity === 'critical' ? 'Critical alert' : 'Alert', tone: severityTone(a.severity), link: a.link || '/alerts' });
  return { count: items.length, items, alertsServed: Array.isArray(st.alerts) };
}

export function bytesText(n) {
  if (!Number.isFinite(n) || n < 0) return '';
  const u = ['B', 'KB', 'MB', 'GB', 'TB'];
  let i = 0;
  let v = n;
  while (v >= 1000 && i < u.length - 1) {
    v /= 1000;
    i += 1;
  }
  return `${v >= 100 || i === 0 ? Math.round(v) : v.toFixed(1)} ${u[i]}`;
}

const OS_BUSY = ['checking', 'downloading', 'installing', 'pending_reboot'];

/** The OS row: version and booted A/B slot, and what the update service is doing. `null`: not served. */
export function osRow(st) {
  const o = st.os;
  if (!o) return null;
  const where = [o.version ? `v${o.version}` : null, o.booted_slot ? `slot ${o.booted_slot}` : null].filter(Boolean).join(' · ') || 'running';
  if (o.state === 'rolled_back') return { label: 'System', tone: 'bad', value: where, note: 'The last update was rolled back by the health check.' };
  if (OS_BUSY.includes(o.state)) return { label: 'System', tone: 'warn', value: where, note: `Update ${o.state.replace(/_/g, ' ')}.` };
  if (o.available_version) return { label: 'System', tone: 'warn', value: where, note: `Update ${o.available_version} is ready.` };
  return { label: 'System', tone: 'ok', value: where, note: 'Up to date.' };
}

export function storageRow(st) {
  const s = st.storage;
  if (!s || !s.available) return null; // the box has no managed storage: say nothing
  const used = s.used_bytes != null ? (s.total_bytes ? `${bytesText(s.used_bytes)} of ${bytesText(s.total_bytes)}` : `${bytesText(s.used_bytes)} used`) : 'in use';
  if (s.missing > 0) return { label: 'Storage', tone: 'bad', value: used, note: `${plural(s.missing, 'disk is', 'disks are')} missing.` };
  if (s.state && s.state !== 'healthy' && s.state !== 'ok') return { label: 'Storage', tone: 'warn', value: used, note: `State: ${s.state}.` };
  if (s.needs_scrub) return { label: 'Storage', tone: 'warn', value: used, note: 'A data check is due.' };
  return { label: 'Storage', tone: 'ok', value: used, note: s.members > 1 ? `${s.members} disks, healthy.` : 'Healthy.' };
}

export function backupRow(st, now = Date.now() / 1000) {
  if (!st.backups) return null;
  const t = backupsTile(st, now);
  return { label: 'Backups', tone: t.tone, value: t.label, note: t.detail || '' };
}

/** Rows for the "Box health" list; a row whose route the box does not serve is simply absent. */
export function healthRows(st, now = Date.now() / 1000) {
  return [osRow(st), backupRow(st, now), storageRow(st)].filter(Boolean);
}

/** The Files button for this computer (files-webdav, #722; H3): Finder mounts your own Samba share (shown
 * in its sidebar under Locations), or the WebDAV door when the box has no share yet; a Linux file manager
 * opens davs://, Windows opens the SMB share. `platform` is navigator.platform. */
export function filesLabel(platform = '') {
  const p = String(platform).toLowerCase();
  if (p.startsWith('mac')) return { text: 'Open in Finder', title: 'Mounts your files share from the box in Finder; it appears under Locations in the sidebar while mounted. Sign in with your SMB password (Files, Network shares, on the box). With no share turned on yet it uses the web door and an app password instead.' };
  if (p.startsWith('win')) return { text: 'Open in Explorer', title: "Opens the box's file share (SMB) in File Explorer." };
  return { text: 'Open in Files', title: 'Opens your files from the box in your file manager (davs://). Sign in with an app password from the box.' };
}

// ---- connection path (src-tauri/src/path.rs; Lane H1) ----

/** True when the box can be reached some other way than the home network. */
export function hasAwayPath(b) {
  return Boolean(b && (b.mesh_url || b.domain_url || b.relay_url));
}

const ROUTE_BADGES = {
  lan: { text: 'Home network', title: 'Reached on your home network. The certificate is pinned.', tone: 'ok' },
  mesh: { text: 'Mesh', title: "Reached away from home through your box's own mesh. The certificate is pinned.", tone: 'warn' },
  domain: { text: 'Your domain', title: "Reached away from home through your own domain. The app still talks only to your box's own certificate.", tone: 'warn' },
  relay: { text: 'Relay', title: "Reached away from home through your own relay. The app still talks only to your box's own certificate.", tone: 'warn' },
};

/** The badge for the path in use, or null for a box with a single path (only its home address). */
export function pathBadge(b) {
  if (!hasAwayPath(b)) return null;
  return ROUTE_BADGES[b.route] || ROUTE_BADGES.lan;
}

/** The choices and which is selected: auto, home network, mesh, and the domain and relay when the box has them. */
export function pathChoices(b) {
  const now = (b && b.path_pref) || 'auto';
  return [
    { id: 'auto', text: 'Auto', title: 'Home network first, then the mesh, then your domain, then your relay: the first that answers.' },
    { id: 'lan', text: 'Home', title: 'Only the home network.' },
    { id: 'mesh', text: 'Mesh', title: "Only your box's own mesh." },
    b && b.domain_url ? { id: 'domain', text: 'Domain', title: 'Only your own domain.' } : null,
    b && b.relay_url ? { id: 'relay', text: 'Relay', title: 'Only your own relay.' } : null,
  ]
    .filter(Boolean)
    .map((c) => ({ ...c, selected: c.id === now }));
}

/**
 * The four steps to join this computer to the box's own mesh (src-tauri/src/meshjoin.rs), from what the box
 * reports (`mesh_info`). `next` is the one step to act on now; `null` when this computer is already on the mesh.
 */
export function meshSteps(info) {
  if (!info) return null;
  if (info.mesh !== 'on') {
    return { next: null, off: true, text: 'The mesh is off on your box. An owner turns it on in Network, Mesh; then this computer can join.' };
  }
  const online = (info.devices || []).filter((d) => d.online);
  const ready = (info.ready || [])[0] || null;
  const builtin = Boolean(info.builtin);
  const hasClient = builtin || Boolean(info.client_found);
  return {
    next: !hasClient ? 'client' : ready ? 'connect' : 'ask',
    ready,
    devices: info.devices || [],
    onMesh: online.length > 0,
    controlDown: info.control !== 'up',
    steps: [
      { id: 'trust', text: '1. Trust your box', detail: builtin ? "Opens your box's certificate; install it once in System Settings so this computer trusts your box's mesh coordinator." : "Opens your box's certificate; install it once in System Settings so the Tailscale app trusts your box." },
      builtin
        ? { id: 'client', text: '2. Mesh client', detail: 'Built into this app. No Tailscale app and no account: it talks only to your own box.', done: true }
        : { id: 'client', text: '2. Tailscale app', detail: info.client_found ? 'Installed.' : 'Install the free, open-source Tailscale app. No Tailscale account: it signs in to your own box.', done: Boolean(info.client_found) },
      { id: 'ask', text: '3. Ask your box', detail: ready ? 'Approved. The key is waiting for you.' : 'Files a request; an owner approves it on the box, the phone or Needs you here.', done: Boolean(ready) },
      { id: 'connect', text: '4. Connect', detail: builtin ? "Joins this app's built-in mesh client to your box with the one-time key. The key is never shown." : 'Signs the Tailscale app in to your box with the one-time key. The key is never shown.' },
    ],
  };
}

/**
 * The Settings row for the built-in mesh client (src-tauri/src/meshd.rs), from `meshd_status` and the saved
 * boxes. Real state only: `off` until the sidecar runs. `box` is the box the switch acts on: the one the
 * client runs for, else the one it is switched on for, else the first box that joined the mesh with it.
 * The switch is disabled when there is nothing it could start.
 */
export function meshdRow(status, boxes) {
  const list = boxes || [];
  if (!list.length) return { state: 'unpaired', text: 'Not paired. Pair a box first; then this computer can join its mesh.', tone: '', on: false, disabled: true, box: null };
  if (!status || !status.bundled) return { state: 'absent', text: 'This build has no built-in mesh client.', tone: '', on: false, disabled: true, box: null };
  const box = list.find((b) => b.id === status.box_id) || list.find((b) => b.meshd_on) || list.find((b) => b.mesh_control) || null;
  if (!box || !box.mesh_control) {
    return { state: 'not_joined', text: "Off. Join your box's mesh first: Away from home, Ask your box, then Connect.", tone: '', on: false, disabled: true, box };
  }
  const name = (box.status && box.status.name) || box.name;
  const running = status.box_id === box.id;
  const st = running ? status.state : 'off';
  const on = running && st !== 'off' && st !== 'stopped' && st !== 'error';
  const words = {
    off: { text: 'Off.', tone: '' },
    stopped: { text: 'Off. The mesh client stopped.', tone: '' },
    starting: { text: `Connecting to ${name}…`, tone: 'warn' },
    connecting: { text: `Connecting to ${name}…`, tone: 'warn' },
    needs_key: { text: `${name} needs to let this computer on again: Away from home, Ask your box, then Connect.`, tone: 'warn' },
    connected: { text: `Connected to ${name}${status.ip ? ` (${status.ip})` : ''}.`, tone: 'ok' },
    error: { text: `Error: ${errorText(status.reason || 'meshd_start_failed')}`, tone: 'bad' },
  };
  const w = words[st] || words.off;
  return { state: st, text: w.text, tone: w.tone, on, disabled: false, box };
}

/** What the approve step tells the person about the Mac check, from `deep_get`. null: nothing to say (an older build, or no check on this system). */
export function touchIdNote(deep) {
  if (!deep || !deep.touch_id) return null;
  return deep.allow_password
    ? 'When you confirm, your Mac will ask for Touch ID (or your Mac password). Nothing is sent before that.'
    : 'When you confirm, your Mac will ask for Touch ID. Nothing is sent before that.';
}
