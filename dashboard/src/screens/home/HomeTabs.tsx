// SPDX-License-Identifier: Apache-2.0
import { useId, useState, type KeyboardEvent } from 'react';
import { Button, Dialog } from '@onemind/ui';
import { PAGE_LIMIT, FIRST_PAGE, type PersonalPage } from './personalPages';

interface Props {
  pages: PersonalPage[] | undefined;
  active: string;
  editing: boolean;
  add(name: string): void;
  select(id: string): void;
  panelId: string;
}

export function HomeTabs({ pages, active, editing, select, add, panelId }: Props) {
  const field = useId();
  const [adding, setAdding] = useState(false);
  const [name, setName] = useState('');
  const tabs = [{ id: FIRST_PAGE, name: 'Home' }, ...(pages ?? [])];
  function onKey(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const offsets = { ArrowLeft: -1, ArrowRight: 1, Home: -index, End: tabs.length - index - 1 };
    const offset = offsets[event.key as keyof typeof offsets];
    if (offset === undefined || editing) return;
    event.preventDefault();
    const next = tabs[(index + offset + tabs.length) % tabs.length]!;
    select(next.id);
    document.getElementById(`${panelId}-tab-${next.id}`)?.focus();
  }
  function create() {
    if (!name.trim()) return;
    add(name.trim());
    setAdding(false);
  }
  return <>
    <div className="home-window-tablist" role="tablist" aria-label="Home pages">
      {tabs.map((tab, index) => <button key={tab.id} id={`${panelId}-tab-${tab.id}`} type="button" role="tab"
        aria-selected={active === tab.id} aria-controls={panelId} tabIndex={active === tab.id ? 0 : -1}
        disabled={editing && active !== tab.id} onClick={() => select(tab.id)} onKeyDown={event => onKey(event, index)}>
        {tab.name}
      </button>)}
    </div>
    {pages && <Button className="home-window-new" size="sm" icon="plus" variant="ghost" aria-label="New page" title="New page" disabled={editing || pages.length >= PAGE_LIMIT}
      onClick={() => { setName(''); setAdding(true); }} />}
    <Dialog open={adding} onClose={() => setAdding(false)} title="New Home page"
      description="This page will be saved in this browser for your account on this box."
      actions={<Button disabled={!name.trim()} onClick={create}>Create page</Button>}>
      <form onSubmit={event => { event.preventDefault(); create(); }}>
        <label htmlFor={field}>Page name</label>
        <input id={field} value={name} onChange={event => setName(event.target.value)} maxLength={50} />
      </form>
    </Dialog>
  </>;
}
