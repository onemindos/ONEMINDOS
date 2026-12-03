// SPDX-License-Identifier: Apache-2.0
import { Card, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { useShell } from '../shell/Shell';
import { useSignedIn } from '../session';
import { useSpacesDesktop } from '../shell/spacesDesktop';
import { SpacesHubSettings } from './SpacesHubSettings';

export function SettingsDesktop() {
  const { layout } = useShell();
  const { mock } = useSignedIn();
  const { enabled, setEnabled } = useSpacesDesktop();
  return <div className="dash-stack">
    <PageHeader title="Desktop" />
    <Card>
      {enabled && <p><a href="/fabric">Open NATS Fabric</a></p>}
      <label>
        <input type="checkbox" checked={enabled} onChange={event => setEnabled(event.currentTarget.checked)} aria-describedby="spaces-desktop-hint" />{' '}
        Spaces desktop
      </label>
      <p className="om-hint" id="spaces-desktop-hint">{mock
        ? 'Use the Spaces desktop in this browser. Turn it off for the classic layout.'
        : 'Your desktop is Spaces. Turn this off to use the classic layout; the choice is saved on your box and follows you to every browser.'}</p>
      {enabled && <Link to="/overview">Open OneMind overview</Link>}
      {enabled && <a href="/stop">Open Stop</a>}
    </Card>
    {enabled && <Card title="Spaces">
      <div className="dash-actions"><Link to="/spaces-apps">Open Apps</Link><Link to="/health">Open Health</Link></div>
    </Card>}
    {enabled && layout === 'desktop' && <Link to="/spaces?chooser=1">Open saved spaces</Link>}
    {enabled && <SpacesHubSettings />}
  </div>;
}
