// SPDX-License-Identifier: Apache-2.0
import { Card, PageHeader } from '@onemind/ui';
import { Link } from 'react-router';
import { useSpacesPreview } from '../shell/spacesPreview';

export function SettingsDesktop() {
  const { enabled, setEnabled } = useSpacesPreview();
  return <div className="dash-stack">
    <PageHeader title="Desktop" />
    <Card>
      <label>
        <input type="checkbox" checked={enabled} onChange={event => setEnabled(event.currentTarget.checked)} aria-describedby="spaces-preview-hint" />{' '}
        Spaces (preview)
      </label>
      <p className="om-hint" id="spaces-preview-hint">Try the Spaces desktop in this browser.</p>
    </Card>
    {enabled && <Card title="Preview spaces">
      <div className="dash-actions"><Link to="/spaces-apps">Open Apps</Link><Link to="/health">Open Health</Link></div>
    </Card>}
  </div>;
}
