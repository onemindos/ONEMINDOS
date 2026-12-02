// SPDX-License-Identifier: Apache-2.0
import { Link } from 'react-router';
import { Card } from '@onemind/ui';
import { Load } from '../pages/parts';
import { useSignedIn } from '../session';
import { useBuiltinApps } from './registry';

export function BuiltinAppDirectory() {
  const { mock } = useSignedIn();
  const apps = useBuiltinApps();
  if (mock || apps.error?.status === 404) return null;
  return <Card title="Open a built-in app" as="section">
    <Load res={apps} what="Built-in app directory">{(rows) => rows.length
      ? <ul>{rows.map((app) => <li key={app.id}><Link to={app.route}>{app.name}</Link></li>)}</ul>
      : <p role="status">No built-in apps are available for this account.</p>}</Load>
  </Card>;
}
