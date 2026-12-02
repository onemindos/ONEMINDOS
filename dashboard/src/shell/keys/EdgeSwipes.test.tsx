// SPDX-License-Identifier: Apache-2.0
import { fireEvent, render } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { EdgeSwipes } from './EdgeSwipes';

function touch(el: Element, type: 'pointerdown' | 'pointerup', x: number, y: number, at: number, pointerType = 'touch') {
  const e = new MouseEvent(type, { bubbles: true, clientX: x, clientY: y });
  Object.defineProperties(e, { pointerType: { value: pointerType }, pointerId: { value: 1 }, timeStamp: { value: at } });
  fireEvent(el, e);
}
const zone = (c: HTMLElement, edge: string) => c.querySelector(`[data-edge="${edge}"]`)!;

describe('edge swipes in the dashboard', () => {
  it('reports the command of a swipe in from each edge', () => {
    const onCommand = vi.fn();
    const { container } = render(<EdgeSwipes onCommand={onCommand} />);
    touch(zone(container, 'bottom'), 'pointerdown', 600, window.innerHeight - 4, 0);
    touch(zone(container, 'bottom'), 'pointerup', 600, window.innerHeight - 200, 150);
    touch(zone(container, 'right'), 'pointerdown', window.innerWidth - 4, 300, 1000);
    touch(zone(container, 'right'), 'pointerup', window.innerWidth - 200, 300, 1150);
    touch(zone(container, 'left'), 'pointerdown', 4, 300, 2000);
    touch(zone(container, 'left'), 'pointerup', 200, 300, 2150);
    expect(onCommand.mock.calls.map((c) => c[0])).toEqual(['launchpad', 'approvals', 'spaces']);
  });

  it('does nothing for a tap, a mouse or a drag that stops short', () => {
    const onCommand = vi.fn();
    const { container } = render(<EdgeSwipes onCommand={onCommand} />);
    touch(zone(container, 'left'), 'pointerdown', 4, 300, 0);
    touch(zone(container, 'left'), 'pointerup', 5, 300, 60);
    touch(zone(container, 'left'), 'pointerdown', 4, 300, 100, 'mouse');
    touch(zone(container, 'left'), 'pointerup', 300, 300, 200, 'mouse');
    touch(zone(container, 'left'), 'pointerdown', 4, 300, 300);
    touch(zone(container, 'left'), 'pointerup', 40, 300, 400);
    expect(onCommand).not.toHaveBeenCalled();
  });
});
