// SPDX-License-Identifier: Apache-2.0
import { createContext, useContext, useLayoutEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from 'react';
import { useSignedIn } from '../session';
import { localScreenHost } from '../shell/lock/state';
import type { Hub } from './hub';

export function notificationHubAvailable(hub: Pick<Hub, 'state'> & Partial<Pick<Hub, 'heldAt'>>) {
  // The aggregate age includes the app catalogue, whose normal poll is 30 seconds.
  // Individual preview reads discard their own data on failure.
  return hub.state !== 'silent' && hub.heldAt === undefined;
}

const LockRequest = createContext<{ pending: boolean; setPending: (pending: boolean) => void }>({
  pending: false,
  setPending: () => {},
});

export function NotificationPrivacy({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState(false);
  return <LockRequest.Provider value={{ pending, setPending }}>{children}</LockRequest.Provider>;
}

export const useNotificationLockRequest = () => useContext(LockRequest).setPending;

function subscribeOnline(change: () => void) {
  window.addEventListener('online', change);
  window.addEventListener('offline', change);
  return () => {
    window.removeEventListener('online', change);
    window.removeEventListener('offline', change);
  };
}

/** A fresh grant check is needed after lock, reconnect or a change of person. */
export function useNotificationScope(available = true): AbortSignal | null {
  const { api, person, principal, account, waiting, locked } = useSignedIn();
  const { pending } = useContext(LockRequest);
  const online = useSyncExternalStore(subscribeOnline, () => navigator.onLine);
  const identity = account?.id ?? principal?.id;
  // The network indicator cannot tell whether the same-origin loopback hub answers.
  const enabled = available && (online || localScreenHost()) && !!identity && !waiting && !locked && !pending;
  const scope = useMemo(() => enabled ? { api, person, identity, online } : null, [api, person, identity, online, enabled]);
  const [request, setRequest] = useState<{ scope: object; signal: AbortSignal }>();
  useLayoutEffect(() => {
    if (!scope) return;
    const controller = new AbortController();
    setRequest({ scope, signal: controller.signal });
    return () => controller.abort();
  }, [scope]);
  return request?.scope === scope && !request.signal.aborted ? request.signal : null;
}
