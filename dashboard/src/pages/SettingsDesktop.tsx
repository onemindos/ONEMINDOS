// SPDX-License-Identifier: Apache-2.0
import { Card, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { useShell } from '../shell/Shell';
import { useSpacesPreview } from '../shell/spacesPreview';
import { SpacesHubSettings } from './SpacesHubSettings';

export function SettingsDesktop() {
  const { layout } = useShell();
  const { enabled, setEnabled } = useSpacesPreview();
  return <div className="dash-stack">
    <PageHeader title="Desktop" />
    <Card>
      {enabled && <p><a href="/fabric">Open NATS Fabric</a></p>}
      <label>
        <input type="checkbox" checked={enabled} onChange={event => setEnabled(event.currentTarget.checked)} aria-describedby="spaces-preview-hint" />{' '}
        Spaces (preview)
      </label>
      <p className="om-hint" id="spaces-preview-hint">Try the Spaces desktop in this browser.</p>
      {enabled && <p><Link to="/overview">Open OneMind overview</Link></p>}
      {enabled && <p><a href="/stop">Open Stop</a></p>}
    </Card>
    {enabled && (layout === 'desktop' ? <Link to="/spaces?chooser=1">Open saved spaces</Link> : <SpacesHubSettings />)}
    {enabled && <Card title="Preview spaces">
      <div className="dash-actions"><Link to="/spaces-apps">Open Apps</Link><Link to="/health">Open Health</Link></div>
    </Card>}
  </div>;
}
