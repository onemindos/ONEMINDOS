// SPDX-License-Identifier: Apache-2.0
import { publishStatus, setStatusNotification, statusFor, statusNotificationOn, statusSurfaceAvailable } from './statusSurface';

it('puts Stopped first, then Needs you, then Calm, like the disc', () => {
  expect(statusFor({ signedIn: true, stopActive: true, pending: 3 })).toMatchObject({ state: 'stopped', title: 'OneMind: Stopped', count: 3 });
  expect(statusFor({ signedIn: true, stopActive: false, pending: 1 })).toEqual({ state: 'needs', title: 'OneMind: Needs you', text: '1 decision is waiting.', count: 1 });
  expect(statusFor({ signedIn: true, pending: 4 }).text).toBe('4 decisions are waiting.');
  expect(statusFor({ signedIn: true, stopActive: false, pending: 0 })).toMatchObject({ state: 'calm', count: 0 });
});

it('never claims calm before the box was read, or when signed out', () => {
  expect(statusFor({ signedIn: true, pending: undefined }).state).toBe('off');
  expect(statusFor({ signedIn: false, pending: 0, stopActive: true }).state).toBe('off');
});

it('hands the words to the native side once, with a whole count', () => {
  const setStatus = jest.fn();
  expect(publishStatus({ state: 'needs', title: 'T', text: 'x', count: 2.7 }, { setStatus }, 9)).toBe(true);
  expect(setStatus).toHaveBeenCalledWith('needs', 'T', 'x', 2, 9);
});

it('does nothing, and does not throw, where the native module is absent or older', () => {
  expect(publishStatus({ state: 'calm', title: '', text: '', count: 0 }, undefined)).toBe(false);
  expect(publishStatus({ state: 'calm', title: '', text: '', count: 0 }, {})).toBe(false);
  expect(publishStatus({ state: 'calm', title: '', text: '', count: 0 }, { setStatus: () => { throw new Error('x'); } })).toBe(false);
  expect(statusSurfaceAvailable(undefined)).toBe(false);
  expect(statusSurfaceAvailable({})).toBe(false);
  expect(statusNotificationOn(undefined)).toBe(false);
  expect(setStatusNotification(true, undefined)).toBe(false);
});

it('switches the notification through the native side', () => {
  const setStatusNotification_ = jest.fn();
  expect(setStatusNotification(true, { setStatusNotification: setStatusNotification_ })).toBe(true);
  expect(setStatusNotification_).toHaveBeenCalledWith(true);
  expect(statusSurfaceAvailable({ setStatusNotification: setStatusNotification_ })).toBe(true);
  expect(statusNotificationOn({ statusNotificationEnabled: () => true })).toBe(true);
});
