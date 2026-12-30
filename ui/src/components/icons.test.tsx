// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { AppIcon } from './AppIcon';
import { Icon } from './Icon';
import { ShellIcon } from '../shell/icons';
import iconSource from './Icon.tsx?raw';
import shellSource from '../shell/icons.tsx?raw';
import statusSource from './StatusGlyph.tsx?raw';
import categorySource from '../store/CategoryIcon.tsx?raw';
import settingsSource from '../settings/primitives.tsx?raw';

it('renders the Lucide interface glyphs with the existing icon accessibility contract', () => {
  const { container } = render(<>
    <Icon name="search" size={18} label="Find" className="test-icon" />
    <ShellIcon name="passkey" size={24} />
  </>);
  expect(screen.getByRole('img', { name: 'Find' })).toHaveClass('om-icon', 'test-icon');
  expect(container.lastElementChild).toHaveAttribute('aria-hidden', 'true');
  expect(container).toMatchSnapshot();
});

it('uses the Phosphor duotone glyph and both stops of the shared identity', () => {
  const { container } = render(<AppIcon app={{ id: 'notes', name: 'Notes', icon: 'NotePencil', color: '#6D55C0' }} size={40} />);
  const tile = container.firstElementChild as HTMLElement;
  expect(tile).toHaveAttribute('aria-hidden', 'true');
  expect(tile.style.getPropertyValue('--om-app-icon-a')).toBe('#7758d5');
  expect(tile.style.getPropertyValue('--om-app-icon-b')).toBe('#4930a4');
  expect(tile.querySelector('svg [opacity="0.2"]')).toBeInTheDocument();
  expect(tile).toMatchSnapshot();
});

it('uses a Phosphor fallback for a future manifest glyph and keeps supplied logo images', () => {
  const { container } = render(<>
    <AppIcon app={{ id: 'next', name: 'Next', icon: 'FutureGlyph' }} />
    <AppIcon app={{ id: 'home', name: 'OneMind', icon: '/brand/onemind.png', color: '#3762AB' }} />
    <AppIcon app={{ id: 'legacy', name: 'Legacy', icon: '/brand/legacy.png', color: '#384877' }} />
    <AppIcon app={{ id: 'market-example', name: 'Example', icon: '/icons/example.png' }} />
  </>);
  expect(container.firstElementChild?.querySelector('svg [opacity="0.2"]')).toBeInTheDocument();
  expect(Array.from(container.querySelectorAll('img'), (img) => img.getAttribute('src')))
    .toEqual(['/brand/onemind.png', '/brand/legacy.png', '/icons/example.png']);
  expect(container.firstElementChild).toMatchSnapshot();
});

it('keeps individual library imports and has no hand-authored interface path data', () => {
  for (const source of [iconSource, shellSource, statusSource, categorySource, settingsSource]) {
    // QR code paths are generated from their data, not authored interface glyphs.
    expect(source).not.toMatch(/<path\s+d=(?!\{path\})|['"]M\d[\d.]+\s/);
    expect(source).not.toMatch(/import\s+\*\s+as.*(?:lucide|phosphor)/);
  }
  for (const source of [iconSource, shellSource]) expect(source).not.toMatch(/<\s*(?:svg|path|circle|line|polyline|polygon|rect)\b/);
});
