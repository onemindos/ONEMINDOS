// SPDX-License-Identifier: Apache-2.0
import { useId, useRef, useState } from 'react';
import { Icon } from '@onemind/ui';

/** Short words set one by one: type and press Enter to add, press the cross to remove. */
export function Chips({ label, noun, values, onChange, maxLength, suggestions = [] }: {
  label: string; noun: string; values: string[]; onChange: (values: string[]) => void; maxLength: number; suggestions?: string[];
}) {
  const MAX = 20; // The hub's limit for one item.
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [text, setText] = useState('');
  const has = (list: string[], value: string) => list.some((one) => one.toLowerCase() === value.toLowerCase());
  const add = () => {
    const next = [...values];
    for (const word of text.split(',').map((part) => part.trim())) if (word && !has(next, word) && next.length < MAX) next.push(word);
    setText('');
    if (next.length > values.length) onChange(next);
  };
  return <span role="group" aria-label={label} className="notes-chips">
    {values.map((value) => <span key={value} className="notes-chip">{value}
      <button type="button" aria-label={`Remove ${value}`} onClick={() => { onChange(values.filter((one) => one !== value)); input.current?.focus(); }}><Icon name="x" size={14} /></button>
    </span>)}
    {values.length < MAX ? <>
      <input ref={input} className="notes-chip-new" aria-label={`Add ${noun}`} placeholder={`Add ${noun}`} title="Press Enter to add" maxLength={maxLength} value={text} list={id}
        onChange={(e) => setText(e.target.value)} onBlur={add}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing && !e.ctrlKey && !e.metaKey) { e.preventDefault(); add(); } }} />
      <datalist id={id}>{suggestions.filter((one) => !has(values, one)).map((one) => <option key={one} value={one} />)}</datalist>
    </> : <span className="om-hint">At most {MAX}.</span>}
  </span>;
}
