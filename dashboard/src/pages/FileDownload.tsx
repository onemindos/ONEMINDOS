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
import { Load } from './parts';

/** The one sentence for a file that was moved or deleted, and the way to the folder it was put in. */
export function NoLongerThere({ person }: { person?: string }) {
  return <p role="status">{NO_LONGER_THERE} <Link to={person ? fileLocationPath({ root: `home:${person}`, path: '/Downloads' }) : '/files'}>Open the Downloads folder</Link></p>;
}

export function FileDownload() {
  const { id = '' } = useParams();
  const { token, mock, account, principal } = useSignedIn();
  const api = useMemo(() => new FilesApi(token), [token]);
  const me = account?.id ?? principal?.id;
  const place = usePoll<DownloadPlace | null>(() => mock ? Promise.resolve(null) : api.downloadPlace(id).catch((e: unknown) => {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }), 0);
  return <div className="dash-stack">
    <PageHeader title="Download" />
    <Load key={id} res={place} what="Looking for the file">{(p) => {
      if (!p || p.state === 'gone') return <NoLongerThere person={me} />;
      if (p.state !== 'in_files') return <Navigate to={downloadCardPath(p.id)} replace />;
      return p.root === `home:${me}` && p.path ? <Navigate to={fileLocationPath({ root: p.root, path: p.path })} replace />
        : <p role="status">{p.message}</p>;
    }}</Load>
  </div>;
}
