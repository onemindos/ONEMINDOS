// SPDX-License-Identifier: Apache-2.0
// The floating OneMind bar's page (Lane H, H1). It reads what Rust assembled (`bar_state`) and draws it;
// it never approves, stops or changes anything. Enter hands the words to the hub window.
import { briefSlot, discLabel, hint, rows, STATES, submitText } from './barview.js';

const tauri = window.__TAURI__;
const invoke = (cmd, args) => tauri.core.invoke(cmd, args);
const $ = (id) => document.getElementById(id);
const zone = (() => {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  } catch {
    return 'UTC';
  }
})();

let view = null;
let busy = false;

function draw() {
  if (!view) return;
  const disc = $('disc');
  disc.dataset.state = STATES.includes(view.disc) ? view.disc : 'calm';
  disc.setAttribute('aria-label', discLabel(view));
  $('word').textContent = view.word;
  $('box').textContent = view.box_name || '';
  const slot = briefSlot(view);
  const brief = $('brief');
  brief.textContent = slot.text;
  brief.classList.toggle('note', slot.note);
  $('age').textContent = slot.age;
  const list = $('rows');
  list.replaceChildren(
    ...rows(view).map((r) => {
      const li = document.createElement('li');
      li.className = r.active ? 'row active' : 'row';
      if (r.go) {
        const b = document.createElement('button');
        b.type = 'button';
        b.textContent = r.text;
        b.addEventListener('click', () => invoke('bar_go', { dest: r.go }));
        li.append(b);
      } else {
        li.textContent = r.text;
      }
      return li;
    }),
  );
  $('hint').textContent = hint(view, navigator.platform);
}

async function load() {
  if (busy) return;
  busy = true;
  try {
    view = await invoke('bar_state', { zone });
    draw();
  } catch {
    $('brief').textContent = 'Could not read your box just now.';
    $('brief').classList.add('note');
  } finally {
    busy = false;
  }
}

$('ask').addEventListener('submit', (e) => {
  e.preventDefault();
  const input = $('q');
  invoke('bar_submit', { query: submitText(input.value) });
  input.value = '';
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') invoke('hide');
});
tauri.event.listen('shown', () => {
  load();
  $('q').focus();
});
tauri.event.listen('status', () => load());
setInterval(() => view && draw(), 10000); // the brief's age only
load();
