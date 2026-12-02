// SPDX-License-Identifier: Apache-2.0
import { Navigate, useLocation } from 'react-router';
import { useShell } from '../Shell';
import { useSpacesPreview } from '../spacesPreview';

export default function SpacesEntry() {
  const { search } = useLocation();
  const { enabled } = useSpacesPreview();
  const { layout } = useShell();
  return <Navigate to={enabled && layout === 'desktop' ? `/${search}` : '/settings/desktop'} replace />;
}
