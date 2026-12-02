// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import axe from 'axe-core';
import { useState } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { KioskKeyboard } from './KioskKeyboard';
import { keyboardWanted } from './logic';

function media(matching: string[]) {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: matching.includes(query), media: query, addEventListener() {}, removeEventListener() {} }));
}
const KIOSK = ['(display-mode: fullscreen)', '(any-pointer: coarse)'];

function Form({ onSubmit }: { onSubmit: () => void }) {
  const [value, setValue] = useState('');
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSubmit(); }}>
      <label>Box code<input value={value} onChange={(e) => setValue(e.target.value)} /></label>
      <label>Note<textarea aria-label="Note" /></label>
      <button type="button">Not a field</button>
      <KioskKeyboard />
    </form>
  );
}
const key = (name: string) => screen.getByRole('button', { name });

beforeEach(() => window.sessionStorage.setItem('onemind.kiosk', '1'));
afterEach(() => vi.unstubAllGlobals());

describe('when the page draws its own keyboard', () => {
  it('only on the box\'s own screen, in --kiosk full screen, with a touch screen', () => {
    const only = (...q: string[]) => (query: string) => q.includes(query);
    expect(keyboardWanted(true, only(...KIOSK))).toBe(true);
    expect(keyboardWanted(false, only(...KIOSK))).toBe(false); // an ordinary browser tab
    expect(keyboardWanted(true, only('(any-pointer: coarse)'))).toBe(false); // labwc --app window: squeekboard does it
    expect(keyboardWanted(true, only('(display-mode: fullscreen)'))).toBe(false); // no touch screen
  });

  it('shows nothing off the kiosk, and not without a touch screen', () => {
    media(KIOSK);
    window.sessionStorage.clear();
    const { unmount } = render(<Form onSubmit={vi.fn()} />);
    fireEvent.focusIn(screen.getByLabelText('Box code'));
    expect(screen.queryByRole('group', { name: 'On-screen keyboard' })).toBeNull();
    unmount();
    window.sessionStorage.setItem('onemind.kiosk', '1');
    media(['(display-mode: fullscreen)']);
    render(<Form onSubmit={vi.fn()} />);
    fireEvent.focusIn(screen.getByLabelText('Box code'));
    expect(screen.queryByRole('group', { name: 'On-screen keyboard' })).toBeNull();
  });
});

describe('the kiosk keyboard', () => {
  it('opens under a text field, types into it (React sees the change), and keeps the field focused', async () => {
    media(KIOSK);
    render(<Form onSubmit={vi.fn()} />);
    const field = screen.getByLabelText('Box code');
    expect(screen.queryByRole('group', { name: 'On-screen keyboard' })).toBeNull();
    await userEvent.click(field);
    expect(screen.getByRole('group', { name: 'On-screen keyboard' })).toBeInTheDocument();
    for (const k of ['q', 'w', '1']) fireEvent.click(key(k));
    expect(field).toHaveValue('qw1');
    fireEvent.pointerDown(key('q')); // a key press must not take focus from the field
    expect(field).toHaveFocus();
    fireEvent.click(key('Backspace'));
    expect(field).toHaveValue('qw');
  });

  it('shifts for one capital, switches to symbols, adds spaces and a new line, and submits with Enter', async () => {
    media(KIOSK);
    const onSubmit = vi.fn();
    render(<Form onSubmit={onSubmit} />);
    const field = screen.getByLabelText('Box code');
    await userEvent.click(field);
    fireEvent.click(key('Shift'));
    fireEvent.click(key('A'));
    fireEvent.click(key('a'));
    fireEvent.click(key('Space'));
    fireEvent.click(key('123'));
    fireEvent.click(key('@'));
    expect(field).toHaveValue('Aa @');
    fireEvent.click(key('Enter'));
    expect(onSubmit).toHaveBeenCalledTimes(1);
    await userEvent.click(screen.getByLabelText('Note'));
    fireEvent.click(key('abc'));
    fireEvent.click(key('x'));
    fireEvent.click(key('Enter'));
    expect(screen.getByLabelText('Note')).toHaveValue('x\n');
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it('hides on Hide, and when focus moves to something that is not a text field', async () => {
    media(KIOSK);
    render(<Form onSubmit={vi.fn()} />);
    await userEvent.click(screen.getByLabelText('Box code'));
    fireEvent.click(key('Hide'));
    expect(screen.queryByRole('group', { name: 'On-screen keyboard' })).toBeNull();
    await userEvent.click(screen.getByLabelText('Box code'));
    expect(screen.getByRole('group', { name: 'On-screen keyboard' })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Not a field' }));
    expect(screen.queryByRole('group', { name: 'On-screen keyboard' })).toBeNull();
  });

  it('has no serious accessibility violations', async () => {
    media(KIOSK);
    render(<Form onSubmit={vi.fn()} />);
    await userEvent.click(screen.getByLabelText('Box code'));
    const res = await axe.run(document.body, { resultTypes: ['violations'], rules: { 'color-contrast': { enabled: false } } });
    expect(res.violations.filter((v) => v.impact === 'serious' || v.impact === 'critical').map((v) => v.id)).toEqual([]);
  });
});
