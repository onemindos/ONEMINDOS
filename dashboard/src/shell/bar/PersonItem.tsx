// SPDX-License-Identifier: Apache-2.0
import { href } from '../routes';
import { BarItem } from './barItem';
import { Group, Row } from './parts';

export function PersonItem({ initial, id, name, role, onLock, onSignOut }: {
  initial: string; id?: string; name?: string; role?: string; onLock?: () => void; onSignOut: () => void;
}) {
  const shown = name ?? id;
  return <BarItem id="person" title={shown ?? 'Account'} label={shown ? `Account: ${shown}` : 'Account'} className="bar-person" content={<span className="dsk-avatar" aria-hidden="true">{initial}</span>}>
    {({ run }) => <>
      {shown && <div className="bar-who"><span className="dsk-avatar dsk-avatar-lg" aria-hidden="true">{initial}</span>
        <span><strong>{shown}</strong><span className="bar-hint">{[...new Set([id, role])].filter(word => word && word !== shown).join(' · ')}</span></span></div>}
      <Group label="Account"><Row icon="user" href={href.setting('account')}>My account</Row></Group>
      <Group label="Leave">
        {onLock && <Row icon="lock" onClick={() => run(onLock)}>Lock screen</Row>}
        <Row icon="sign-out" onClick={() => run(onSignOut)}>Sign out</Row>
      </Group>
    </>}
  </BarItem>;
}
