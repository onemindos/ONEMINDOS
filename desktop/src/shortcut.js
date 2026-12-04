// SPDX-License-Identifier: Apache-2.0
// The global key's words (Lane H, H2d): turn a key press into the text the Rust side saves, and the saved
// text into what a person reads. The rules live in src-tauri/src/shortcut.rs; this only builds the text,
// and Rust refuses anything that breaks them.

/** A keyboard event as `Control+Alt+K`, or `null` while only modifiers are down or the key is not usable. */
export function acceleratorFromEvent(e) {
  const m = /^(?:Key([A-Z])|Digit([0-9])|(Space)|F([1-9]|1[0-2]))$/.exec(e.code || '');
  if (!m) return null;
  const key = m[1] || m[2] || m[3] || `F${m[4]}`;
  const mods = [e.ctrlKey && 'Control', e.altKey && 'Alt', e.shiftKey && 'Shift', e.metaKey && 'Super'].filter(Boolean);
  if (!mods.some((x) => x !== 'Shift')) return null;
  return [...mods, key].join('+');
}

const MAC = { Control: '⌃', Alt: '⌥', Shift: '⇧', Super: '⌘' };
const PLAIN = { Control: 'Ctrl', Alt: 'Alt', Shift: 'Shift', Super: 'Win' };

/** `Control+Space` as `⌃Space` on a Mac and `Ctrl+Space` elsewhere. */
export function shortcutLabel(acc, platform = '') {
  if (!acc) return 'Off';
  const mac = /mac/i.test(platform);
  return acc
    .split('+')
    .map((p) => (mac ? MAC[p] : PLAIN[p]) || p)
    .join(mac ? '' : '+');
}

export function shortcutError(code) {
  const map = {
    invalid_shortcut: 'Use Control, Option or Command together with a letter, number, Space or F1 to F12.',
    shortcut_taken: 'Another app, or the system, already uses that key. Pick another.',
    config_write_failed: 'Could not save the choice.',
  };
  return map[code] || null;
}
