// SPDX-License-Identifier: Apache-2.0
// Fixture stand-in for window.__TAURI__ so the popover can be previewed in a browser.
// Scenes: update, status, calm, down, pair-error, approval, approval-passkey, inbox, manage.
// The status fixture uses the shape the Rust core returned from a local dev gateway
// (pending action requested by the Hermes agent); nodes, updates and backups are fixture
// values, because a dev gateway without NATS reports no nodes and the update and backup
// routes are not served yet.
(() => {
  const q = new URLSearchParams(location.search);
  const scene = q.get('scene') || 'status';
  if (q.get('theme')) document.documentElement.dataset.theme = q.get('theme');
  // Same size as the tray window (tauri.conf.json), whatever the browser window is.
  const frame = document.createElement('style');
  frame.textContent = 'html,body{width:380px;height:640px;overflow:hidden} .shell{height:640px}';
  document.head.append(frame);
  const now = Math.floor(Date.now() / 1000);
  const status = {
    box_id: 'a1b2c3d4e5f6', reachable: true, error: null, name: 'Home box', version: '0.1.0',
    nodes_total: 3, nodes_online: 3,
    pending: [
      { id: 'e104c3e9', kind: 'app.install', target: 'home-assistant', requested_by: 'hermes', expires_at: '2026-11-20T00:00:00Z', risk: 'sensitive' },
    ],
    me: { id: 'person:owner', kind: 'person', role: 'owner', passkeys: 0, can_approve: true },
    // §12.14 inbox items (fixture values; links are dashboard paths, as the notify branch writes them).
    inbox: [
      { id: 'ntf_01', severity: 'critical', topic: 'backups', title: 'Backup failing', body: 'The USB disk is full. The last good backup is 26 hours old.', link: '/backups', action_id: null, created_at: new Date((now - 600) * 1000).toISOString(), read_at: null },
      { id: 'ntf_02', severity: 'info', topic: 'approvals', title: 'hermes asks to install home-assistant', body: '', link: '/approvals/e104c3e9', action_id: 'e104c3e9', created_at: new Date((now - 120) * 1000).toISOString(), read_at: null },
    ],
    // Preview fixtures for the routes added with the companion parity work (shapes from api.rs parse_*).
    alerts: [
      { id: 'alr_01', severity: 'critical', title: 'Backup disk is almost full', state: 'open', link: '/backups' },
      { id: 'alr_02', severity: 'warning', title: 'Photos app restarted twice today', state: 'open', link: '/alerts' },
    ],
    os: { version: '0.4.1', booted_slot: 'A', state: 'idle', available_version: '0.4.2', nodes: 1 },
    storage: { available: true, state: 'healthy', used_bytes: 412e9, total_bytes: 2e12, members: 2, missing: 0, needs_scrub: false },
    updates: { nodes_reporting: 3, available: 1, security: false },
    backups: { health: 'verified', last_success_at: new Date((now - 3 * 3600) * 1000).toISOString() },
    mode: 'calm',
    fetched_at: now - 4,
  };
  const boxes = {
    status: [{ id: 'a1b2c3d4e5f6', name: 'Home box', url: 'https://onemind.local:8080', insecure: false, has_token: true, status }],
    calm: [{ id: 'a1b2c3d4e5f6', name: 'Home box', url: 'https://onemind.local:8080', insecure: false, has_token: true,
      status: { ...status, pending: [], inbox: [], alerts: null, os: null, storage: null, updates: null, backups: null } }],
    down: [{ id: 'a1b2c3d4e5f6', name: 'Home box', url: 'http://onemind.local:8080', insecure: true, has_token: true,
      status: { ...status, reachable: false, error: 'unreachable', pending: [], fetched_at: now - 200 } }],
  }[scene] || [];
  if (!boxes.length && (scene.startsWith('approval') || scene === 'inbox' || scene === 'manage' || scene === 'update')) boxes.push(...[{ id: 'a1b2c3d4e5f6', name: 'Home box', url: 'https://onemind.local:8443', insecure: false, has_token: true, live: true, status }]);
  if (scene === 'inbox' || scene === 'status') boxes.forEach((b) => (b.live = true));
  const passkey = scene === 'approval-passkey';
  const detail = {
    box_id: 'a1b2c3d4e5f6', id: 'e104c3e9', kind: passkey ? 'backup.restore' : 'app.install', state: 'awaiting_approval',
    risk: passkey ? 'destructive' : 'sensitive', target: passkey ? 'vaultwarden' : 'home-assistant',
    requested_by: 'agent:hermes-agent', requester_kind: 'agent',
    reason: passkey ? 'Vaultwarden data looks corrupted since 02:00.' : 'You asked for smart-home control; Home Assistant is the app for it.',
    expires_at: new Date((now + 20 * 3600) * 1000).toISOString(),
    params: passkey ? { snapshot_id: 'snap_01JC', scope: { app_id: 'vaultwarden' }, mode: 'portable', target: 'in_place' } : { app_id: 'home-assistant', version: '2026.11.1' },
    plan: passkey
      ? { summary: 'Restore vaultwarden from the 01:00 snapshot, in place.', warnings: ['Vaultwarden is down for about 1 minute.', 'Changes since 01:00 are lost.'], images: [], volumes: 1, nodes: ['3f9c2a1b7d4e'], objects: 4 }
      : { summary: 'Install Home Assistant 2026.11.1 on the hub.', warnings: [], images: ['ghcr.io/home-assistant/home-assistant:2026.11.1'], volumes: 1, nodes: ['3f9c2a1b7d4e'], objects: 6 },
    plan_sha256: 'sha256:9a1e5c0d7b3f2e8a4c6d1b0f9e7a5c3d',
    passkey: passkey ? 'risk' : null,
  };
  const inboxAll = [...status.inbox, { id: 'ntf_00', severity: 'warning', topic: 'updates', title: 'Security update ready', body: 'OneMind OS 0.1.20261112 fixes 2 issues.', link: '/updates', action_id: null, created_at: new Date((now - 86400) * 1000).toISOString(), read_at: new Date((now - 80000) * 1000).toISOString() }];
  const found = [{ name: 'Home box', url: 'http://onemind.local:8080', instance_id: 'demo', via: 'mdns' }];
  let autostart = false;
  const handlers = {
    shortcut_get: () => ({ key: 'Control+Space', active: true }),
    shortcut_set: ({ key }) => ({ key, active: !!key }),
    autostart_get: () => autostart,
    autostart_set: ({ on }) => (autostart = on),
    list_boxes: () => boxes,
    // Scene `update`: an offer is shown; installing does nothing in the preview.
    update_check: () => ({ configured: scene === 'update', channel: 'stable', current: '0.1.0', available: scene === 'update' ? { version: '0.2.0', current: '0.1.0', notes: 'Approvals show the exact plan.\nFixes a tray crash on Windows.', date: null } : null }),
    update_install: () => new Promise(() => {}),
    discover: () => new Promise((r) => setTimeout(() => r(found), 300)),
    pair: () => Promise.reject(scene === 'pair-error' ? 'unauthorized' : 'needs_https'),
    approval: () => detail,
    decide: ({ decision }) => (decision === 'deny' ? { outcome: 'done', state: 'denied', approval: null } : { outcome: 'done', state: 'accepted', approval: 'token' }),
    inbox: () => inboxAll,
    inbox_read: () => null,
    open_link: () => null,
    open_approvals: () => null,
    // Manage view (fixture values; every write only files a request).
    manage_apps: () => [
      { id: 'uptime-kuma', name: 'Uptime Kuma', version: '2.0.2', status: 'installed', options: ['app.stop', 'app.restart', 'app.update', 'app.remove'] },
      { id: 'ollama', name: 'Ollama', version: '0.5.1', status: 'stopped', options: ['app.start', 'app.remove'] },
    ],
    manage_plan: ({ appId, kind }) => ({
      app_id: appId, kind, risk: 'write', verdict: 'needs_approval', reason: null,
      summary: `${kind.replace('app.', '')} ${appId}. It is down for about a minute.`, warnings: ['Open sessions are dropped.'],
      from_version: kind === 'app.update' ? '2.0.2' : null, to_version: kind === 'app.update' ? '2.0.3' : null, volumes: 1, plan_sha256: 'sha256:fixture',
    }),
    manage_request: () => ({ id: 'act-77', state: 'awaiting_approval' }),
    manage_backups: () => ({
      health: 'ok', last_success_at: new Date((now - 3 * 3600) * 1000).toISOString(), last_verified_restore_at: new Date((now - 86400) * 1000).toISOString(), next_run_at: null, copies: 2,
      destinations: [{ id: 'dst_0000000000000001', kind: 'usb', label: 'Blue USB disk', primary: true, state: 'online' }],
      runs: [{ id: 'run1', state: 'succeeded', started_at: new Date((now - 3 * 3600) * 1000).toISOString() }],
    }),
    manage_backup_request: () => ({ id: 'act-78', state: 'awaiting_approval' }),
    manage_settings: () => ({
      box_name: 'home', time_zone: 'Europe/Berlin', backup_choice: 'usb', backup_destination_id: 'dst_0000000000000001', saved: true,
      destinations: [{ id: 'dst_0000000000000001', kind: 'usb', label: 'Blue USB disk', primary: true, state: 'online' }],
    }),
    // Top bar (H5a): fixture answers; nothing is stopped or changed in the preview.
    set_mode: ({ mode }) => { status.mode = mode; return null; },
    stop_apply: () => null,
    search_box: ({ q }) => (q.toLowerCase().includes('none') ? [] : [{ title: 'Trip plan', subtitle: 'Notes', app_id: 'notes', link: 'onemind://app/notes/open' }]),
    open_hub_link: () => null,
    manage_settings_save: ({ body }) => ({ ...body, saved: true, destinations: [] }),
  };
  window.__TAURI__ = {
    core: { invoke: async (cmd, args) => (handlers[cmd] ? handlers[cmd](args) : null) },
    event: { listen: async () => () => {} },
  };
  if (scene.startsWith('approval') || scene === 'inbox') {
    // Open the card or the inbox the way a click would.
    window.addEventListener('load', () => setTimeout(() => {
      const label = scene === 'inbox' ? 'See all notifications' : 'Review';
      [...document.querySelectorAll('button')].find((b) => b.textContent === label)?.click();
    }, 500));
  }
  if (scene === 'manage') {
    window.addEventListener('load', () => setTimeout(() => {
      [...document.querySelectorAll('button')].find((b) => b.textContent === 'Manage…')?.click();
    }, 500));
  }
  if (scene === 'pair-error') {
    // After load, type a token and press Pair so the error state is visible.
    window.addEventListener('load', () => setTimeout(() => {
      const inputs = document.querySelectorAll('input');
      const tok = [...inputs].find((i) => i.type === 'password');
      if (tok) { tok.value = 'x'; tok.dispatchEvent(new Event('input')); }
      [...document.querySelectorAll('button')].find((b) => b.textContent === 'Pair')?.click();
      setTimeout(() => { const m = document.getElementById('view'); m.scrollTop = m.scrollHeight; }, 300);
    }, 700));
  }
})();
