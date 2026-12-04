// SPDX-License-Identifier: Apache-2.0
import { render, screen } from '@testing-library/react';
import { expect, it } from 'vitest';
import { DISC_READER, DISC_STATES } from './disc';
import { OneMindDisc } from './OneMindDisc';

it('speaks every state in words and draws no number', () => {
  for (const state of DISC_STATES) {
    const { unmount, container } = render(<OneMindDisc state={state} showWord />);
    expect(screen.getByRole('img', { name: DISC_READER[state] })).toHaveAttribute('data-state', state);
    expect(container.textContent).not.toMatch(/\d/);
    unmount();
  }
});

it('keeps its logo inside the ring', () => {
  render(<OneMindDisc state="calm"><span>logo</span></OneMindDisc>);
  expect(screen.getByText('logo')).toBeInTheDocument();
});
