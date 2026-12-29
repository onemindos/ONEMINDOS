// SPDX-License-Identifier: Apache-2.0
// /files/downloads/<id>: where the Inbox line of a download leads, on every device. It asks the hub where the download is
// now, with the reader's own rights, and goes there: to the file, or to its card on Held downloads. The hub answers the
// same for a download that is not this person's and for one it no longer knows, so no name is shown for either.
import { useMemo } from 'react';
import { Link, Navigate, useParams } from 'react-router';
import { PageHeader } from '@onemind/ui';
import { ApiError } from '../api/types';
import { FilesApi, type DownloadPlace } from '../files/api';
import { downloadCardPath, fileLocationPath, NO_LONGER_THERE } from '../files/location';
import { usePoll } from '../lib/hooks';
import { useSignedIn } from '../session';
import { useShell } from '../shell/Shell';
import { Load } from './parts';

/** The one sentence for a file that was moved or deleted, and the way to the folder it was put in. A guest has no such folder. */
export function NoLongerThere({ person }: { person?: string }) {
  const { role } = useShell();
  return <p role="status">{NO_LONGER_THERE}{role !== 'guest' && <> <Link to={person ? fileLocationPath({ root: `home:${person}`, path: '/Downloads' }) : '/files'}>Open the Downloads folder</Link></>}</p>;
}

/** Where the hub says a download is now, or null when it is not this person's or the hub no longer knows it. */
const placeOf = (api: FilesApi, id: string): Promise<DownloadPlace | null> => api.downloadPlace(id).catch((e: unknown) => {
  if (e instanceof ApiError && e.status === 404) return null;
  throw e;
});

/** On Held downloads: the download somebody was sent here for is not held any more. It arrived in Files, or it is gone. */
export function NotHeldNow({ api, id, me }: { api: FilesApi; id: string; me?: string }) {
  const place = usePoll(() => placeOf(api, id), 0);
  return <Load res={place} what="Looking for the file">{(p) => !p || p.state === 'gone' ? <NoLongerThere person={me} />
    : <p role="status">{p.message}{p.root === `home:${me}` && p.path && <> <Link to={fileLocationPath({ root: p.root, path: p.path })}>Open {p.display_name}</Link></>}</p>}</Load>;
}

/** One page per download: going from one Inbox line to the next asks the hub again. */
export function FileDownload() {
  const { id = '' } = useParams();
  return <OneDownload key={id} id={id} />;
}

function OneDownload({ id }: { id: string }) {
  const { token, mock, account, principal } = useSignedIn();
  const api = useMemo(() => new FilesApi(token), [token]);
  const me = account?.id ?? principal?.id;
  const place = usePoll<DownloadPlace | null>(() => mock ? Promise.resolve(null) : placeOf(api, id), 0);
  return <div className="dash-stack">
    <PageHeader title="Download" />
    <Load res={place} what="Looking for the file">{(p) => {
      if (!p || p.state === 'gone') return <NoLongerThere person={me} />;
      if (p.state !== 'in_files') return <Navigate to={downloadCardPath(p.id)} replace />;
      return p.root === `home:${me}` && p.path ? <Navigate to={fileLocationPath({ root: p.root, path: p.path })} replace />
        : <p role="status">{p.message}</p>;
    }}</Load>
  </div>;
}
