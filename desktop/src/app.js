// SPDX-License-Identifier: Apache-2.0
// Tray popover. Every call goes to a Rust command; this page has no network, file or shell
// permission of its own (see src-tauri/capabilities/default.json). Text from the box is
// only ever set with textContent, never parsed as HTML.

import {
  actionTitle,
  ago,
  approvalsTile,
  backupsTile,
  confirmText,
  errorText,
  filesLabel,
  expiresText,
  footText,
  hasAwayPath,
  healthRows,
  isInsecureAddress,
  itemAge,
  meshSteps,
  meshdRow,
  needsYou,
  nodesTile,
  outcomeText,
  outcomeTone,
  passkeyNote,
  pathBadge,
  pathChoices,
  reasonLabel,
  requesterText,
  riskInfo,
  severityTone,
  shortHash,
  updateNote,
  touchIdNote,
  updateStrip,
  updatesTile,
} from './format.js';
import { barModel, controlError, nextBox, STOP_DEFAULT, STOP_DURATIONS, STOP_SCOPES, stopConsequence } from './controls.js';
import { acceleratorFromEvent, shortcutError, shortcutLabel } from './shortcut.js';
import { applyLook, boxLook, cleanDevice, DEVICE_KEY, TEXT_SCALES } from './look.js';
import { backupHealth, backupPlan, CHOICES, destinationsFor, filedText, isOwner, lifecycleLabel, planCard, settingsProblem } from './manage.js';
import { dictationCard } from './dictation.js';

const tauri = window.__TAURI__;
const invoke = (cmd, args) => tauri.core.invoke(cmd, args);
const $ = (id) => document.getElementById(id);
const view = $('view');

// Update strip: the last `update_check` result, and whether an install was clicked.
let update = null;
let updating = false;
let updateError = '';

let mode = 'home'; // home | add | approval | inbox | manage
let boxes = [];
let found = [];
let searching = false;
let pairing = { url: '', token: '', insecure: false, error: '', busy: false };
// Join by link or typed code (issue #717): the CA is pinned and the tokens go to the keychain.
const JOIN_EMPTY = { link: '', code: '', address: '', ca: '', username: '', password: '', totp: '', enrolCode: '', typed: false, error: '', busy: false };
let joining = { ...JOIN_EMPTY };
// Approval card: { boxId, actionId, detail, error, busy, result, confirm: '' | 'approve' | 'deny', reason }
let card = null;
// Inbox: { boxId, items: null | [...], error, loading }
let inbox = null;
// Manage: { boxId, tab, data: {apps, backups, settings}, plan, form, notice, error, busy, denied }
let manage = null;
// The top bar (controls.js): which box it acts on, the open drawer (mode | search | stop), the search, the Stop sheet.
const bar = { i: 0, open: '', query: '', hits: null, busy: false, stop: { ...STOP_DEFAULT }, notice: '' };
// Away from home, per box id: { open, info, error, busy, label } (src-tauri/src/meshjoin.rs).
const away = {};

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'text') el.textContent = v;
    else if (k === 'style') el.style.cssText = v; // CSSOM: allowed under style-src 'self'
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) el.append(kid);
  return el;
}

const ICON = {
  globe: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c2.5 2.7 2.5 15.3 0 18M12 3c-2.5 2.7-2.5 15.3 0 18',
  folder: 'M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM20 20l-4-4',
  stop: 'M8 3h8l5 5v8l-5 5H8l-5-5V8z',
};
function icon(name) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  const p = document.createElementNS(ns, 'path');
  p.setAttribute('d', ICON[name]);
  svg.append(p);
  return svg;
}

function tile(t) {
  return h('div', { class: `tile ${t.tone}` }, h('div', { class: 'v', text: t.value }), h('div', { class: 'l', text: t.label }), t.detail ? h('div', { class: 'd', text: t.detail }) : null);
}

function back() {
  mode = 'home';
  card = null;
  inbox = null;
  manage = null;
  load();
}

// ---- home: one card per box ----

function inboxSection(b, st) {
  if (!st.inbox) return null; // this box keeps no inbox for this token: say nothing rather than "all clear"
  const unread = st.inbox;
  return h(
    'div',
    {},
    h('div', { class: 'section-title', text: unread.length ? `Notifications · ${unread.length} unread` : 'Notifications' }),
    unread.length
      ? h(
          'div',
          { class: 'pending' },
          unread.slice(0, 3).map((it) =>
            h(
              'button',
              { class: 'inbox-item compact unread', onclick: () => openItem(b.id, it) },
              h('span', { class: `dot ${severityTone(it.severity)}` }),
              h('span', { class: 'what', text: it.title || 'New notification' }),
            ),
          ),
        )
      : null,
    h('button', { class: 'link small', text: unread.length ? 'See all notifications' : 'No unread notifications · see all', onclick: () => openInbox(b.id) }),
  );
}

// "Needs you": approvals and open alerts in one list. Each part hides when the box does not serve its route.
function needsSection(b, st) {
  const n = needsYou(st);
  const nodes = [h('div', { class: 'section-title', text: n.count ? `Needs you · ${n.count}` : 'Needs you' })];
  if (!n.count) {
    nodes.push(h('div', { class: 'note', text: n.alertsServed ? 'Nothing needs you right now.' : 'No approvals waiting.' }));
    return h('div', {}, nodes);
  }
  nodes.push(
    h(
      'div',
      { class: 'pending' },
      n.items.slice(0, 5).map((it) =>
        h(
          'div',
          { class: 'pending-item' },
          h('div', {}, h('div', { class: 'what', text: it.title }), h('div', { class: 'who' }, h('span', { class: `dot ${it.tone === 'agent' ? 'neutral' : it.tone}` }), ` ${it.sub}`)),
          it.kind === 'approval'
            ? h('button', { class: 'btn small', text: 'Review', onclick: () => openApproval(b.id, it.id) })
            : h('button', { class: 'btn small', text: 'Open', title: 'Opens this alert on the dashboard', onclick: () => run('open_link', { id: b.id, link: it.link }) }),
        ),
      ),
    ),
    n.count > 5 ? h('div', { class: 'note', text: `${n.count - 5} more on the dashboard.` }) : null,
    h('div', { class: 'note', style: 'margin-top:6px', text: 'Review shows the exact plan first. A notification never approves anything.' }),
  );
  return h('div', { 'data-needs': '1' }, nodes);
}

function healthSection(st) {
  const rows = healthRows(st);
  if (!rows.length) return '';
  return h(
    'div',
    {},
    h('div', { class: 'section-title', text: 'Box health' }),
    h(
      'div',
      { class: 'pending' },
      rows.map((r) =>
        h('div', { class: 'pending-item' }, h('div', {}, h('div', { class: 'what', text: `${r.label} · ${r.value}` }), r.note ? h('div', { class: 'who', text: r.note }) : null), h('span', { class: `dot ${r.tone}` })),
      ),
    ),
  );
}

function pathBadgeEl(b) {
  const p = pathBadge(b);
  return p ? h('span', { class: `badge ${p.tone}`, title: p.title, text: p.text }) : null;
}

function pathPicker(b) {
  if (!hasAwayPath(b)) return null;
  return h(
    'div',
    { class: 'actions', style: 'margin-top:8px' },
    pathChoices(b).map((c) =>
      h('button', { class: c.selected ? 'btn primary' : 'btn', title: c.title, 'aria-pressed': String(c.selected), onclick: async () => { await run('set_path', { id: b.id, pref: c.id }); await load(); } }, c.text),
    ),
  );
}

async function loadMesh(id) {
  const a = away[id];
  a.busy = true;
  a.error = '';
  render();
  try {
    a.info = await invoke('mesh_info', { id });
  } catch (e) {
    a.error = errorText(String(e));
  }
  a.busy = false;
  render();
}

async function meshDo(id, cmd, args, after) {
  const a = away[id];
  a.busy = true;
  a.error = '';
  render();
  try {
    await invoke(cmd, { id, ...args });
    if (after) toast(after);
  } catch (e) {
    a.error = errorText(String(e));
  }
  a.busy = false;
  await loadMesh(id);
  if (cmd === 'mesh_connect') await load(); // the box now carries its mesh address for the Mesh row
}

// Away from home: the box's own mesh, joined with the Tailscale app pointed at the box (no Tailscale account).
function awaySection(b) {
  if (!b.ca_der) return null;
  const a = away[b.id];
  if (!a || !a.open) {
    return h('button', {
      class: 'btn',
      style: 'margin-top:8px;width:100%',
      title: "Keep using this box when you leave home: join your box's own mesh",
      text: 'Away from home…',
      onclick: () => {
        away[b.id] = { open: true, info: null, error: '', busy: false, label: 'My computer' };
        loadMesh(b.id);
      },
    });
  }
  const m = meshSteps(a.info);
  const el = h('div', { class: 'pending', 'aria-label': 'Away from home' }, h('div', { class: 'section-title', text: 'Away from home' }));
  el.append(h('div', { class: 'who', text: 'Paths, tried in order: home network, then your box\'s own mesh, then your domain, then your relay. Every path checks your box\'s certificate.' }));
  if (a.busy && !a.info) el.append(h('div', { class: 'who', text: 'Checking…' }));
  if (a.error) el.append(h('div', { class: 'error', role: 'alert', text: a.error }));
  if (m && m.off) el.append(h('div', { class: 'who', text: m.text }));
  if (m && !m.off) {
    if (m.onMesh) el.append(h('div', { class: 'what', text: `This computer is on your box's mesh (${m.devices.filter((d) => d.online).map((d) => d.label).join(', ')}).` }));
    if (m.controlDown) el.append(h('div', { class: 'who', text: "Your box's mesh coordinator is not answering right now. Joining waits until it does." }));
    for (const st of m.steps) {
      el.append(h('div', { class: 'pending-item' }, h('div', {}, h('div', { class: 'what', text: st.text }), h('div', { class: 'who', text: st.detail })), h('span', { class: `dot ${st.done ? 'ok' : ''}` })));
    }
    const row = h('div', { class: 'row' });
    row.append(h('button', { class: 'btn', text: 'Trust your box', disabled: a.busy, onclick: () => meshDo(b.id, 'mesh_trust', {}, 'Opened. Install it in System Settings, then come back.') }));
    if (m.next === 'ask' || m.next === 'client') {
      const label = h('input', { type: 'text', value: a.label, maxlength: '40', 'aria-label': 'Name for this computer', oninput: (ev) => { a.label = ev.target.value; } });
      row.append(label, h('button', { class: 'btn primary', text: 'Ask your box', disabled: a.busy || m.next === 'client', onclick: () => meshDo(b.id, 'mesh_request', { label: a.label }, 'Asked. An owner approves it; then press Connect here.') }));
    }
    if (m.next === 'connect') {
      row.append(h('button', { class: 'btn primary', text: `Connect ${m.ready.label}`, disabled: a.busy, onclick: () => meshDo(b.id, 'mesh_connect', { actionId: m.ready.action_id }, "Connected. This computer now reaches your box through your box's own mesh.") }));
    }
    el.append(row);
  }
  el.append(h('button', { class: 'link small', text: 'Close', onclick: () => { away[b.id].open = false; render(); } }));
  return el;
}

function boxCard(b) {
  const st = b.status;
  const online = st && st.reachable;
  const sub = h(
    'div',
    { class: 'box-sub' },
    h('span', { class: `dot ${st ? (online ? 'ok' : 'bad') : ''}` }),
    h('span', { text: !st ? 'Checking…' : online ? `Online${st.version ? ` · v${st.version}` : ''}` : 'Not reachable' }),
    b.live && online ? h('span', { class: 'badge', title: 'Changes on the box arrive within seconds.', text: 'Live' }) : null,
    pathBadgeEl(b),
    b.insecure ? h('span', { class: 'badge warn', title: 'This box is paired over plain HTTP.', text: 'Not encrypted' }) : null,
  );
  const el = h('section', { class: 'card' }, h('div', { class: 'box-head' }, h('div', {}, h('div', { class: 'box-name', text: (st && st.name) || b.name }), sub)));

  const picker = pathPicker(b);
  if (picker) el.append(picker);
  if (st && !online) el.append(h('div', { class: 'error', style: 'margin-top:12px', text: errorText(st.error) }));
  if (st && online) {
    el.append(h('div', { class: 'tiles' }, tile(nodesTile(st)), tile(approvalsTile(st)), tile(updatesTile(st)), tile(backupsTile(st))));
    el.append(needsSection(b, st), healthSection(st));
    el.append(inboxSection(b, st) || '');
  }
  el.append(
    h(
      'div',
      { class: 'actions' },
      h('button', { class: 'btn primary', title: 'The dashboard in its own window, over the pinned connection (Control+Space from any app asks, Command+K opens the command bar, Option+1 to 9 switch Spaces)', onclick: () => run('open_hub', { id: b.id }) }, icon('globe'), 'Open hub'),
      h('button', { class: 'btn', title: 'The dashboard in your browser. Passkey approvals always happen there.', onclick: () => run('open_dashboard', { id: b.id }) }, 'In browser'),
      h('button', { class: 'btn', title: filesLabel(navigator.platform).title, onclick: () => run('open_files', { id: b.id }) }, icon('folder'), filesLabel(navigator.platform).text),
    ),
  );
  if (online) {
    const own = isOwner(st);
    el.append(
      h('div', { class: 'section-title', text: 'Quick requests' }),
      h(
        'div',
        { class: 'row' },
        h('button', { class: 'btn', text: 'Restart an app…', title: 'Shows the plan first, then asks an owner', disabled: own === false, onclick: () => openManage(b.id, 'apps') }),
        st.backups ? h('button', { class: 'btn', text: 'Back up now…', title: 'Shows the plan first, then asks an owner', disabled: own === false, onclick: () => openManage(b.id, 'backups', 'run') }) : null,
      ),
    );
  }
  if (online) el.append(h('button', { class: 'btn', style: 'margin-top:8px;width:100%', title: 'Apps, backups and box settings. Every change is a request an owner approves.', text: 'Manage…', onclick: () => openManage(b.id) }));
  if (online) el.append(awaySection(b) || '');
  el.append(
    h(
      'div',
      { class: 'box-sub', style: 'margin-top:10px;justify-content:space-between' },
      h('span', { text: st ? `Checked ${ago(st.fetched_at)}` : '' }),
      h('button', {
        class: 'link small',
        text: 'Remove',
        title: 'Forget this box and delete its token from the keychain',
        onclick: async (ev) => {
          // Two clicks: the first arms, the second removes.
          if (!ev.currentTarget.dataset.armed) {
            ev.currentTarget.dataset.armed = '1';
            ev.currentTarget.textContent = 'Click again to remove';
            return;
          }
          await run('remove_box', { id: b.id });
          await load();
        },
      }),
    ),
  );
  return el;
}

function updateCard() {
  const u = updateStrip(update);
  if (!u) {
    const note = updateNote(update);
    return note ? h('div', { class: 'box-sub', style: 'margin:0 4px 8px', 'aria-label': 'App updates', text: note }) : null;
  }
  return h(
    'section',
    { class: 'card update-strip', 'aria-label': 'App update' },
    h('div', { class: 'box-name', text: u.title }),
    h('div', { class: 'box-sub', text: u.detail }),
    u.notes ? h('div', { class: 'update-notes', text: u.notes }) : null,
    updateError ? h('div', { class: 'error', role: 'alert', text: errorText(updateError) }) : null,
    h('button', {
      class: 'btn primary small',
      disabled: updating,
      text: updating ? 'Installing…' : u.action,
      // The only way an update is installed: this click. The app restarts when it is done.
      onclick: async () => {
        updating = true;
        updateError = '';
        render();
        try {
          await invoke('update_install');
        } catch (e) {
          updateError = String(e);
          updating = false;
          render();
        }
      },
    }),
  );
}

async function checkUpdate() {
  try {
    update = await invoke('update_check');
  } catch {
    update = null; // offline or a bad manifest: stay quiet, the next check is in six hours
  }
  if (mode === 'home') render();
}

// Launch at login: opt-in, off until the person turns it on. The OS holds the setting, not this app.
let autostart = null; // null until read; the row is hidden if the OS call fails
async function loadAutostart() {
  try {
    autostart = await invoke('autostart_get');
  } catch {
    autostart = null;
  }
  if (mode === 'home') render();
}

// Dictation anywhere: off until the person turns it on. The card shows only what this Mac and the box report.
let dictation = null; // null until read; the card stays hidden if the call fails
let dictationError = '';
async function loadDictation() {
  try {
    dictation = await invoke('dictation_state');
  } catch {
    dictation = null;
  }
  if (mode === 'home') render();
}

// Touch ID for approvals (biometric.rs): the Mac asks at the moment of approving. The owner may let the Mac password
// stand in; that is off by default, and changing it asks for a check first.
let deep = null; // null until read, or when this build has no such command
async function loadDeep() {
  try {
    deep = await invoke('deep_get');
  } catch {
    deep = null;
  }
  if (mode === 'home') render();
}

function dictationCardView() {
  if (dictation === null || !boxes.length) return null;
  const c = dictationCard(dictation);
  const set = async (enabled) => {
    dictationError = '';
    try {
      await invoke('dictation_set', { enabled, shortcut: dictation.shortcut });
    } catch (e) {
      dictationError = e === 'shortcut_unavailable' ? 'Another app already uses that key.' : errorText(String(e));
    }
    await loadDictation();
    render();
  };
  return h(
    'section',
    { class: 'card', 'aria-label': 'Dictation' },
    h('div', { class: 'box-name', text: 'Dictation' }),
    h('div', { class: 'box-sub', text: c.status }),
    h(
      'label',
      { class: 'check', style: 'display:flex;gap:8px;align-items:center;margin:8px 0' },
      h('input', { type: 'checkbox', checked: dictation.enabled, onchange: (ev) => set(ev.currentTarget.checked) }),
      h('span', { class: 'note', text: 'Type with my voice in any app' }),
    ),
    dictation.enabled ? h('div', { class: 'box-sub', text: c.howTo }) : null,
    c.needsAccessibility
      ? h(
          'div',
          { class: 'note' },
          h('div', { text: c.accessibilityWhy }),
          h('button', { class: 'btn small', text: 'Open Accessibility settings', onclick: () => run('dictation_open_accessibility') }),
        )
      : null,
    dictationError ? h('div', { class: 'error', role: 'alert', text: dictationError }) : null,
    ...c.models.map((m) =>
      h(
        'div',
        { class: 'box-sub', style: 'display:flex;justify-content:space-between;gap:8px;align-items:center' },
        h('span', { text: `${m.label} · ${m.detail}` }),
        m.canUse ? h('button', { class: 'btn small', text: 'Use', onclick: async () => { await run('dictation_model', { id: m.id }); await loadDictation(); render(); } }) : null,
      ),
    ),
    c.kit && c.models.some((m) => m.detail.includes('not installed'))
      ? h('div', { class: 'note', text: `Models come in the ${c.kit} from Market on your box, not with the base system.` })
      : null,
  );
}

function deepRow() {
  if (!deep || !deep.touch_id) return '';
  return h(
    'label',
    { class: 'check', style: 'display:flex;gap:8px;align-items:center;margin:12px 4px 0' },
    h('input', {
      type: 'checkbox',
      checked: deep.allow_password,
      onchange: async (ev) => {
        const want = ev.currentTarget.checked;
        const got = await run('deep_set', { allowPassword: want });
        if (got) deep = got;
        render();
      },
    }),
    h('span', { class: 'note', text: 'Allow my Mac password when Touch ID is not available (approvals)' }),
  );
}

// The built-in mesh client (src-tauri/src/meshd.rs): one row, real state only, and a switch.
let meshd = null; // meshd_status; null until read, or when this build has no such command
let meshdBusy = false;
let meshdError = '';

async function loadMeshd() {
  try {
    meshd = await invoke('meshd_status');
  } catch {
    meshd = null;
  }
  if (mode === 'home' || mode === 'add') render();
}

function meshdRowEl() {
  if (meshd === null) return '';
  const r = meshdRow(meshd, boxes);
  return h(
    'div',
    { class: 'check', 'aria-label': 'Mesh', style: 'display:flex;gap:8px;align-items:center;margin:12px 4px 0' },
    h('input', {
      type: 'checkbox',
      role: 'switch',
      'aria-label': 'Built-in mesh',
      checked: r.on,
      disabled: r.disabled || meshdBusy,
      onchange: async (ev) => {
        const want = ev.currentTarget.checked;
        meshdBusy = true;
        meshdError = '';
        render();
        try {
          meshd = await invoke('meshd_set', { id: r.box.id, on: want });
        } catch (e) {
          meshdError = errorText(String(e));
        }
        meshdBusy = false;
        render();
      },
    }),
    h('span', {}, h('span', { class: 'note', text: 'Mesh (built in): ' }), h('span', { class: `note ${r.tone}`, text: meshdError || r.text })),
  );
}

function autostartRow() {
  if (autostart === null) return '';
  return h(
    'label',
    { class: 'check', style: 'display:flex;gap:8px;align-items:center;margin:12px 4px 0' },
    h('input', {
      type: 'checkbox',
      checked: autostart,
      onchange: async (ev) => {
        const want = ev.currentTarget.checked;
        const got = await run('autostart_set', { on: want });
        autostart = got === undefined ? !want : got;
        render();
      },
    }),
    h('span', { class: 'note', text: 'Start OneMind when I log in' }),
  );
}

// ---- top bar: box and path, mode, Needs you, search, Stop (controls.js, H5a) ----

function barBox() {
  if (bar.i >= boxes.length) bar.i = 0;
  return boxes[bar.i];
}

function drawer(name) {
  bar.open = bar.open === name ? '' : name;
  bar.notice = '';
  render();
  if (bar.open === 'search') setTimeout(() => $('bar-search')?.focus(), 0);
}

async function barDo(fn) {
  bar.busy = true;
  bar.notice = '';
  render();
  try {
    await fn();
  } catch (e) {
    bar.notice = controlError(String(e)) || errorText(String(e));
  }
  bar.busy = false;
  render();
}

async function doSearch(b) {
  const q = bar.query.trim();
  if (!q) {
    bar.hits = null;
    return render();
  }
  await barDo(async () => {
    bar.hits = await invoke('search_box', { id: b.id, q });
  });
  $('bar-search')?.focus();
}

function modeDrawer(b, m) {
  return h(
    'div',
    { class: 'drawer', role: 'group', 'aria-label': 'Mode' },
    m.choices.map((c) =>
      h('button', {
        class: c.selected ? 'btn small primary' : 'btn small',
        'aria-pressed': String(c.selected),
        disabled: bar.busy,
        text: c.text,
        onclick: () =>
          barDo(async () => {
            await invoke('set_mode', { id: b.id, mode: c.id });
            bar.open = '';
            await load();
          }),
      }),
    ),
    h('div', { class: 'note', text: 'Omni needs your passkey: set it on the hub.' }),
  );
}

function searchDrawer(b) {
  const input = h('input', {
    id: 'bar-search',
    type: 'search',
    placeholder: 'Search your box',
    'aria-label': 'Search your box',
    value: bar.query,
    oninput: (ev) => (bar.query = ev.currentTarget.value),
    onkeydown: (ev) => {
      if (ev.key === 'Enter') doSearch(b);
    },
  });
  const hits = bar.hits;
  return h(
    'div',
    { class: 'drawer' },
    h('div', { class: 'row' }, input, h('button', { class: 'btn small', disabled: bar.busy, text: 'Search', onclick: () => doSearch(b) })),
    hits && !hits.length ? h('div', { class: 'note', text: `Nothing on your box matches "${bar.query.trim()}".` }) : null,
    hits && hits.length
      ? h(
          'div',
          { class: 'pending' },
          hits.map((x) =>
            h(
              'button',
              { class: 'inbox-item compact', title: 'Opens in the hub window', onclick: async () => { await run('open_hub_link', { id: b.id, link: x.link }); } },
              h('span', { class: 'what', text: x.title }),
              x.subtitle ? h('span', { class: 'who', text: x.subtitle }) : null,
            ),
          ),
        )
      : null,
  );
}

function stopDrawer(b) {
  const s = bar.stop;
  const pick = (key, list) =>
    h(
      'div',
      { class: 'row', role: 'group' },
      list.map((c) => h('button', { class: s[key] === c.id ? 'btn small primary' : 'btn small', 'aria-pressed': String(s[key] === c.id), text: c.text, onclick: () => { s[key] = c.id; render(); } })),
    );
  return h(
    'div',
    { class: 'drawer stop-sheet', role: 'alertdialog', 'aria-label': 'Stop' },
    h('div', { class: 'what', text: 'Stop what?' }),
    pick('scope', STOP_SCOPES),
    h('div', { class: 'what', text: 'For how long?' }),
    pick('duration', STOP_DURATIONS),
    h('div', { class: 'note', text: stopConsequence(s.scope, s.duration) }),
    h(
      'div',
      { class: 'row' },
      h('button', {
        class: 'btn small danger',
        disabled: bar.busy,
        text: bar.busy ? 'Stopping…' : 'Stop now',
        onclick: () =>
          barDo(async () => {
            await invoke('stop_apply', { id: b.id, scope: s.scope, duration: s.duration });
            bar.open = '';
            bar.stop = { ...STOP_DEFAULT };
            toast('Stopped. Resume it on the hub (it asks for your passkey).');
          }),
      }),
      h('button', { class: 'btn small', text: 'Cancel', onclick: () => drawer('stop') }),
    ),
  );
}

function controlsBar() {
  const b = barBox();
  if (!b) return null;
  const own = isOwner(b.status);
  const m = barModel(b, own);
  const row = h(
    'div',
    { class: 'bar' },
    h(
      'button',
      { class: 'bar-box', title: boxes.length > 1 ? `${m.pathTitle || m.name}. Click for the next box.` : m.pathTitle || m.name, onclick: () => { bar.i = nextBox(boxes, bar.i); bar.open = ''; render(); } },
      h('span', { class: `dot ${m.dot}`, 'aria-hidden': 'true' }),
      h('span', { class: 'bar-name', text: m.name }),
      m.path ? h('span', { class: 'bar-path', text: m.path }) : null,
    ),
    m.mode
      ? h('button', { class: 'chip', title: m.mode.title, disabled: !m.mode.editable, 'aria-expanded': String(bar.open === 'mode'), text: m.mode.text, onclick: () => drawer('mode') })
      : null,
    h('span', { class: 'bar-fill' }),
    m.needs
      ? h('button', { class: 'pill', title: 'Approvals and alerts waiting for you', text: `Needs you · ${m.needs}`, onclick: () => document.querySelector('[data-needs]')?.scrollIntoView({ block: 'start' }) })
      : null,
    h('button', { class: 'icon-btn', title: 'Search your box', 'aria-label': 'Search', 'aria-expanded': String(bar.open === 'search'), onclick: () => drawer('search') }, icon('search')),
    h('button', { class: 'stop-btn', title: 'Stop: pause agents or physical outputs. Asks first.', 'aria-label': 'Stop', disabled: !m.online, onclick: () => drawer('stop') }, icon('stop'), 'Stop'),
  );
  const open = !m.online ? null : bar.open === 'mode' && m.mode ? modeDrawer(b, m.mode) : bar.open === 'search' ? searchDrawer(b) : bar.open === 'stop' ? stopDrawer(b) : null;
  return h('div', { class: 'bar-wrap' }, row, open, bar.notice ? h('div', { class: 'error', role: 'alert', text: bar.notice }) : null);
}

// The global key (shortcut.js, H2d): opens OneMind from any app. Change it by pressing the new keys.
let shortcut = null; // { key, active }; null until read
let shortcutCapture = false;
let shortcutNote = '';

async function loadShortcut() {
  try {
    shortcut = await invoke('shortcut_get');
  } catch {
    shortcut = null;
  }
  if (mode === 'home') render();
}

async function saveShortcut(key) {
  try {
    shortcut = await invoke('shortcut_set', { key });
    shortcutNote = key && !shortcut.active ? 'The system did not give this key to OneMind.' : '';
  } catch (e) {
    shortcutNote = shortcutError(String(e)) || errorText(String(e));
  }
  shortcutCapture = false;
  render();
}

function shortcutRow() {
  if (!shortcut) return '';
  const label = shortcutLabel(shortcut.key, navigator.platform);
  return h(
    'div',
    { class: 'shortcut-row' },
    h('span', { class: 'note', text: 'Open OneMind from any app' }),
    shortcutCapture
      ? h('span', { class: 'note', text: 'Press the new keys… (Esc cancels)' })
      : h('kbd', { class: shortcut.key && !shortcut.active ? 'kbd bad' : 'kbd', text: label, title: shortcut.key && !shortcut.active ? 'Not active: another app holds this key' : 'The global key' }),
    h('button', { class: 'link small', text: shortcutCapture ? 'Cancel' : 'Change', onclick: () => { shortcutCapture = !shortcutCapture; shortcutNote = ''; render(); } }),
    shortcut.key && !shortcutCapture ? h('button', { class: 'link small', text: 'Off', onclick: () => saveShortcut('') }) : null,
    shortcutNote ? h('div', { class: 'note shortcut-note', role: 'alert', text: shortcutNote }) : null,
  );
}

document.addEventListener(
  'keydown',
  (e) => {
    if (!shortcutCapture) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.key === 'Escape') {
      shortcutCapture = false;
      return render();
    }
    const acc = acceleratorFromEvent(e);
    if (acc) saveShortcut(acc);
    else if (!['Control', 'Alt', 'Shift', 'Meta'].includes(e.key)) {
      shortcutNote = shortcutError('invalid_shortcut');
      render();
    }
  },
  true,
);

// Theme from the box: the look the box serves is applied live; this computer may override the scheme and the
// text size. The override is kept on this computer only (the webview's own storage), never sent to a box.
const darkQuery = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
let device = (() => {
  try {
    return cleanDevice(localStorage.getItem(DEVICE_KEY));
  } catch {
    return cleanDevice(null);
  }
})();

function paintLook() {
  applyLook(document.documentElement, boxLook(boxes.map((b) => b.status)), device, !!(darkQuery && darkQuery.matches));
}
if (darkQuery && darkQuery.addEventListener) darkQuery.addEventListener('change', paintLook);

function setDevice(change) {
  device = cleanDevice({ ...device, ...change });
  try {
    localStorage.setItem(DEVICE_KEY, JSON.stringify(device));
  } catch {
    /* not saved: the choice still applies until the app closes */
  }
  paintLook();
  render();
}

const SCHEME_LABEL = { box: 'Follow my box', system: 'Follow this computer', light: 'Always light', dark: 'Always dark' };
const SIZE_LABEL = { 1: 'Standard', 1.15: 'Large', 1.3: 'Larger' };

function lookRow() {
  const pick = (label, value, options, onchange) =>
    h(
      'label',
      { class: 'look-pick' },
      h('span', { class: 'note', text: label }),
      h(
        'select',
        { onchange: (ev) => onchange(ev.currentTarget.value) },
        options.map(([v, t]) => h('option', { value: String(v), text: t, selected: String(v) === String(value) })),
      ),
    );
  return h(
    'div',
    { class: 'look' },
    h('div', { class: 'section-title', text: 'Look on this computer' }),
    pick('Colours', device.scheme, Object.entries(SCHEME_LABEL), (v) => setDevice({ scheme: v })),
    pick('Text size', device.textScale, TEXT_SCALES.map((n) => [n, SIZE_LABEL[n]]), (v) => setDevice({ textScale: Number(v) })),
  );
}

function homeView() {
  if (!boxes.length) return addView(true);
  return [controlsBar(), updateCard(), ...boxes.map(boxCard), dictationCardView(), meshdRowEl(), deepRow(), lookRow(), autostartRow(), shortcutRow()].filter(Boolean);
}

// ---- approval card ----

async function openApproval(boxId, actionId) {
  mode = 'approval';
  const c = { boxId, actionId, detail: null, error: '', busy: true, result: null, confirm: '', reason: '' };
  card = c;
  render();
  try {
    c.detail = await invoke('approval', { id: boxId, actionId });
  } catch (e) {
    c.error = String(e);
  }
  c.busy = false;
  if (card === c) render();
}

async function decideNow(decision) {
  const c = card;
  c.busy = true;
  render();
  try {
    c.result = await invoke('decide', {
      id: c.boxId,
      actionId: c.actionId,
      decision,
      planSha256: c.detail.plan_sha256 ?? null,
      reason: decision === 'deny' ? c.reason : null,
    });
    // Show what the box holds now: a changed plan, or the decided state.
    c.detail = await invoke('approval', { id: c.boxId, actionId: c.actionId }).catch(() => c.detail);
  } catch (e) {
    c.result = { outcome: 'refused', code: String(e), message: '' };
  }
  c.busy = false;
  c.confirm = '';
  if (card === c) render();
}

function planNodes(d) {
  if (!d.plan) {
    return [h('div', { class: 'note', text: 'This box sent no plan for this request. You decide on the request exactly as filed:' }), h('pre', { class: 'params', text: JSON.stringify(d.params, null, 2) })];
  }
  const p = d.plan;
  const rows = [];
  if (p.images.length) rows.push(['Images', p.images.join(', ')]);
  if (p.volumes) rows.push(['Storage', `${p.volumes} volume${p.volumes === 1 ? '' : 's'}`]);
  if (p.nodes.length) rows.push(['Machines', p.nodes.join(', ')]);
  if (p.objects) rows.push(['Objects', String(p.objects)]);
  if (d.plan_sha256) rows.push(['Plan', shortHash(d.plan_sha256)]);
  return [
    h('div', { class: 'plan-summary', text: p.summary || 'The box sent a plan without a summary.' }),
    p.warnings.length ? h('ul', { class: 'warnings' }, p.warnings.map((w) => h('li', { text: w }))) : null,
    rows.length ? h('dl', { class: 'facts' }, rows.flatMap(([k, v]) => [h('dt', { text: k }), h('dd', { text: v })])) : null,
  ];
}

function decisionRow(c, d) {
  const disabled = c.busy;
  if (c.confirm === 'deny') {
    const r = h('input', { type: 'text', placeholder: 'Reason (optional, shown to the requester)', value: c.reason, maxlength: '500' });
    r.addEventListener('input', () => (c.reason = r.value));
    return h(
      'div',
      { class: 'stack' },
      r,
      h(
        'div',
        { class: 'row' },
        h('button', { class: 'btn', text: 'Cancel', onclick: () => ((c.confirm = ''), render()) }),
        h('button', { class: 'btn danger', disabled, text: c.busy ? 'Denying…' : 'Confirm deny', onclick: () => decideNow('deny') }),
      ),
    );
  }
  const approve = d.passkey
    ? h('button', { class: 'btn primary', title: "Your passkey is checked on the box's own page", text: 'Approve in browser', onclick: () => run('open_approvals', { id: c.boxId }) })
    : h('button', {
        class: 'btn primary',
        disabled,
        text: c.busy ? 'Approving…' : c.confirm === 'approve' ? 'Confirm approve' : 'Approve…',
        onclick: () => (c.confirm === 'approve' ? decideNow('approve') : ((c.confirm = 'approve'), render())),
      });
  return h(
    'div',
    { class: 'stack' },
    c.confirm === 'approve' ? h('div', { class: 'check', text: confirmText(d) }) : null,
    c.confirm === 'approve' && touchIdNote(deep) ? h('div', { class: 'note', text: touchIdNote(deep) }) : null,
    h('div', { class: 'row' }, h('button', { class: 'btn', disabled, text: 'Deny…', onclick: () => ((c.confirm = 'deny'), render()) }), approve),
  );
}

function approvalView() {
  const c = card;
  const nodes = [h('button', { class: 'link small', text: '← Back', onclick: back })];
  if (c.busy && !c.detail) nodes.push(h('div', { class: 'note', text: 'Reading the request from the box…' }));
  if (c.error) nodes.push(h('div', { class: 'error', text: errorText(c.error) }));
  const d = c.detail;
  if (!d) return nodes;
  const risk = riskInfo(d.risk);
  const waiting = d.state === 'awaiting_approval';
  nodes.push(
    h(
      'section',
      { class: 'card approval' },
      h('div', { class: 'row-between' }, h('span', { class: `badge ${risk.tone}`, title: risk.words, text: risk.label }), h('span', { class: 'note', text: expiresText(d.expires_at) })),
      h('h2', { class: 'title', text: actionTitle(d) }),
      h('div', { class: 'who', text: requesterText(d) }),
      d.reason ? h('div', { class: 'quote' }, h('div', { class: 'quote-label', text: reasonLabel(d) }), h('div', { text: d.reason })) : null,
      h('div', { class: 'section-title', text: 'What will happen' }),
      planNodes(d),
      waiting ? h('div', { class: 'note', text: passkeyNote(d) }) : null,
      c.result ? h('div', { class: `result ${outcomeTone(c.result)}`, role: 'status', text: outcomeText(c.result) }) : null,
      c.result && c.result.outcome === 'browser' ? h('button', { class: 'btn', text: 'Open approvals in browser', onclick: () => run('open_approvals', { id: c.boxId }) }) : null,
      waiting ? decisionRow(c, d) : h('div', { class: 'note', text: `This request is ${d.state.replace(/_/g, ' ')}. Nothing to decide.` }),
      h(
        'details',
        { class: 'api' },
        h('summary', { text: 'Exact request and API equivalent' }),
        h('pre', { class: 'params', text: `POST /v1/actions/${d.id}/approve\nPOST /v1/actions/${d.id}/deny\n\n${JSON.stringify(d.params, null, 2)}` }),
      ),
    ),
  );
  return nodes;
}

// ---- inbox ----

async function openInbox(boxId) {
  mode = 'inbox';
  const v = { boxId, items: null, error: '', loading: true };
  inbox = v;
  render();
  try {
    v.items = await invoke('inbox', { id: boxId });
  } catch (e) {
    v.error = String(e);
  }
  v.loading = false;
  if (inbox === v) render();
}

async function openItem(boxId, it) {
  if (!it.read_at) {
    await run('inbox_read', { id: boxId, itemId: it.id });
    it.read_at = 'now';
  }
  if (it.action_id) return openApproval(boxId, it.action_id);
  if (it.link) await run('open_link', { id: boxId, link: it.link });
  if (mode === 'inbox') render();
}

function inboxView() {
  const v = inbox;
  const b = boxes.find((x) => x.id === v.boxId);
  const hasUnread = (v.items || []).some((it) => !it.read_at);
  const nodes = [
    h('button', { class: 'link small', text: '← Back', onclick: back }),
    h(
      'div',
      { class: 'row-between' },
      h('h2', { class: 'title', text: `Notifications${b ? ` · ${(b.status && b.status.name) || b.name}` : ''}` }),
      hasUnread
        ? h('button', {
            class: 'link small',
            text: 'Mark all read',
            onclick: async () => {
              await run('inbox_read', { id: v.boxId, itemId: null });
              openInbox(v.boxId);
            },
          })
        : null,
    ),
  ];
  if (v.loading) nodes.push(h('div', { class: 'note', text: 'Reading the inbox from the box…' }));
  if (v.error) nodes.push(h('div', { class: 'error', text: errorText(v.error) }));
  if (!v.loading && !v.error && v.items === null) nodes.push(h('div', { class: 'note', text: "This box does not keep a notifications inbox yet, or this computer's token is not a person's." }));
  if (v.items && !v.items.length) nodes.push(h('div', { class: 'note', text: 'No notifications.' }));
  if (v.items && v.items.length) {
    nodes.push(
      h(
        'div',
        { class: 'pending' },
        v.items.map((it) =>
          h(
            'button',
            { class: `inbox-item ${it.read_at ? '' : 'unread'}`, title: it.action_id ? 'Opens the approval card' : it.link ? "Opens the box's page in your browser" : '', onclick: () => openItem(v.boxId, it) },
            h('span', { class: `dot ${severityTone(it.severity)}` }),
            h('span', { class: 'body' }, h('span', { class: 'what', text: it.title || 'Notification' }), it.body ? h('span', { class: 'text', text: it.body }) : null, h('span', { class: 'meta', text: [itemAge(it), it.topic].filter(Boolean).join(' · ') })),
          ),
        ),
      ),
    );
  }
  return nodes;
}

// ---- manage: apps, backups, box settings (every write is a request an owner approves) ----

async function openManage(boxId, tab = 'apps', ask = null) {
  mode = 'manage';
  manage = { boxId, tab, data: {}, plan: null, form: null, notice: null, error: '', busy: false, denied: false, backupAsk: ask };
  render();
  await loadTab(tab);
}

async function loadTab(tab) {
  const m = manage;
  m.tab = tab;
  m.plan = null;
  m.notice = null;
  m.error = '';
  m.busy = true;
  render();
  try {
    if (tab === 'apps') m.data.apps = await invoke('manage_apps', { id: m.boxId });
    if (tab === 'backups') m.data.backups = await invoke('manage_backups', { id: m.boxId });
    if (tab === 'settings') {
      m.data.settings = await invoke('manage_settings', { id: m.boxId });
      const s = m.data.settings;
      m.form = s ? { box_name: s.box_name || '', time_zone: s.time_zone || '', backup_choice: s.backup_choice, backup_destination_id: s.backup_destination_id } : null;
    }
  } catch (e) {
    m.error = String(e);
    if (tab === 'settings' && m.error === 'permission_denied') m.denied = true;
  }
  m.busy = false;
  if (manage === m) render();
}

async function mAct(fn) {
  const m = manage;
  m.busy = true;
  m.error = '';
  m.notice = null;
  render();
  try {
    await fn();
  } catch (e) {
    m.error = String(e);
    if (m.tab === 'settings' && m.error === 'permission_denied') m.denied = true;
  }
  m.busy = false;
  if (manage === m) render();
}

function manageBox() {
  const b = boxes.find((x) => x.id === manage.boxId);
  return b && b.status;
}

function appsPane(m) {
  const apps = m.data.apps;
  const nodes = [];
  if (m.plan) {
    const p = m.plan;
    const c = planCard(p);
    nodes.push(
      h(
        'section',
        { class: 'card approval' },
        h('h2', { class: 'title', text: `${lifecycleLabel(p.kind)} ${p.app_id}` }),
        h('div', { class: 'plan-summary', text: c.title }),
        p.warnings.length ? h('ul', { class: 'warnings' }, p.warnings.map((w) => h('li', { text: w }))) : null,
        c.facts.length ? h('dl', { class: 'facts' }, c.facts.flatMap(([k, v]) => [h('dt', { text: k }), h('dd', { text: v })])) : null,
        c.canSend ? h('div', { class: 'note', text: 'Sending this only asks. An owner sees this same plan in the approval list and decides.' }) : null,
        h(
          'div',
          { class: 'row', style: 'margin-top:12px' },
          h('button', { class: 'btn', text: 'Cancel', onclick: () => ((m.plan = null), render()) }),
          c.canSend
            ? h('button', {
                class: 'btn primary',
                disabled: m.busy,
                text: m.busy ? 'Sending…' : 'Send request',
                onclick: () =>
                  mAct(async () => {
                    const f = await invoke('manage_request', { id: m.boxId, appId: p.app_id, kind: p.kind, planSha256: p.plan_sha256 });
                    m.notice = filedText(f);
                    m.plan = null;
                    m.data.apps = await invoke('manage_apps', { id: m.boxId });
                  }),
              })
            : null,
        ),
      ),
    );
    return nodes;
  }
  if (!apps) return nodes;
  if (!apps.length) nodes.push(h('div', { class: 'note', text: 'No apps are installed, or this box does not list them.' }));
  const waiting = (manageBox() && manageBox().pending) || [];
  for (const a of apps) {
    const queued = waiting.some((p) => p.target === a.id);
    nodes.push(
      h(
        'section',
        { class: 'card' },
        h('div', { class: 'row-between' }, h('div', { class: 'what', text: a.name }), h('span', { class: 'badge', text: a.status.replace(/_/g, ' ') })),
        a.version ? h('div', { class: 'note', text: `version ${a.version}` }) : null,
        queued ? h('div', { class: 'note', text: 'A request for this app is already waiting for approval.' }) : null,
        a.options.length
          ? h(
              'div',
              { class: 'row', style: 'flex-wrap:wrap;margin-top:8px' },
              a.options.map((k) =>
                h('button', {
                  class: `btn small ${k === 'app.remove' ? 'danger' : ''}`,
                  disabled: m.busy || queued,
                  text: lifecycleLabel(k),
                  onclick: () =>
                    mAct(async () => {
                      m.plan = await invoke('manage_plan', { id: m.boxId, appId: a.id, kind: k });
                    }),
                }),
              ),
            )
          : h('div', { class: 'note', text: 'Actions are available when the app settles.' }),
      ),
    );
  }
  return nodes;
}

function backupsPane(m) {
  const v = m.data.backups;
  if (v === undefined) return [];
  if (v === null) return [h('div', { class: 'note', text: 'This box does not serve backups yet.' })];
  const hl = backupHealth(v.health);
  const nodes = [
    h(
      'section',
      { class: 'card' },
      h('div', { class: 'row-between' }, h('span', { class: `badge ${hl.tone}`, text: hl.label }), h('span', { class: 'note', text: v.copies != null ? `${v.copies} copies` : '' })),
      h('div', { class: 'note', text: `Last backup: ${v.last_success_at ? ago(Date.parse(v.last_success_at) / 1000) : 'never'}` }),
      h('div', { class: 'note', text: `Last restore check: ${v.last_verified_restore_at ? ago(Date.parse(v.last_verified_restore_at) / 1000) : 'never'}` }),
    ),
    h('div', { class: 'section-title', text: 'Destinations' }),
  ];
  if (!v.destinations.length) nodes.push(h('div', { class: 'note', text: 'No destination yet. Add one on the dashboard; it needs an owner’s approval.' }));
  for (const d of v.destinations) nodes.push(h('div', { class: 'pending-item' }, h('div', {}, h('div', { class: 'what', text: d.label }), h('div', { class: 'who', text: d.kind })), d.primary ? h('span', { class: 'badge', text: 'primary' }) : null));
  nodes.push(h('div', { class: 'section-title', text: 'Recent runs' }));
  if (!v.runs.length) nodes.push(h('div', { class: 'note', text: 'No runs yet.' }));
  for (const r of v.runs) nodes.push(h('div', { class: 'pending-item' }, h('div', { class: 'who', text: r.started_at ? ago(Date.parse(r.started_at) / 1000) : 'unknown' }), h('span', { class: `badge ${r.state === 'succeeded' ? 'ok' : r.state === 'failed' ? 'bad' : ''}`, text: r.state })));
  const own = isOwner(manageBox());
  const ask = (kind) =>
    mAct(async () => {
      m.notice = filedText(await invoke('manage_backup_request', { id: m.boxId, kind }));
      m.backupAsk = null;
    });
  if (m.backupAsk) {
    // Plan first: the person sees exactly what the request says, then sends it. It still waits for an owner.
    const kind = m.backupAsk;
    const bp = backupPlan(kind, v);
    return [
      ...nodes.slice(0, 1),
      h(
        'section',
        { class: 'card approval' },
        h('h2', { class: 'title', text: kind === 'run' ? 'Back up now' : 'Check latest backup' }),
        h('div', { class: 'plan-summary', text: bp.title }),
        h('dl', { class: 'facts' }, bp.facts.flatMap(([k, val]) => [h('dt', { text: k }), h('dd', { text: val })])),
        bp.blocked ? h('div', { class: 'error', text: bp.blocked }) : h('div', { class: 'note', text: 'Sending this only asks. An owner sees it in the approval list and decides; nothing starts before that.' }),
        h(
          'div',
          { class: 'row', style: 'margin-top:12px' },
          h('button', { class: 'btn', text: 'Cancel', onclick: () => ((m.backupAsk = null), render()) }),
          bp.canSend ? h('button', { class: 'btn primary', disabled: m.busy, text: m.busy ? 'Sending…' : 'Send request', onclick: () => ask(kind) }) : null,
        ),
      ),
    ];
  }
  nodes.push(
    h('div', { class: 'section-title', text: 'Ask for a backup' }),
    h(
      'div',
      { class: 'row' },
      h('button', { class: 'btn primary', disabled: m.busy || own === false, text: 'Back up now', onclick: () => ((m.backupAsk = 'run'), render()) }),
      h('button', { class: 'btn', disabled: m.busy || own === false, text: 'Check latest backup', onclick: () => ((m.backupAsk = 'verify'), render()) }),
    ),
    h('div', { class: 'note', text: own === false ? 'Only an owner can ask for a backup.' : 'This only asks. No backup starts until an owner approves. A restore can overwrite data, so it needs a passkey on the dashboard.' }),
  );
  return nodes;
}

function settingsPane(m) {
  if (m.denied || isOwner(manageBox()) === false) return [h('div', { class: 'note', text: 'Only an owner can see or change the box name, time zone and backup choice.' })];
  const s = m.data.settings;
  if (s === undefined) return [];
  if (s === null || !m.form) return [h('div', { class: 'note', text: 'This box has no first-run settings yet.' })];
  const f = m.form;
  const name = h('input', { type: 'text', value: f.box_name, placeholder: 'home', spellcheck: 'false', autocapitalize: 'off' });
  name.addEventListener('input', () => (f.box_name = name.value.trim().toLowerCase()));
  const zone = h('input', { type: 'text', value: f.time_zone, placeholder: 'Europe/Berlin', spellcheck: 'false', autocapitalize: 'off' });
  zone.addEventListener('input', () => (f.time_zone = zone.value.trim()));
  const opts = destinationsFor(f.backup_choice, s.destinations);
  const problem = settingsProblem(f, s.destinations);
  return [
    h(
      'section',
      { class: 'card', style: 'display:flex;flex-direction:column;gap:12px' },
      h('label', { class: 'field' }, 'Box name', name),
      h('label', { class: 'field' }, 'Time zone', zone),
      h('div', { class: 'section-title', style: 'margin:0', text: 'Where backups should go' }),
      h('div', { class: 'row', style: 'flex-wrap:wrap' }, CHOICES.map(([id, label]) => h('button', { class: `btn small ${f.backup_choice === id ? 'primary' : ''}`, text: label, onclick: () => ((f.backup_choice = id), (f.backup_destination_id = null), render()) }))),
      f.backup_choice !== 'later'
        ? opts.length
          ? h('div', { class: 'row', style: 'flex-wrap:wrap' }, opts.map((d) => h('button', { class: `btn small ${f.backup_destination_id === d.id ? 'primary' : ''}`, text: d.label, onclick: () => ((f.backup_destination_id = f.backup_destination_id === d.id ? null : d.id), render()) })))
          : h('div', { class: 'note', text: 'No matching destination exists yet. Add one on the dashboard; it needs an owner’s approval.' })
        : null,
      h('div', { class: 'note', text: 'These are preferences only: saving does not start a backup, add a destination or issue a recovery kit.' }),
      problem ? h('div', { class: 'error', text: errorText(problem) }) : null,
      h('button', {
        class: 'btn primary',
        disabled: m.busy || !!problem,
        text: m.busy ? 'Saving…' : 'Save',
        onclick: () =>
          mAct(async () => {
            const saved = await invoke('manage_settings_save', { id: m.boxId, body: f });
            m.data.settings = saved;
            m.notice = 'Saved. This sets your preferences only: it does not start a backup or set one up.';
          }),
      }),
    ),
  ];
}

function manageView() {
  const m = manage;
  const b = boxes.find((x) => x.id === m.boxId);
  const tabs = [
    ['apps', 'Apps'],
    ['backups', 'Backups'],
    ['settings', 'Box'],
  ];
  const nodes = [
    h('button', { class: 'link small', text: '← Back', onclick: back }),
    h('h2', { class: 'title', text: `Manage${b ? ` · ${(b.status && b.status.name) || b.name}` : ''}` }),
    h('div', { class: 'row' }, tabs.map(([id, label]) => h('button', { class: `btn small ${m.tab === id ? 'primary' : ''}`, text: label, onclick: () => loadTab(id) }))),
  ];
  if (m.busy && !m.plan) nodes.push(h('div', { class: 'note', text: 'Talking to the box…' }));
  if (m.error && !(m.tab === 'settings' && m.denied)) nodes.push(h('div', { class: 'error', text: errorText(m.error) }));
  if (m.notice) nodes.push(h('div', { class: 'result ok', role: 'status', text: m.notice }));
  nodes.push(...(m.tab === 'apps' ? appsPane(m) : m.tab === 'backups' ? backupsPane(m) : settingsPane(m)));
  return nodes;
}

// ---- add a box ----

function addView(first = false) {
  const nodes = [];
  nodes.push(
    h(
      'div',
      { class: 'hero' },
      h('div', { class: `radar ${searching ? 'searching' : ''}` }, icon('search')),
      h('h1', { text: first ? 'Find your OneMind box' : 'Add a box' }),
      h('p', { text: searching ? 'Looking on your network…' : 'Paste the join link your box shows for a computer, then sign in.' }),
    ),
  );
  if (found.length) {
    nodes.push(
      h(
        'div',
        { class: 'found' },
        found.map((f) =>
          h(
            'button',
            {
              class: `found-item ${pairing.url === f.url ? 'sel' : ''}`,
              onclick: () => {
                pairing.url = f.url;
                pairing.error = '';
                render();
              },
            },
            h('div', {}, h('div', { class: 'what', text: f.name }), h('div', { class: 'addr', text: f.url })),
            h('span', { class: 'badge', text: f.via === 'mdns' ? 'on this network' : 'onemind.local' }),
          ),
        ),
      ),
    );
  }
  nodes.push(joinCard());
  const urlIn = h('input', { type: 'text', placeholder: 'onemind.local:8443', value: pairing.url, spellcheck: 'false', autocapitalize: 'off' });
  urlIn.addEventListener('input', () => {
    pairing.url = urlIn.value;
    insecureRow.classList.toggle('hidden', !isInsecureAddress(pairing.url));
  });
  const tokIn = h('input', { type: 'password', placeholder: 'Paste the token', value: pairing.token, autocomplete: 'off' });
  tokIn.addEventListener('input', () => (pairing.token = tokIn.value));
  const cb = h('input', { type: 'checkbox', checked: pairing.insecure });
  cb.addEventListener('change', () => (pairing.insecure = cb.checked));
  const insecureRow = h('label', { class: `check ${isInsecureAddress(pairing.url) ? '' : 'hidden'}` }, cb, h('span', { text: 'This box has no HTTPS yet. Send the token over plain HTTP on my home network.' }));

  nodes.push(
    h(
      'section',
      { class: 'card', style: 'display:flex;flex-direction:column;gap:12px' },
      h('div', { class: 'what', text: 'Or pair with a token' }),
      h('label', { class: 'field' }, 'Box address', urlIn),
      h('label', { class: 'field' }, 'Token', tokIn),
      insecureRow,
      pairing.error ? h('div', { class: 'error', text: errorText(pairing.error) }) : null,
      h(
        'div',
        { class: 'row' },
        h('button', { class: 'btn', disabled: searching, onclick: search, text: searching ? 'Searching…' : 'Search again' }),
        h('button', { class: 'btn primary', disabled: pairing.busy, onclick: pair, text: pairing.busy ? 'Pairing…' : 'Pair' }),
      ),
      h('div', { class: 'note', text: 'The token is kept in your system keychain, not in a file. On the box, an owner token comes from the box setup.' }),
    ),
  );
  if (!first) nodes.push(h('button', { class: 'link small', text: '← Back', onclick: back }));
  if (first) nodes.push(meshdRowEl());
  return nodes.filter(Boolean);
}

function joinInput(key, attrs) {
  const el = h('input', { type: 'text', spellcheck: 'false', autocapitalize: 'off', autocomplete: 'off', value: joining[key], ...attrs });
  el.addEventListener('input', () => (joining[key] = el.value));
  return el;
}

function joinCard() {
  const j = joining;
  const where = j.typed
    ? [
        h('label', { class: 'field' }, 'Join code', joinInput('code', { placeholder: '7KQ4-M2XP-9D3F' })),
        h('label', { class: 'field' }, 'Box address', joinInput('address', { placeholder: 'onemind.local:8443' })),
        h('label', { class: 'field' }, 'Box fingerprint', joinInput('ca', { placeholder: '64 letters and digits, shown with the code' })),
      ]
    : [h('label', { class: 'field' }, 'Join link', joinInput('link', { placeholder: 'onemind-join:v2?…' }))];
  return h(
    'section',
    { class: 'card', style: 'display:flex;flex-direction:column;gap:12px' },
    h('div', { class: 'what', text: 'Join with the link from your box' }),
    ...where,
    h('button', {
      class: 'link small',
      text: j.typed ? 'Paste a link instead' : 'Type the code instead',
      onclick: () => {
        j.typed = !j.typed;
        j.error = '';
        render();
      },
    }),
    h('label', { class: 'field' }, 'User name', joinInput('username', { placeholder: 'Your name on the box' })),
    h('label', { class: 'field' }, 'Password', joinInput('password', { type: 'password' })),
    h('label', { class: 'field' }, 'Enrolment code (only if the owner gave you one)', joinInput('enrolCode', {})),
    j.error ? h('div', { class: 'error', text: errorText(j.error) }) : null,
    h('div', { class: 'row' }, h('button', { class: 'btn primary', disabled: j.busy, onclick: joinBox, text: j.busy ? 'Joining…' : 'Join' })),
    h('div', { class: 'note', text: 'The app trusts only the certificate named in the link. Your sign-in is kept in the system keychain, not in a file.' }),
  );
}

async function joinBox() {
  const j = joining;
  j.busy = true;
  j.error = '';
  render();
  try {
    const input = j.typed ? { code: j.code, address: j.address, ca: j.ca } : { link: j.link };
    await invoke('join_box', {
      input,
      signIn: { username: j.username, password: j.password, totp: j.totp, enrol_code: j.enrolCode },
    });
    joining = { ...JOIN_EMPTY };
    mode = 'home';
    await load();
  } catch (e) {
    j.busy = false;
    j.error = String(e);
    render();
  }
}

const VIEWS = { home: homeView, add: () => addView(), approval: approvalView, inbox: inboxView, manage: manageView };

function render() {
  view.replaceChildren(...[VIEWS[mode]()].flat());
  $('foot-note').textContent = footText(boxes);
}

async function run(cmd, args) {
  try {
    return await invoke(cmd, args);
  } catch (e) {
    toast(errorText(String(e)));
  }
}

let toastTimer;
function toast(text) {
  const t = $('toast');
  t.textContent = text;
  t.classList.remove('hidden');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add('hidden'), 6000);
}

async function load() {
  if (autostart === null) loadAutostart();
  if (shortcut === null) loadShortcut();
  loadDictation();
  if (deep === null) loadDeep();
  loadMeshd();
  boxes = (await invoke('list_boxes')) || [];
  paintLook();
  if (!boxes.length && !found.length && !searching) search();
  if (mode === 'home' || mode === 'add') render();
  else $('foot-note').textContent = footText(boxes);
}

async function search() {
  searching = true;
  render();
  try {
    found = await invoke('discover');
    if (found.length && !pairing.url) pairing.url = found[0].url;
  } catch {
    found = [];
  }
  searching = false;
  render();
}

async function pair() {
  pairing.busy = true;
  pairing.error = '';
  render();
  try {
    await invoke('pair', { url: pairing.url, token: pairing.token, allowInsecure: pairing.insecure });
    pairing = { url: '', token: '', insecure: false, error: '', busy: false };
    mode = 'home';
    await load();
  } catch (e) {
    pairing.busy = false;
    pairing.error = String(e);
    render();
  }
}

$('btn-add').addEventListener('click', () => {
  mode = 'add';
  render();
  search();
});
$('btn-refresh').addEventListener('click', async (ev) => {
  const b = ev.currentTarget;
  b.classList.add('spin');
  await run('refresh');
  await load();
  b.classList.remove('spin');
});
$('btn-close').addEventListener('click', () => invoke('hide'));
$('btn-quit').addEventListener('click', () => invoke('quit'));
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return;
  if (mode === 'approval' || mode === 'inbox' || mode === 'manage') back();
  else invoke('hide');
});

tauri.event.listen('status', (ev) => {
  const st = ev.payload;
  const b = boxes.find((x) => x.id === st.box_id);
  if (b) {
    b.status = st;
    paintLook();
    if (mode === 'home') render();
    else $('foot-note').textContent = footText(boxes);
  } else load();
});
tauri.event.listen('meshd', (ev) => {
  meshd = ev.payload;
  if (mode === 'home' || mode === 'add') render();
});

tauri.event.listen('live', (ev) => {
  const b = boxes.find((x) => x.id === ev.payload.box_id);
  if (b) b.live = ev.payload.live;
  if (mode === 'home') render();
});
tauri.event.listen('update', (ev) => {
  update = ev.payload;
  if (mode === 'home') render();
});
tauri.event.listen('shown', () => load());
// A banner click or an onemind://approve/<id> link: show that request's plan card. Nothing is approved.
tauri.event.listen('open-approval', async (ev) => {
  boxes = (await invoke('list_boxes')) || boxes;
  openApproval(ev.payload.box_id, ev.payload.action_id);
});
// An onemind-join: link opened from Mail or Messages: fill the join form; the person still presses Join.
tauri.event.listen('join-link', (ev) => {
  joining = { ...JOIN_EMPTY, link: ev.payload.link };
  mode = 'add';
  render();
});
// The tray's "Stop…" line: open the sheet. Nothing is stopped until "Stop now" is clicked.
tauri.event.listen('open-stop', () => {
  mode = 'home';
  bar.open = 'stop';
  load();
});
setInterval(() => mode === 'home' && render(), 15000);
load();
checkUpdate();
