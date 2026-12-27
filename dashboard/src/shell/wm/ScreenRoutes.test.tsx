// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { act, render, screen } from '@testing-library/react';
import { createMemoryRouter, createPath, RouterProvider, useLocation } from 'react-router';
import { expect, it, vi } from 'vitest';
import { ScreenRoutes } from './ScreenRoutes';

// What a page is told, one line per drawing.
const seen = vi.hoisted(() => [] as string[]);
vi.mock('../../pages/Files', () => ({
  Files: () => {
    const { search, state } = useLocation();
    seen.push(`${search || 'folder'} ${(state as { opened?: string } | null)?.opened ?? 'from outside'}`);
    return <p>Files page</p>;
  },
}));

/** A window saves the browser's path after it was drawn, so its own path is one render behind. */
function Window() {
  const path = createPath(useLocation());
  const [saved, setSaved] = useState(path);
  return <><ScreenRoutes location={saved} /><button onClick={() => setSaved(path)}>Save the path</button></>;
}

it('gives a page the state of its own path while the window is still one step behind the browser', async () => {
  const router = createMemoryRouter([{ path: '*', element: <Window /> }], { initialEntries: ['/files'] });
  render(<RouterProvider router={router} />);
  await screen.findByText('Files page');
  const save = () => act(async () => screen.getByRole('button', { name: 'Save the path' }).click());
  await act(() => router.navigate('/files?path=%2Fa.txt', { state: { opened: 'here' } }));
  await save();
  expect(seen.at(-1)).toBe('?path=%2Fa.txt here');
  seen.length = 0;
  await act(() => router.navigate(-1));
  await save();
  expect(seen.at(-1)).toBe('folder from outside');
  expect(seen).not.toContain('?path=%2Fa.txt from outside');
});
