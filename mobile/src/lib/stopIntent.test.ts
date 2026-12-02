// SPDX-License-Identifier: Apache-2.0
import { onStopSheetRequested, requestStopSheet, resetStopIntent } from './stopIntent';

beforeEach(resetStopIntent);

it('tells every subscriber at once', () => {
  const a = jest.fn(); const b = jest.fn();
  const offA = onStopSheetRequested(a); onStopSheetRequested(b);
  requestStopSheet();
  expect([a.mock.calls.length, b.mock.calls.length]).toEqual([1, 1]);
  offA();
  requestStopSheet();
  expect([a.mock.calls.length, b.mock.calls.length]).toEqual([1, 2]);
});

it('keeps a request made before the sheet existed for a minute, then drops it, and delivers it once', () => {
  requestStopSheet(1_000);
  const late = jest.fn();
  onStopSheetRequested(late, 1_000 + 59_000);
  expect(late).toHaveBeenCalledTimes(1);
  const again = jest.fn();
  onStopSheetRequested(again, 1_000 + 59_500);
  expect(again).not.toHaveBeenCalled();

  resetStopIntent();
  requestStopSheet(1_000);
  const stale = jest.fn();
  onStopSheetRequested(stale, 1_000 + 61_000);
  expect(stale).not.toHaveBeenCalled();
});
