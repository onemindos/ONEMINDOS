// SPDX-License-Identifier: Apache-2.0
import { useId, useState } from 'react';
import { Button, Dialog, useToast, type ContextAction } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { useSignedIn } from '../../session';
import { cardLabel, homeCardIcon, starterCards, useHomeCatalogue } from './cards';
import { HOME_LIMIT, PAGE_CARD_LIMIT, homeCards, saveHomeCards } from './document';
import { FIRST_PAGE, usePersonalPages, type PersonalPage } from './personalPages';
import { localOnly, targetCardId, type HomeTarget } from './targets';

export type { HomeTarget } from './targets';

/** Render dialog once beside the menu. The action works with both ContextMenu and the top bar. */
export function useAddToHome() {
  const { principal, account } = useSignedIn();
  const [selection, setSelection] = useState<{ person: string; item: HomeTarget }>();
  const actor = account ?? principal;
  const person = actor?.kind === 'person' ? actor.id : undefined;
  return {
    action: (item: HomeTarget | undefined): ContextAction | undefined => person && item && targetCardId(item)
      ? { label: 'Add to Home', run: () => setSelection({ person, item }) } : undefined,
    dialog: person && selection?.person === person ? <AddDialog key={person} target={selection.item} close={() => setSelection(undefined)} /> : null,
  };
}

export function AddToHomeButton({ target }: { target: HomeTarget }) {
  const { action, dialog } = useAddToHome();
  const add = action(target);
  return add ? <><Button size="sm" variant="secondary" onClick={add.run}>{add.label}</Button>{dialog}</> : null;
}

function AddDialog({ target, close }: { target: HomeTarget; close: () => void }) {
  const catalogue = useHomeCatalogue();
  const personal = usePersonalPages();
  const toast = useToast();
  const source = usePoll(() => viaSdk(catalogue.sdk.me.home.get), 0);
  const group = useId();
  const [pageId, setPageId] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const builtin = target.kind === 'app' && catalogue.availableBuiltins.some(app => app.id === target.id && app.state !== 'unavailable');
  const available = target.kind !== 'app' || builtin || catalogue.availableApps.some(app => app.id === target.id);
  const id = available ? targetCardId(target, builtin) : undefined;
  const doc = source.error ? undefined : source.data?.home;
  const first = homeCards(doc ?? {}, starterCards(catalogue));
  const pages = [
    ...(id && !localOnly(id) && doc ? [{ id: FIRST_PAGE, name: 'Home', cards: first }] : []),
    ...(personal.pages ?? []),
  ];
  function blockedReason(page: PersonalPage) {
    if (page.cards.some(card => card.id === id)) return 'Already on this page';
    const limit = page.id === FIRST_PAGE ? HOME_LIMIT : PAGE_CARD_LIMIT;
    return page.cards.length >= limit ? 'Page is full' : undefined;
  }
  const selection = pages.find(page => page.id === pageId && !blockedReason(page));

  async function add() {
    if (!id || !selection || busy) return;
    setBusy(true);
    try {
      const card = { id, size: 'regular' } as const;
      if (selection.id === FIRST_PAGE) {
        await viaSdk(() => saveHomeCards(catalogue.sdk.me.home, doc?.widgets ?? [], [...first, card]));
        window.dispatchEvent(new Event('onemind-home-cards-changed'));
      } else {
        personal.update(current => {
          const latest = current.find(page => page.id === selection.id);
          if (!latest || blockedReason(latest)) throw new Error('This page changed. Select a page with space for this card.');
          return current.map(page => page.id === latest.id ? { ...page, cards: [...page.cards, card] } : page);
        });
      }
      toast.show({ tone: 'ok', title: `Added to ${selection.name}` });
      close();
    } catch (cause) {
      setError(cause instanceof Error && (selection.id !== FIRST_PAGE || cause.message.startsWith('Someone changed'))
        ? cause.message : 'The card could not be saved. Close this window and try again.');
    } finally { setBusy(false); }
  }

  const title = id ? cardLabel(id, catalogue, doc?.links) : 'App';
  return <Dialog open onClose={() => { if (!busy) close(); }} title="Add to Home"
    description={id && localOnly(id) ? 'This card can be added to a personal page in this browser.' : 'Choose the page where this card should appear.'}
    actions={<><Button variant="secondary" disabled={busy} onClick={close}>Cancel</Button>
      <Button disabled={!selection || !id || busy} onClick={() => void add()}>{busy ? 'Adding…' : 'Add card'}</Button></>}>
    {id && <p>{homeCardIcon(id)} {title}</p>}
    {target.kind === 'app' && !id && <p role="status">{catalogue.builtins.loading || catalogue.hub.apps.loading
      ? 'Checking app availability…' : 'This app is unavailable for this account.'}</p>}
    {source.loading && <p role="status">Loading Home…</p>}
    {source.error && <p role="status">{source.error.status === 403 ? 'The hub does not allow this account to edit Home.' : 'Could not reach Home on the hub.'}</p>}
    {id && !pages.length && !source.loading && <p>No eligible pages are available. Add a personal page in Home first.</p>}
    {id && !!pages.length && <fieldset className="home-target-pages"><legend>Page</legend>
      {pages.map(page => {
        const blocked = blockedReason(page);
        return <label key={page.id}>
          <input type="radio" name={group} checked={selection?.id === page.id} disabled={!!blocked || busy} onChange={() => setPageId(page.id)} />
          {page.name}{blocked && ` · ${blocked}`}
        </label>;
      })}
    </fieldset>}
    {error && <p role="alert">{error}</p>}
  </Dialog>;
}
