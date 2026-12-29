// SPDX-License-Identifier: Apache-2.0
import { useId, useState } from 'react';
import { Button, Dialog } from '@onemind/ui';
import { uuidv4 } from '../../lib/uuid';
import type { HomeCard } from './document';
import { type ContentKind, contentName, websiteAddress } from './pageContent';

export function PageContentEditor({ kind, card, close, save }: {
  kind: ContentKind; card?: HomeCard; close: () => void; save: (card: HomeCard) => void;
}) {
  const ids = useId();
  const [title, setTitle] = useState(card?.content?.title ?? '');
  const [value, setValue] = useState(card?.content?.value ?? '');
  const name = contentName[kind].toLowerCase();
  const destination = kind === 'website' ? websiteAddress(value) : undefined;
  const valid = title.trim() && (kind === 'heading' || (kind === 'website' ? destination : value.trim()));
  function apply() {
    if (!valid) return;
    save({ id: card?.id ?? `${kind}:${uuidv4()}`, size: card?.size ?? 'regular',
      content: { title: title.trim(), ...(kind === 'heading' ? {} : { value: destination ?? value.trim() }) } });
  }
  return <Dialog open onClose={close} title={card ? `Edit ${name}` : `Add ${name}`}
    actions={<><Button variant="secondary" onClick={close}>Cancel</Button><Button disabled={!valid} onClick={apply}>{card ? 'Save card' : 'Add card'}</Button></>}>
    <form className="home-content-fields" onSubmit={event => { event.preventDefault(); apply(); }}>
      <label htmlFor={`${ids}-title`}>{kind === 'heading' ? 'Heading' : 'Title'}</label>
      <input id={`${ids}-title`} value={title} maxLength={80} onChange={event => setTitle(event.target.value)} required />
      {kind === 'website' && <>
        <label htmlFor={`${ids}-content`}>HTTPS address</label>
        <input id={`${ids}-content`} type="url" value={value} maxLength={2048} onChange={event => setValue(event.target.value)} required />
        {value && !destination && <p role="status">Use an HTTPS address without sign-in details, query parameters or a fragment.</p>}
      </>}
      {kind === 'text' && <>
        <label htmlFor={`${ids}-content`}>Text</label>
        <textarea id={`${ids}-content`} value={value} maxLength={1200} onChange={event => setValue(event.target.value)} required />
      </>}
    </form>
  </Dialog>;
}
