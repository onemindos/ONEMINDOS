// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { NetworkError, OneMindError, UnexpectedResponseError, type OneMind } from '@onemind/sdk';
import { LAYOUTS, type SpacesDocument } from './model';

type SpacesApi = OneMind['me']['spaces'];
type Snapshot = Awaited<ReturnType<SpacesApi['get']>>;
interface State {
  api?: SpacesApi;
  data?: Snapshot;
  revision: number;
  saved: number;
  saving: boolean;
  error?: string;
  unauthenticated?: boolean;
}
const initial: State = { revision: 0, saved: 0, saving: false };
const READ_BACKOFF = [2_000, 5_000, 10_000, 15_000] as const;

/** Check the document structure the shell uses before it can choose a layout or save changes. */
function checkedSnapshot(data: Snapshot): Snapshot {
  const doc = data.spaces;
  if (!doc || doc.version !== 1 || (doc.classic_desktop !== undefined && typeof doc.classic_desktop !== 'boolean')
    || !Array.isArray(doc.spaces)
    || !doc.spaces.some(space => space?.id === doc.active_space_id)
    || !doc.spaces.every(space => space && typeof space.id === 'string' && typeof space.name === 'string'
      && (space.kind === 'panels' || space.kind === 'desktop') && Object.hasOwn(LAYOUTS, space.layout)
      && Number.isFinite(space.split) && typeof space.wallpaper === 'string'
      && Array.isArray(space.slots) && space.slots.every(slot => slot && Array.isArray(slot.tabs)
        && slot.tabs.every(tab => typeof tab === 'string') && Number.isInteger(slot.active_tab)
        && slot.active_tab >= 0 && slot.active_tab < slot.tabs.length)
      && (space.saved_layouts === undefined || Array.isArray(space.saved_layouts)))) {
    throw new Error('The box returned an invalid Spaces document.');
  }
  return data;
}
/** What the hub said, as a sentence: without the status and the code the SDK puts in front ("HTTP 403 permission_denied: "). */
function errorText(error: unknown, retries = false) {
  const said = (error instanceof Error ? error.message : String(error ?? '')).replace(/^(HTTP \d+ )?[a-z_]+: /, '').trim();
  const missing = !said || error instanceof NetworkError || (error instanceof UnexpectedResponseError
    && (/^HTTP \d+ without the OneMind error body$/.test(said) || said === 'the hub did not answer with JSON (a proxy in the way?)'));
  if (missing) return retries
    ? 'OneMind is not answering yet. It tries again by itself.'
    : 'OneMind is not answering yet.';
  return `${said.charAt(0).toUpperCase()}${said.slice(1)}${/[.!?…]$/.test(said) ? '' : '.'}`;
}

/** Keep the user's hub document and only one If-Match save in flight at a time. */
export function useSpaces(api: SpacesApi | undefined) {
  const [stored, setState] = useState<State>({ ...initial, api });
  // One object per answer and client: the save effect below depends on it, so it may not be new on every render.
  const state = useMemo<State>(() => (stored.api === api ? stored : { ...initial, api }), [stored, api]);
  if (stored.api !== api) setState(state);
  const [reload, setReload] = useState(0);
  const epoch = useRef(0);
  useEffect(() => {
    if (!api) return;
    const source = api;
    const generation = ++epoch.current;
    let step = 0;
    let timer: number | undefined;
    const online = () => {
      if (timer === undefined) return;
      window.clearTimeout(timer);
      void read();
    };
    async function read() {
      timer = undefined;
      try {
        const data = checkedSnapshot(await source.get());
        if (epoch.current !== generation) return;
        window.removeEventListener('online', online);
        setState(current => current.api === api ? { ...initial, api, data } : current);
      } catch (error) {
        if (epoch.current !== generation) return;
        const unauthenticated = error instanceof OneMindError && error.status === 401;
        setState(current => current.api === api ? { ...initial, api, error: errorText(error, !unauthenticated), unauthenticated } : current);
        if (unauthenticated) window.removeEventListener('online', online);
        else {
          timer = window.setTimeout(read, READ_BACKOFF[step]);
          step = Math.min(step + 1, READ_BACKOFF.length - 1);
        }
      }
    }
    window.addEventListener('online', online);
    void read();
    return () => {
      epoch.current += 1;
      window.clearTimeout(timer);
      window.removeEventListener('online', online);
    };
  }, [api, reload]);

  useEffect(() => {
    if (!api || !state.data || state.saving || state.error || state.saved === state.revision) return;
    const { spaces, etag } = state.data;
    const generation = epoch.current;
    const timer = window.setTimeout(() => {
      if (epoch.current !== generation) return;
      setState(current => current.api === api ? { ...current, saving: true } : current);
      api.save(spaces, etag).then(checkedSnapshot).then(data => {
        if (epoch.current !== generation) return;
        setState(current => current.api === api ? ({
          ...current, saving: false, saved: state.revision,
          data: current.revision === state.revision ? data : { spaces: current.data!.spaces, etag: data.etag },
        }) : current);
      }, error => {
        if (epoch.current === generation) setState(current => current.api === api ? { ...current, saving: false, error: errorText(error) } : current);
      });
    }, 350);
    return () => window.clearTimeout(timer);
  }, [api, state]);

  const update = useCallback((change: (doc: SpacesDocument) => SpacesDocument) => {
    setState(current => {
      if (current.api !== api || !current.data) return current;
      const spaces = change(current.data.spaces);
      if (spaces === current.data.spaces) return current;
      return { ...current, revision: current.revision + 1, data: { ...current.data, spaces } };
    });
  }, [api]);

  return {
    doc: api ? state.data?.spaces : undefined, error: state.error,
    pending: state.saved !== state.revision,
    saving: state.saving,
    update,
    retry: () => setState(current => ({ ...current, error: undefined })),
    reload: () => {
      if (state.unauthenticated) return;
      setState({ ...initial, api });
      setReload(count => count + 1);
    },
  };
}
