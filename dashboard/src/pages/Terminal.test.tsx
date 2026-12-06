// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { rescueTerminalUrl, TerminalPage } from './Terminal';

afterEach(() => vi.unstubAllGlobals());

it('opens the rescue console terminal on the same box, in a new tab, and asks the gateway for nothing', () => {
  const fetchMock = vi.fn<typeof fetch>();
  vi.stubGlobal('fetch', fetchMock);
  render(<TerminalPage from="https://onemind.local/apps/terminal?x=1#y" />);
  const link = screen.getByRole('link', { name: 'Open the terminal' });
  expect(link).toHaveAttribute('href', 'https://onemind.local:7443/terminal');
  expect(link).toHaveAttribute('target', '_blank');
  expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  expect(document.body.textContent).toContain('sudo onemindd rescue terminal enable');
  expect(document.body.textContent).toContain('onemind login --hub http://127.0.0.1:8080');
  expect(document.body.textContent).toMatch(/account password does it instead/);
  expect(fetchMock).not.toHaveBeenCalled();
});

it('keeps the host of an address the owner typed, IPv6 included, and always uses HTTPS on 7443', () => {
  expect(rescueTerminalUrl('http://onemind-box.local:8080/terminal')).toBe('https://onemind-box.local:7443/terminal');
  expect(rescueTerminalUrl('https://[fd00::20]/')).toBe('https://[fd00::20]:7443/terminal');
});
