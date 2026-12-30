// SPDX-License-Identifier: Apache-2.0
// #693, WO-98: OneMind's message about a download. Each step of a download has one line in the person's Inbox, and the
// line's link carries the download's id. This asks the hub where that download is now (GET /v1/files/downloads/{id}, with
// the reader's own rights) and shows what the hub answers: name, place and words all come from there, never from the
// line's text. Lines that are there when the page loads are not shown again. An owner also gets lines about other
// people's held files; those stay in the Inbox and are not this person's message.
import { useEffect, useLayoutEffect, useRef } from 'react';
import type { NotificationItem } from '../api/wiring';
import type { DownloadPlace } from '../files/api';
import { downloadCardPath, fileLocationPath } from '../files/location';

const LINK = /^\/files\/downloads\/(dl_[0-9a-f]{24})$/;
export const GROUP_MS = 10_000; // more than GROUP_MAX files within this time make one message
export const GROUP_MAX = 3;

export const downloadId = (n: Pick<NotificationItem, 'link'>): string | undefined => LINK.exec(n.link ?? '')?.[1];

export interface DownloadToast {
  tone: 'ok' | 'warn' | 'info';
  title: string;
  actions: { label: string; name: string; onClick: () => void }[];
}
export interface DownloadToastDeps {
  me: string | undefined;
  place: (id: string) => Promise<DownloadPlace>;
  show: (t: DownloadToast) => number;
  dismiss: (id: number) => void;
  go: (path: string) => void;
}

export function useDownloadToasts(items: readonly NotificationItem[] | undefined, deps: DownloadToastDeps, scope?: AbortSignal | null) {
  const seen = useRef<Set<string> | null>(null);
  const told = useRef(new Set<string>()); // download id and state: a reminder about the same file says nothing new
  const recent = useRef<{ at: number; toast: number }[]>([]); // files that arrived in the last GROUP_MS, each once
  const shown = useRef<number[]>([]);
  const active = useRef(scope);
  active.current = scope;
  const latest = useRef(deps);
  latest.current = deps;
  useLayoutEffect(() => {
    active.current = scope;
    const dismiss = latest.current.dismiss;
    return () => {
      active.current = null;
      for (const id of shown.current) dismiss(id);
      shown.current = [];
      seen.current = null;
      told.current = new Set();
      recent.current = [];
    };
  }, [scope]);
  useEffect(() => {
    if (!items || scope === null) return;
    if (seen.current === null) {
      seen.current = new Set(items.map((n) => n.id));
      return;
    }
    const ids = new Set<string>();
    for (const n of items) {
      if (seen.current.has(n.id)) continue;
      seen.current.add(n.id);
      const id = downloadId(n);
      if (id && n.read_at === null) ids.add(id);
    }
    if (!ids.size) return;
    void Promise.all([...ids].map((id) => latest.current.place(id).catch(() => undefined))).then((places) => {
      if (active.current !== scope || scope?.aborted) return;
      const { me, dismiss, go } = latest.current;
      const show = (toast: DownloadToast) => {
        const id = latest.current.show(toast);
        // The toast provider keeps at most four toasts, including hovered ones.
        shown.current = [...shown.current.slice(-3), id];
        return id;
      };
      const fresh = places.filter((p): p is DownloadPlace => {
        if (!p || p.state === 'gone' || (p.person_id && p.person_id !== me) || told.current.has(`${p.id}:${p.state}`)) return false;
        told.current.add(`${p.id}:${p.state}`);
        return true;
      });
      for (const p of fresh) {
        if (p.state === 'in_files') continue;
        show({ tone: 'warn', title: p.message, actions: [{ label: 'What now?', name: `What now? ${p.display_name}`, onClick: () => go(downloadCardPath(p.id)) }] });
      }
      const arrived = fresh.filter((p) => p.state === 'in_files' && p.root && p.path);
      if (!arrived.length) return;
      const now = Date.now();
      recent.current = recent.current.filter((r) => now - r.at <= GROUP_MS);
      const count = recent.current.length + arrived.length;
      if (count > GROUP_MAX) {
        for (const toast of new Set(recent.current.map((r) => r.toast))) dismiss(toast);
        const folder = fileLocationPath({ root: arrived[0]!.root!, path: arrived[0]!.path!.replace(/\/[^/]+$/, '') || '/' });
        const toast = show({ tone: 'ok', title: `${count} files are in your Files, under Downloads.`,
          actions: [{ label: 'Show', name: `Show ${count} files in Downloads`, onClick: () => go(folder) }] });
        recent.current = [...recent.current.map((r) => ({ ...r, toast })), ...arrived.map(() => ({ at: now, toast }))];
        return;
      }
      for (const p of arrived) {
        const at = { root: p.root!, path: p.path! };
        const toast = show({ tone: 'ok', title: p.message, actions: [
          { label: 'Open', name: `Open ${p.display_name}`, onClick: () => go(fileLocationPath(at)) },
          { label: 'Show', name: `Show ${p.display_name} in its folder`, onClick: () => go(`${fileLocationPath(at)}&show=1`) },
        ] });
        recent.current.push({ at: now, toast });
      }
    });
  }, [items, scope]);
}
