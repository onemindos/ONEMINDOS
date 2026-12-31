// SPDX-License-Identifier: Apache-2.0
import { useCallback, useContext, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { OneMindError, type OneMind } from '@onemind/sdk';
import { ApiError } from '../../api/types';
import { isLocked } from '../../lib/browserSession';
import { viaSdk } from '../../lib/gateway';
import { Unseen, UNSEEN_MS, type Polled } from '../../lib/hooks';
import { steadyNow, wallTime } from '../../lib/steadyClock';
import { useSession } from '../../session';

const EVERY_MS = 30_000;
const refused = (e: ApiError | OneMindError) => e.status === 401 || e.status === 403;

type Snapshot<T> = Pick<Polled<T>, 'data' | 'error' | 'loading' | 'fetchedAt'> & { denied: boolean; revision: number };

/** The Storage screens can retain a reading through loss of contact. A refusal ends that reading's lifetime. */
export function useStorageRead<T>(client: OneMind, read: (client: OneMind) => Promise<unknown>, parse: (value: unknown) => T) {
  const { signOut } = useSession();
  const unseen = useContext(Unseen);
  const [snapshot, setSnapshot] = useState<Snapshot<T>>({
    data: undefined, error: undefined, loading: true, fetchedAt: undefined, denied: false, revision: 0,
  });
  const requests = useRef({ active: false, sent: 0, settled: 0, accessSettled: 0, revision: 0, sentAt: 0 });
  useLayoutEffect(() => {
    const order = requests.current;
    order.active = true;
    return () => {
      order.active = false;
      order.accessSettled = order.settled = order.sent;
    };
  }, []);

  const withdraw = useCallback((error: ApiError) => {
    const order = requests.current;
    // Only a check started after withdrawal can recover the view. Pending reads can belong to the old access.
    order.accessSettled = order.settled = order.sent;
    setSnapshot({ data: undefined, error, loading: false, fetchedAt: undefined, denied: true, revision: ++order.revision });
  }, []);

  const reload = useCallback(async () => {
    const order = requests.current;
    if (!order.active) return;
    const seq = ++order.sent;
    order.sentAt = steadyNow();
    try {
      const data = parse(await viaSdk(() => read(client)));
      if (!order.active || seq <= order.settled) return;
      order.accessSettled = order.settled = seq;
      setSnapshot({ data, error: undefined, loading: false, fetchedAt: steadyNow(), denied: false, revision: order.revision });
    } catch (e) {
      if (!order.active) return;
      const error = e instanceof ApiError ? e : new ApiError(0, 'unknown', String(e));
      if (refused(error)) {
        // A newer outage says nothing about access. A newer authorized answer does.
        if (seq <= order.accessSettled) return;
        withdraw(error);
        if (error.status === 401 && !isLocked(error)) signOut();
      } else if (seq > order.settled) {
        order.settled = seq;
        setSnapshot((previous) => previous.denied ? previous : { ...previous, error, loading: false });
      }
    }
  }, [client, read, parse, signOut, withdraw]);

  useEffect(() => { void reload(); }, [reload]);
  useEffect(() => {
    if (!unseen && steadyNow() - requests.current.sentAt >= EVERY_MS) void reload();
    const id = window.setInterval(() => void reload(), unseen ? UNSEEN_MS : EVERY_MS);
    return () => window.clearInterval(id);
  }, [reload, unseen]);

  const { revision, fetchedAt } = snapshot;
  const isCurrent = () => requests.current.active && requests.current.revision === revision;
  const refuseAction = (e: unknown) => {
    if (!isCurrent() || !(e instanceof OneMindError || e instanceof ApiError) || !refused(e)) return;
    withdraw(e instanceof ApiError ? e : new ApiError(e.status, e.status === 401 ? 'unauthenticated' : 'permission_denied', e.message, e.reason));
  };
  return { ...snapshot, fetchedAt: fetchedAt === undefined ? undefined : wallTime(fetchedAt), asked: { fetchedAt }, reload, isCurrent, refuseAction };
}
