// SPDX-License-Identifier: Apache-2.0
import { useLayoutEffect, useRef } from 'react';
import { Link } from 'react-router';
import { formatAgo } from '@onemind/ui';

export function NotificationRecovery({ onRetry, alertsHref, ageSeconds }: {
  onRetry: () => void;
  alertsHref?: string;
  ageSeconds?: number;
}) {
  const retry = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    if (document.activeElement === document.body) retry.current?.focus({ preventScroll: true });
  }, []);
  return <div className="dash-stack">
    <p role="status">Critical alert status is unavailable.{ageSeconds === undefined ? '' : ` Last checked ${formatAgo(ageSeconds)}.`}</p>
    <div className="dash-actions">
      <button ref={retry} type="button" className="om-btn om-btn-secondary om-btn-sm" onClick={onRetry}>Try again</button>
      {alertsHref && <Link to={alertsHref}>All alerts</Link>}
    </div>
  </div>;
}
