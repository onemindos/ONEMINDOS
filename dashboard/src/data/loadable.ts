// SPDX-License-Identifier: Apache-2.0
// A poll as Home's tiles take it: loading, failed or here.
import { NO_ANSWER, type HomeLoadable } from '@onemind/ui';
import type { Polled } from '../lib/hooks';
import { noAnswer } from './hubState';

/** An unanswered request is marked as such, so the tile leaves it to the one line about the box. */
export function loadable<T, U = T>(p: Pick<Polled<T>, 'data' | 'error'>, map: (d: T) => U = (d) => d as unknown as U): HomeLoadable<U> {
  if (p.data !== undefined) return { state: 'ready', data: map(p.data) };
  if (p.error) return { state: 'error', error: noAnswer(p.error) ? NO_ANSWER : p.error.code, message: p.error.message };
  return { state: 'loading' };
}
