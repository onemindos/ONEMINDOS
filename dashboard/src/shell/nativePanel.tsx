// SPDX-License-Identifier: Apache-2.0
import { useEffect, useRef, type ReactNode } from 'react';
import { Button } from '@onemind/ui';
import { localScreenHost } from './lock/state';
import './nativePanel.css';

/** This selects the layout, never the caller's rights. Only the signed-in shell can render controls. */
export function nativePanel(path: string): "controls" | "stop" | undefined {
  if (!localScreenHost()) return undefined;
  if (path === '/desktop-panel') return 'controls';
  if (path === '/desktop-stop') return 'stop';
  return undefined;
}

export function NativePanelFrame({ title, children, focusClose = false }: { title: string; children: ReactNode; focusClose?: boolean }) {
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => { if (focusClose) closeButton.current?.focus(); }, [focusClose]);
  useEffect(() => {
    const originalTitle = document.title;
    document.title = title;
    const close = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || event.defaultPrevented || document.querySelector('[aria-modal="true"]')) return;
      window.close();
    };
    const lostFocus = () => {
      if (!document.hasFocus() && !document.querySelector('[aria-modal="true"]')) window.close();
    };
    let check: number | undefined;
    const blur = () => { window.clearTimeout(check); check = window.setTimeout(lostFocus, 100); };
    window.addEventListener('keydown', close);
    window.addEventListener('blur', blur);
    return () => {
      window.clearTimeout(check);
      window.removeEventListener('keydown', close);
      window.removeEventListener('blur', blur);
      document.title = originalTitle;
    };
  }, [title]);
  return <main id="om-main" className="dash-native-panel" aria-label={title}>
    <header className="dash-native-panel-title">
      <h1>{title}</h1>
      <Button ref={closeButton} size="sm" variant="ghost" onClick={() => window.close()}>Close</Button>
    </header>
    {children}
  </main>;
}
