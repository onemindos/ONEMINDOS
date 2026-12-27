// SPDX-License-Identifier: Apache-2.0
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import { ContextMenu } from './ContextMenu';

function setup(kiosk = false) {
  const open = vi.fn();
  const rename = vi.fn();
  const normal = vi.fn();
  render(<ContextMenu label="Report actions" kiosk={kiosk} actions={[
    { label: 'Open', run: open },
    { label: 'Rename', run: rename, unavailable: 'Read-only here.' },
    { label: 'History', run: vi.fn() },
  ]}>{(trigger, hint) => <div {...trigger}>
    <button {...hint} onClick={normal}>Report</button>
    <input aria-label="Search" />
    <a href="https://example.com/">Outside link</a>
    <span>Selected text</span>
  </div>}</ContextMenu>);
  return { target: screen.getByRole('button', { name: 'Report' }), open, rename, normal };
}

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

it.each(['right-click', 'Menu', 'Shift+F10'])('opens at the target with %s and restores focus on Escape or Tab', (input) => {
  const { target } = setup();
  target.focus();
  if (input === 'right-click') fireEvent.contextMenu(target, { button: 2, clientX: 80, clientY: 45 });
  else fireEvent.keyDown(target, { key: input === 'Menu' ? 'ContextMenu' : 'F10', shiftKey: input === 'Shift+F10' });
  const menu = screen.getByRole('menu', { name: 'Report actions' });
  const first = screen.getByRole('menuitem', { name: 'Open' });
  expect(first).toHaveFocus();
  fireEvent.keyDown(first, { key: input === 'Menu' ? 'Tab' : 'Escape' });
  expect(menu).not.toBeInTheDocument();
  expect(target).toHaveFocus();
});

it('moves through unavailable items, announces why, and activates eligible items with Enter and Space', async () => {
  const { target, open, rename } = setup();
  for (const activation of ['{Enter}', ' ']) {
    fireEvent.contextMenu(target);
    const user = userEvent.setup();
    await user.keyboard('{ArrowDown}');
    const unavailable = screen.getByRole('menuitem', { name: 'Rename' });
    expect(unavailable).toHaveFocus();
    expect(unavailable).toHaveAccessibleDescription('Read-only here.');
    expect(unavailable).toHaveAttribute('aria-disabled', 'true');
    await user.keyboard('{Enter}');
    expect(rename).not.toHaveBeenCalled();
    await user.keyboard('{End}');
    expect(screen.getByRole('menuitem', { name: 'History' })).toHaveFocus();
    await user.keyboard('{Home}{ArrowUp}');
    expect(screen.getByRole('menuitem', { name: 'History' })).toHaveFocus();
    await user.keyboard('o');
    expect(screen.getByRole('menuitem', { name: 'Open' })).toHaveFocus();
    await user.keyboard(activation);
    expect(target).toHaveFocus();
  }
  expect(open).toHaveBeenCalledTimes(2);
  fireEvent.contextMenu(target);
  const backdrop = screen.getByRole('menu').parentElement!;
  fireEvent.click(backdrop);
  expect(screen.getByRole('menu')).toBeVisible();
  fireEvent(backdrop, Object.assign(new Event('pointerdown', { bubbles: true }), { button: 0 }));
  fireEvent.click(backdrop);
  expect(screen.queryByRole('menu')).toBeNull();
  expect(target).toHaveFocus();
});

it('dismisses on a Ctrl-click that starts on the backdrop with button 0', () => {
  const { target } = setup();
  fireEvent.contextMenu(target);
  const backdrop = screen.getByRole('menu').parentElement!;
  fireEvent(backdrop, Object.assign(new Event('pointerdown', { bubbles: true }), { button: 0, ctrlKey: true }));
  fireEvent.contextMenu(backdrop, { button: 0, ctrlKey: true });
  expect(screen.queryByRole('menu')).toBeNull();
});

it('opens after 500 ms, cancels on movement, and consumes a duplicate Android event and the release click', () => {
  vi.useFakeTimers();
  const { target, normal } = setup();
  const touch = (type: string, x: number) => fireEvent(target, Object.assign(
    new Event(type, { bubbles: true }), { pointerType: 'touch', pointerId: 1, isPrimary: true, clientX: x, clientY: 20 }));
  touch('pointerdown', 20);
  touch('pointermove', 40);
  act(() => vi.advanceTimersByTime(500));
  expect(screen.queryByRole('menu')).toBeNull();
  touch('pointerdown', 20);
  act(() => vi.advanceTimersByTime(499));
  expect(screen.queryByRole('menu')).toBeNull();
  act(() => vi.advanceTimersByTime(1));
  expect(fireEvent.contextMenu(target, { clientX: 20, clientY: 20 })).toBe(false);
  expect(screen.getAllByRole('menu')).toHaveLength(1);
  touch('pointerup', 20);
  fireEvent.click(target, { detail: 1 });
  expect(normal).not.toHaveBeenCalled();
});

it.each([false, true])('leaves editable fields, selected text and outside links to the browser (kiosk %s)', kiosk => {
  const { target } = setup(kiosk);
  expect(fireEvent.contextMenu(screen.getByRole('textbox'))).toBe(true);
  expect(fireEvent.contextMenu(screen.getByRole('link'))).toBe(true);
  const text = screen.getByText('Selected text');
  const range = document.createRange();
  range.selectNodeContents(text);
  const selection = window.getSelection()!;
  selection.removeAllRanges();
  selection.addRange(range);
  expect(selection.toString()).toBe('Selected text');
  expect(fireEvent.contextMenu(text)).toBe(true);
  selection.removeAllRanges();
  expect(fireEvent.contextMenu(target, { shiftKey: true })).toBe(!kiosk);
  expect(!!screen.queryByRole('menu')).toBe(kiosk);
});
