// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useId, useMemo, useRef, useState, type ReactNode } from 'react';
import { Button, Dialog, homeGreeting } from '@onemind/ui';
import { useDisplayName } from '../../data/homeMe';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { uuidv4 } from '../../lib/uuid';
import { useShell } from '../../shell/Shell';
import { briefOn, cardLabel, HomeCardBody, homeCardIcon, ReadState, starterCards, useHomeCatalogue } from './cards';
import { HOME_LIMIT, PAGE_CARD_LIMIT, homeCards, moveCard, saveHomeCards, type HomeCard } from './document';
import { FIRST_PAGE, PAGE_LIMIT, usePersonalPages } from './personalPages';
import { HomeTabs } from './HomeTabs';
import { FreeCardGrid } from './FreeCardGrid';
import { geometryKey, placeCard, readGeometry, reconcileLayout, saveGeometry, tidyLayout, type CardRect } from './freeLayout';
import { CONTENT_KINDS, contentKind, contentName, websiteAddress, type ContentKind } from './pageContent';
import { PageContentEditor } from './PageContentEditor';
import './home-window.css';

export default function HomeWindow() {
  const shell = useShell();
  if (shell.view === 'unknown') return <p role="status">Checking your account…</p>;
  return <HomeCards />;
}

function HomeCards() {
  const catalogue = useHomeCatalogue();
  const { sdk, hub } = catalogue;
  const home = usePoll(() => viaSdk(sdk.me.home.get), 0);
  const reloadHome = home.reload;
  useEffect(() => {
    const reload = () => void reloadHome();
    window.addEventListener('onemind-home-cards-changed', reload);
    return () => window.removeEventListener('onemind-home-cards-changed', reload);
  }, [reloadHome]);
  const name = useDisplayName();
  const [editDraft, setDraft] = useState<{ scope: string | undefined; id: string; baseline: HomeCard[]; cards: HomeCard[]; geometry: CardRect[]; initial: string }>();
  const [gallery, setGallery] = useState(false);
  const [content, setContent] = useState<{ kind: ContentKind; card?: HomeCard }>();
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const personal = usePersonalPages();
  const panelId = useId();
  const [selection, setSelection] = useState({ scope: personal.key, id: FIRST_PAGE });
  const [pageName, setPageName] = useState('');
  const [removing, setRemoving] = useState(false);
  const page = selection.scope === personal.key ? personal.pages?.find(candidate => candidate.id === selection.id) : undefined;
  const active = page?.id ?? FIRST_PAGE;
  const draft = editDraft?.scope === personal.key && editDraft?.id === active ? editDraft : undefined;
  const activeIndex = personal.pages?.findIndex(candidate => candidate.id === active) ?? -1;
  const select = (id: string) => {
    setSelection({ scope: personal.key, id });
    setNotice('');
    setError('');
  };
  const doc = home.data?.home;
  const links = doc?.links ?? [];
  const starter = starterCards(catalogue);
  const cards = draft?.cards ?? page?.cards ?? homeCards(doc ?? {}, starter);
  const cardLimit = page ? PAGE_CARD_LIMIT : HOME_LIMIT;
  const key = geometryKey(personal.key, active);
  const initialGeometry = useMemo(() => readGeometry(key), [key]);
  const [savedGeometry, setSavedGeometry] = useState<{ key: string; rects: CardRect[] }>();
  const geometry = reconcileLayout(cards, draft?.geometry ?? (savedGeometry && savedGeometry.key === key ? savedGeometry.rects : initialGeometry));
  const ordered = geometry.flatMap(rect => {
    const card = cards.find(item => item.id === rect.id);
    return card ? [card] : [];
  });
  const title = (id: string) => cards.find(card => card.id === id)?.content?.title ?? cardLabel(id, catalogue, links);
  const options = [...catalogue.cards, ...links.map(link => ({ id: `link:${link.id}`, name: link.name }))];

  async function save() {
    if (!draft || saving) return;
    setSaving(true);
    setError('');
    try {
      if (page) {
        personal.update(current => {
          const latest = current.find(candidate => candidate.id === page.id);
          if (!latest || JSON.stringify(latest.cards) !== JSON.stringify(draft.baseline)) {
            throw new Error('Someone changed these cards. Reopen Edit to see the latest layout.');
          }
          return current.map(candidate => candidate.id === page.id
            ? { ...candidate, name: pageName.trim() || candidate.name, cards: ordered } : candidate);
        });
      } else {
        if (JSON.stringify(ordered) !== JSON.stringify(draft.baseline)) {
          await viaSdk(() => saveHomeCards(sdk.me.home, draft.baseline, ordered));
          await home.reload();
        }
      }
      setDraft(undefined);
      setNotice(page ? 'Page saved in this browser.' : 'Home saved.');
      if (key) {
        setSavedGeometry({ key, rects: geometry });
        try { saveGeometry(key, geometry); }
        catch { setError('The cards were saved, but this browser could not keep their positions.'); }
      }
      requestAnimationFrame(() => document.getElementById(`${panelId}-edit`)?.focus());
    } catch (cause) {
      setError(cause instanceof Error && (page || cause.message.startsWith('Someone changed'))
        ? cause.message : 'Home could not be saved. Try again.');
    } finally {
      setSaving(false);
    }
  }

  function change(next: HomeCard[], message: string) {
    if (!draft || saving || next === cards) return;
    setDraft({ ...draft, cards: next, geometry: reconcileLayout(next, geometry) });
    setNotice(message);
  }

  function place(rect: CardRect) {
    if (!draft || saving) return;
    const before = geometry.find(item => item.id === rect.id);
    if (!before) return;
    const after = placeCard(geometry, rect);
    if (after === geometry) { setNotice('There is no room in that direction.'); return; }
    const resized = before.width !== rect.width || before.height !== rect.height;
    const size = rect.width >= 6 || rect.height >= 5 ? 'large' : 'regular';
    const next = resized ? cards.map(card => card.id === rect.id ? { ...card, size } as HomeCard : card) : cards;
    setDraft({ ...draft, cards: next, geometry: after });
    setNotice(`${title(rect.id)} at column ${rect.x + 1}, row ${rect.y + 1}, ${rect.width} columns wide and ${rect.height} rows high.`);
  }

  function newPage(label: string) {
    const id = uuidv4();
    try {
      personal.update(current => {
        if (current.length >= PAGE_LIMIT) throw new Error('Home has reached its page limit.');
        return [...current, { id, name: label, cards: [] }];
      });
      select(id);
      requestAnimationFrame(() => document.getElementById(`${panelId}-tab-${id}`)?.focus());
    } catch (cause) { setError((cause as Error).message); }
  }

  function movePage(by: number) {
    if (!page) return;
    try {
      personal.update(current => {
        const from = current.findIndex(candidate => candidate.id === page.id);
        return moveCard(current, from, from + by);
      });
      setNotice(by === -1 ? 'Page moved earlier.' : 'Page moved later.');
    } catch (cause) { setError((cause as Error).message); }
  }

  function removePage() {
    if (!page) return;
    try {
      personal.update(current => current.filter(candidate => candidate.id !== page.id));
      setDraft(undefined);
      select(FIRST_PAGE);
      setNotice('Page removed.');
      requestAnimationFrame(() => document.getElementById(`${panelId}-tab-home`)?.focus());
    } catch (cause) { setError((cause as Error).message); }
    setRemoving(false);
  }

  const homeWindow = useRef<HTMLElement>(null);
  const cancel = useCallback(() => {
    setDraft(undefined);
    setError('');
    setGallery(false);
    setContent(undefined);
    setRemoving(false);
    if (!page) void reloadHome();
    requestAnimationFrame(() => document.getElementById(`${panelId}-edit`)?.focus());
  }, [reloadHome, page, panelId]);

  const dirty = !!draft && (pageName.trim() !== (page?.name ?? '') || draft.initial !== JSON.stringify({ cards, geometry }));
  useEffect(() => {
    if (!draft || gallery || content || removing) return;
    const onEscape = (event: KeyboardEvent) => {
      const frame = homeWindow.current?.closest('[data-window-id="home"]');
      if (event.key !== 'Escape' || event.defaultPrevented || !(event.target instanceof Node) || !frame?.contains(event.target)) return;
      event.preventDefault();
      if (saving) return;
      if (dirty) setNotice('Use Done to keep your changes or Cancel to discard them.');
      else cancel();
    };
    // The shell listens on window. Give the active Home editor first refusal inside its frame.
    document.addEventListener('keydown', onEscape);
    return () => document.removeEventListener('keydown', onEscape);
  }, [draft, gallery, content, removing, dirty, saving, cancel]);

  return <section ref={homeWindow} className="home-window" aria-label="Home">
    <header className="home-window-bar">
      <HomeTabs pages={personal.pages} active={active} editing={!!draft} select={select} add={newPage} panelId={panelId} />
      {(page || (doc && !home.error)) && <div className="home-window-actions">
        {draft ? <>
          <Button size="sm" variant="secondary" disabled={saving} onClick={cancel}>Cancel</Button>
          <Button size="sm" disabled={saving} onClick={() => void save()}>{saving ? 'Saving…' : 'Done'}</Button>
        </> : <Button id={`${panelId}-edit`} size="sm" icon="settings" variant="secondary" disabled={!key}
          title={key ? undefined : 'Waiting for the box and account.'} onClick={() => {
          setPageName(page?.name ?? '');
          setDraft({ scope: personal.key, id: active, baseline: page?.cards ?? doc?.widgets ?? [], cards, geometry, initial: JSON.stringify({ cards, geometry }) });
          setNotice(page ? 'Editing page.' : 'Editing Home.');
        }}>{page ? 'Edit page' : 'Edit Home'}</Button>}
      </div>}
    </header>
    <div className="home-window-content" role="tabpanel" id={panelId} aria-labelledby={`${panelId}-tab-${active}`} tabIndex={0}>
      <h1>{page?.name ?? homeGreeting(hub.now, Intl.DateTimeFormat().resolvedOptions().timeZone, name)}</h1>
      {page && <p className="om-hint home-window-local-note">Saved in this browser for your account on this box.</p>}
      {page && draft && <div className="home-window-page-edit">
        <label>Page name <input value={pageName} onChange={event => setPageName(event.target.value)} maxLength={50} /></label>
        <Button size="sm" variant="secondary" disabled={activeIndex <= 0} onClick={() => movePage(-1)}>Move page earlier</Button>
        <Button size="sm" variant="secondary" disabled={activeIndex >= (personal.pages?.length ?? 0) - 1} onClick={() => movePage(1)}>Move page later</Button>
        <Button size="sm" variant="secondary" onClick={() => setRemoving(true)}>Remove page</Button>
      </div>}
      {!page && <ReadState source={home}>{() => null}</ReadState>}
      {(page || (doc && !home.error)) && <>
        {!cards.length && <p>This page is empty.</p>}
        {draft && <p className="om-hint home-window-edit-hint">Drag cards or use the arrow keys. Shift plus an arrow changes size. Home holds up to {cardLimit} cards.</p>}
        <FreeCardGrid editing={!!draft && !saving} layout={geometry} place={place}
          cards={cards.map(card => {
            const kind = contentKind(card.id);
            const address = kind === 'website' && websiteAddress(card.content?.value ?? '');
            return {
              id: card.id, name: title(card.id),
              edit: kind ? () => setContent({ kind, card }) : undefined,
              body: <Card title={title(card.id)} icon={homeCardIcon(card.id)}>
                {kind === 'text' ? <p className="home-content-text">{card.content?.value}</p> : address
                  ? <a href={address} target="_blank" rel="noreferrer">Open website</a> : !kind
                    ? <HomeCardBody id={card.id} catalogue={catalogue} links={links} showBrief={briefOn(doc)} /> : null}
              </Card>,
            };
          })}
          remove={id => {
            if (!page && cards.length === 1) { setNotice('Keep at least one card on Home.'); return; }
            change(cards.filter(card => card.id !== id), `${title(id)} removed.`);
          }}
        />
        {draft && <Button size="sm" variant="secondary" disabled={saving} onClick={() => {
          setDraft({ ...draft, geometry: tidyLayout(geometry) });
          setNotice('Cards packed together. Their sizes stayed the same.');
        }}>Tidy up</Button>}
        {draft && <Button className="home-window-add" icon="plus" variant="secondary" disabled={saving || cards.length >= cardLimit}
          onClick={() => setGallery(true)}>Add a card</Button>}
      </>}
      {error && <p role="alert">{error}</p>}
      {draft && <p role="status">{notice}</p>}
      {!draft && <p className="om-visually-hidden" role="status">{notice}</p>}
    </div>
    <Dialog role="alertdialog" open={removing && !!page && !!draft} onClose={() => setRemoving(false)} title="Remove this page?"
      description="The page and its cards will be removed from this browser."
      actions={<><Button variant="secondary" onClick={() => setRemoving(false)}>Keep page</Button>
        <Button onClick={removePage}>Remove page</Button></>} />
    {content && draft && page && <PageContentEditor kind={content.kind} card={content.card} close={() => setContent(undefined)}
      save={card => {
        const next = content.card ? cards.map(current => current.id === card.id ? card : current) : [...cards, card];
        if (next.length <= cardLimit) change(next, content.card ? 'Card updated.' : 'Card added.');
        setContent(undefined);
      }} />}
    <Dialog open={gallery && !!draft && !content} onClose={() => setGallery(false)} title="Add a card"
      description={`${cards.length} of ${cardLimit} cards on this page.`}
      actions={<Button onClick={() => setGallery(false)}>Done</Button>}>
      {page && <div className="home-window-actions">{CONTENT_KINDS.map(kind => <Button key={kind} size="sm" variant="secondary"
        disabled={cards.length >= cardLimit} onClick={() => setContent({ kind })}>Add {contentName[kind].toLowerCase()}</Button>)}</div>}
      <ul className="omh-gallery">
        {options.map(option => {
          const present = cards.some(card => card.id === option.id);
          return <li key={option.id}>
            <span className="omh-gallery-glyph">{homeCardIcon(option.id)}</span>
            <span className="omh-gallery-text">{option.name}</span>
            {present ? <span>On Home</span> : <Button size="sm" disabled={cards.length >= cardLimit} aria-label={`Add ${option.name}`}
              onClick={() => change([...cards, { id: option.id, size: 'regular' }], `${option.name} added.`)}>Add</Button>}
          </li>;
        })}
      </ul>
    </Dialog>
  </section>;
}

function Card({ title, icon, children }: { title: string; icon: ReactNode; children: ReactNode }) {
  return <article className="home-window-card">
    <h2>{icon}{title}</h2>
    <div>{children}</div>
  </article>;
}
