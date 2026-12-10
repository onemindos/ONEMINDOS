// SPDX-License-Identifier: Apache-2.0
// The plain words for a read that has nothing to show, shared by every hub-page screen.
import type { ReactNode } from 'react';
import { refreshMessage } from '../api/errors';
import type { HubRead } from '../lib/hubRead';
import { ErrorDetails, Loading, Notice } from '../ui/bits';

export function ReadGate({ read, what, owner, absent, children }: {
  read: HubRead;
  what: string;
  /** The page is owner only: a 403 reads as such. */
  owner?: boolean;
  /** What to say when this box does not serve the route. */
  absent?: string;
  children: (data: unknown) => ReactNode;
}) {
  if (read.state === 'loading') return <Loading what={what} />;
  if (read.state === 'forbidden') return <Notice tone="warn" text={owner ? `Only an owner can see ${what}.` : `This sign-in may not read ${what}.`} />;
  if (read.state === 'absent') return <Notice text={absent ?? `This box does not offer ${what} to the phone yet. Nothing is shown rather than a guess.`} />;
  if (read.state === 'error') return (
    <>
      <Notice tone="bad" text={read.error?.code === 'network' ? refreshMessage(read.error) : `Could not read ${what}. Try again in a moment.`} />
      {read.error && <ErrorDetails error={read.error} />}
    </>
  );
  return <>{children(read.data)}</>;
}
