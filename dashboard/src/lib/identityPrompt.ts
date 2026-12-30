// SPDX-License-Identifier: Apache-2.0
import { useCallback, useRef } from 'react';
import { ApiError } from '../api/types';

let activePrompts = 0;

/** A bounded background check must wait for a fresh request rather than interrupt an open prompt. */
export function claimIdentityPrompt(signal?: AbortSignal): () => void {
  signal?.throwIfAborted();
  if (signal && activePrompts > 0) {
    throw new ApiError(409, 'conflict', 'Finish the current identity check, then try again.', 'identity_busy');
  }
  activePrompts++;
  return () => { activePrompts--; };
}

type Prompt<Value> = {
  signal?: AbortSignal;
  resolve: (value: Value) => void;
  reject: (error: unknown) => void;
};

/** Settle only the exact dialog request, including when an old render's handler is called. */
export function useOwnedIdentityPrompt<Value, Ask extends Prompt<Value>>(
  show: (ask?: Ask) => void,
  cancelled: () => ApiError,
) {
  const pending = useRef<{ ask: Ask; finish: (result?: Value, render?: boolean) => void } | undefined>(undefined);
  const open = useCallback((ask: Ask) => {
    const release = claimIdentityPrompt(ask.signal);
    pending.current?.finish(undefined, false);
    const abort = () => finish();
    const finish = (result?: Value, render = true) => {
      if (pending.current?.ask !== ask) return;
      pending.current = undefined;
      ask.signal?.removeEventListener('abort', abort);
      release();
      if (render) show();
      if (result === undefined) ask.reject(cancelled());
      else ask.resolve(result);
    };
    pending.current = { ask, finish };
    ask.signal?.addEventListener('abort', abort, { once: true });
    show(ask);
  }, [cancelled, show]);
  const done = (ask: Ask, result?: Value) => {
    if (pending.current?.ask === ask) pending.current.finish(result);
  };
  const dispose = useCallback(() => pending.current?.finish(undefined, false), []);
  return { open, done, dispose };
}
