// SPDX-License-Identifier: Apache-2.0
// Pure helpers for the Dictation card (src-tauri/src/dictation.rs). No DOM and no Tauri, so `node --test` can check them.

/** MB from the box as the person reads it: 142 MB, 1.6 GB. */
export function modelSize(mb) {
  return mb >= 1000 ? `${(mb / 1000).toFixed(1)} GB` : `${mb} MB`;
}

const BOX_ERRORS = {
  no_box: 'Pair a box first. Dictation runs on your own box.',
  unauthorized: 'The box did not accept this Mac. Pair it again.',
  unreachable: 'The box cannot be reached right now.',
  engine_unavailable: 'This box has no speech engine yet. Install the Speech kit from Market on the box.',
};

/**
 * What the card says, from the real answers only: this Mac's settings and the box's own status.
 * `st` is the `dictation_state` command's answer. Nothing here is invented when the box is silent.
 */
export function dictationCard(st) {
  const box = st.box_status;
  const models = box ? box.models.map((m) => ({
    id: m.id,
    label: m.label,
    detail: `${modelSize(m.size_mb)} · ${m.active ? 'in use' : m.installed ? 'installed' : 'not installed'}`,
    canUse: m.installed && !m.active,
  })) : [];
  return {
    status: box ? box.message : (BOX_ERRORS[st.box_error] || 'The box did not answer.'),
    models,
    kit: box ? box.kit : null,
    // Typing into other apps needs the Mac's Accessibility permission. Say why before asking.
    needsAccessibility: st.enabled && st.can_open_accessibility && !st.accessibility,
    accessibilityWhy: 'Typing into other apps is a Mac-wide permission. Without it, OneMind shows the words in a banner instead of typing them. OneMind never types until you allow it.',
    howTo: `Hold ${shortcutLabel(st.shortcut)} and speak. Release to type the words where your cursor is.`,
  };
}

export function shortcutLabel(s) {
  const mac = { control: '⌃', ctrl: '⌃', alt: '⌥', option: '⌥', shift: '⇧', super: '⌘', command: '⌘', cmd: '⌘' };
  return String(s).split('+').map((p) => mac[p.toLowerCase()] || p).join('');
}
