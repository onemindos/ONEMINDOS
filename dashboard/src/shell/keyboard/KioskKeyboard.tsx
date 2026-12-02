// SPDX-License-Identifier: Apache-2.0
import { useEffect, useState, type PointerEvent } from 'react';
import { inKiosk } from '../lock/state';
import { LAYERS, backspace, enter, keyboardWanted, textTarget, typeInto, type Layer } from './logic';
import './keyboard.css';

const wanted = () => typeof window !== 'undefined' && !!window.matchMedia && keyboardWanted(inKiosk(), (q) => window.matchMedia(q).matches);

/** Draws the keyboard under a focused text field on the kiosk touchscreen. It never takes focus from the field. */
export function KioskKeyboard() {
  const [on] = useState(wanted);
  const [field, setField] = useState<HTMLInputElement | HTMLTextAreaElement | null>(null);
  const [layer, setLayer] = useState<Layer>('lower');
  const [hidden, setHidden] = useState(false);
  useEffect(() => {
    if (!on) return;
    const focus = (e: FocusEvent) => {
      const el = textTarget(e.target as Element | null);
      if (el) { setField(el); setHidden(false); el.scrollIntoView?.({ block: 'center' }); }
    };
    const blur = (e: FocusEvent) => { if (!textTarget(e.relatedTarget as Element | null)) setField(null); };
    // Tapping the focused field again brings the keyboard back after Hide.
    const tap = (e: MouseEvent) => { const el = textTarget(e.target as Element | null); if (el) { setField(el); setHidden(false); } };
    document.addEventListener('focusin', focus);
    document.addEventListener('focusout', blur);
    document.addEventListener('click', tap);
    return () => { document.removeEventListener('focusin', focus); document.removeEventListener('focusout', blur); document.removeEventListener('click', tap); };
  }, [on]);
  useEffect(() => {
    const root = document.documentElement;
    if (!on || !field || hidden) return undefined;
    root.style.setProperty('--dsk-osk-height', '280px');
    return () => { root.style.removeProperty('--dsk-osk-height'); };
  }, [on, field, hidden]);
  if (!on || !field || hidden) return null;

  // Pressing a key must not move focus away from the field, or the keyboard would close under the finger.
  const keep = (e: PointerEvent) => e.preventDefault();
  const press = (text: string) => () => { typeInto(field, text); if (layer === 'upper') setLayer('lower'); };
  return (
    <div className="osk" role="group" aria-label="On-screen keyboard" onPointerDown={keep}>
      {LAYERS[layer].map((row, i) => (
        <div className="osk-row" key={i}>
          {row.map((key) => <button key={key} type="button" className="osk-key" onClick={press(key)}>{key}</button>)}
          {i === 3 && <button type="button" className="osk-key osk-wide" aria-label="Backspace" onClick={() => backspace(field)}>⌫</button>}
        </div>
      ))}
      <div className="osk-row">
        <button type="button" className="osk-key osk-wide" aria-pressed={layer === 'upper'} onClick={() => setLayer(layer === 'upper' ? 'lower' : 'upper')}>Shift</button>
        <button type="button" className="osk-key osk-wide" onClick={() => setLayer(layer === 'symbols' ? 'lower' : 'symbols')}>{layer === 'symbols' ? 'abc' : '123'}</button>
        <button type="button" className="osk-key osk-space" aria-label="Space" onClick={press(' ')}>space</button>
        <button type="button" className="osk-key osk-wide" onClick={() => enter(field)}>Enter</button>
        <button type="button" className="osk-key osk-wide" onClick={() => setHidden(true)}>Hide</button>
      </div>
    </div>
  );
}
