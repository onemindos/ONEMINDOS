// SPDX-License-Identifier: Apache-2.0
// Settings → Status line (Android): an optional quiet notification that says whether OneMind is stopped, needs
// you, or is calm, with a Stop… button that opens the hold sheet. Off until switched on. The Quick Settings tiles
// are added from the system's own tile editor and need no switch.
import { useState } from 'react';
import { allowNotifications } from '../device/notifications';
import { setStatusNotification, statusNotificationOn, statusSurfaceAvailable } from '../lib/statusSurface';
import { Button, Card, H2, P } from '../ui/bits';

export function StatusSurfaceSection() {
  const [on, setOn] = useState(() => statusNotificationOn());
  const [msg, setMsg] = useState<string>();
  if (!statusSurfaceAvailable()) return null;

  async function toggle() {
    setMsg(undefined);
    if (on) {
      setStatusNotification(false);
      setOn(false);
      return;
    }
    if (!(await allowNotifications())) {
      setMsg('Allow notifications for OneMind in the phone settings first. Nothing was turned on.');
      return;
    }
    setStatusNotification(true);
    setOn(true);
  }

  return (
    <Card testID="status-surface">
      <H2>Status line</H2>
      <P muted>
        A quiet notification that says whether OneMind is stopped, needs you, or is calm. The lock screen shows only the
        word OneMind. Its Stop… button opens the hold sheet; it never stops anything by itself. You can also add the Stop
        and Needs you tiles from your Quick Settings editor.
      </P>
      <Button testID="status-surface-toggle" label={on ? 'Turn off the status line' : 'Turn on the status line'}
        variant={on ? 'secondary' : 'primary'} onPress={() => void toggle()} />
      {msg && <P small>{msg}</P>}
    </Card>
  );
}
