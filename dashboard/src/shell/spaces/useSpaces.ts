// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useRef, useState } from 'react';
import type { OneMind } from '@onemind/sdk';
import type { SpacesDocument } from './model';

type SpacesApi = OneMind['me']['spaces'];
type Snapshot = Awaited<ReturnType<SpacesApi['get']>>;
interface State {
  data?: Snapshot;
  revision: number;
  saved: number;
  saving: boolean;
  error?: string;
}
const initial: State = { revision: 0, saved: 0, saving: false };
const errorText = (error: unknown) => error instanceof Error ? error.message : String(error);

/** Keep the user's hub document and only one If-Match save in flight at a time. */
export function useSpaces(api: SpacesApi | undefined) {
  const [state, setState] = useState<State>(initial);
  const [reload, setReload] = useState(0);
  const epoch = useRef(0);
  useEffect(() => {
    if (!api) return;
    const generation = ++epoch.current;
    api.get().then(data => {
      if (epoch.current === generation) setState({ ...initial, data });
    }, error => {
      if (epoch.current === generation) setState({ ...initial, error: errorText(error) });
    });
    return () => { epoch.current += 1; };
  }, [api, reload]);

  useEffect(() => {
    if (!api || !state.data || state.saving || state.error || state.saved === state.revision) return;
    const { spaces, etag } = state.data;
    const generation = epoch.current;
    const timer = window.setTimeout(() => {
      setState(current => ({ ...current, saving: true }));
      api.save(spaces, etag).then(data => {
        if (epoch.current !== generation) return;
        setState(current => ({
          ...current, saving: false, saved: state.revision,
          data: current.revision === state.revision ? data : { spaces: current.data!.spaces, etag: data.etag },
        }));
      }, error => {
        if (epoch.current === generation) setState(current => ({ ...current, saving: false, error: errorText(error) }));
      });
    }, 350);
    return () => window.clearTimeout(timer);
  }, [api, state]);

  const update = useCallback((change: (doc: SpacesDocument) => SpacesDocument) => {
    setState(current => {
      if (!current.data) return current;
      const spaces = change(current.data.spaces);
      if (spaces === current.data.spaces) return current;
      return { ...current, revision: current.revision + 1, data: { ...current.data, spaces } };
    });
  }, []);

  return {
    doc: api ? state.data?.spaces : undefined, error: state.error,
    pending: state.saved !== state.revision,
    update,
    retry: () => setState(current => ({ ...current, error: undefined })),
    reload: () => { setState(initial); setReload(count => count + 1); },
  };
}
