// SPDX-License-Identifier: Apache-2.0
// The on-screen keyboard for the cage kiosk. wvkbd needs a layer-shell that cage does not have and squeekboard needs
// labwc's input method, so the kiosk's own browser page draws the keys (research dive-voice.md section 4).
export type Layer = 'lower' | 'upper' | 'symbols';
export const LAYERS: Record<Layer, readonly (readonly string[])[]> = {
  lower: [[...'1234567890'], [...'qwertyuiop'], [...'asdfghjkl'], [...'zxcvbnm,.']],
  upper: [[...'1234567890'], [...'QWERTYUIOP'], [...'ASDFGHJKL'], [...'ZXCVBNM,.']],
  symbols: [[...'1234567890'], [...'@#$%&*-+=/'], [...'()"\'!?:;_'], [...'~^[]{}<>\\|']],
};

type Editable = HTMLInputElement | HTMLTextAreaElement;
const TEXT_TYPES = new Set(['text', 'search', 'email', 'url', 'password', 'number', 'tel', '']);

/** The text field a person tapped into, or null (buttons, checkboxes, read-only fields and everything else). */
export function textTarget(el: Element | null): Editable | null {
  if (el instanceof HTMLTextAreaElement) return el.readOnly || el.disabled ? null : el;
  if (el instanceof HTMLInputElement && TEXT_TYPES.has(el.type) && !el.readOnly && !el.disabled) return el;
  return null;
}

/**
 * Should the page draw its own keyboard? Only on the box's own screen (?kiosk=1), in the browser's --kiosk
 * full screen (cage; the labwc desktop runs --app, which is `standalone`, and has squeekboard), when a touch
 * screen is there (any-pointer: coarse). A box with a physical keyboard and no touch never shows it.
 */
export function keyboardWanted(kiosk: boolean, matches: (query: string) => boolean): boolean {
  return kiosk && matches('(display-mode: fullscreen)') && matches('(any-pointer: coarse)');
}

/** Write through the native setter so React's onChange sees the edit, then tell the field. */
function write(el: Editable, value: string, caret: number) {
  const setter = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')?.set;
  setter?.call(el, value);
  try { el.setSelectionRange(caret, caret); } catch { /* number and email fields have no caret */ }
  el.dispatchEvent(new Event('input', { bubbles: true }));
}

export function typeInto(el: Editable, text: string) {
  const at = el.selectionStart ?? el.value.length;
  const to = el.selectionEnd ?? at;
  write(el, el.value.slice(0, at) + text + el.value.slice(to), at + text.length);
}

export function backspace(el: Editable) {
  const at = el.selectionStart ?? el.value.length;
  const to = el.selectionEnd ?? at;
  if (to > at) write(el, el.value.slice(0, at) + el.value.slice(to), at);
  else if (at > 0) write(el, el.value.slice(0, at - 1) + el.value.slice(at), at - 1);
}

/** Enter submits a one-line field's form (or does nothing), and adds a new line in a text area. */
export function enter(el: Editable) {
  if (el instanceof HTMLTextAreaElement) typeInto(el, '\n');
  else el.form?.requestSubmit();
}
