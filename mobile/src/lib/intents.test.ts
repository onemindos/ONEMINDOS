// SPDX-License-Identifier: Apache-2.0
import { parseIntentLink } from './intents';

it('opens the Stop sheet from the stop link and from an assistant asking for it', () => {
  expect(parseIntentLink('onemind://stop')).toBe('stop');
  expect(parseIntentLink('onemind://stop/')).toBe('stop');
  expect(parseIntentLink('onemind://assistant?feature=stop')).toBe('stop');
  expect(parseIntentLink('onemind://assistant?feature=Stop%20Everything')).toBe('stop');
});

it('maps the other spoken features and nothing outside the list', () => {
  expect(parseIntentLink('onemind://assistant?feature=ask%20onemind')).toBe('ask');
  expect(parseIntentLink('onemind://assistant?feature=Needs%20you')).toBe('needs-you');
  expect(parseIntentLink('onemind://assistant?feature=approve')).toBeUndefined();
  expect(parseIntentLink('onemind://assistant?feature=resume')).toBeUndefined();
  expect(parseIntentLink('onemind://assistant')).toBeUndefined();
});

it('ignores routes the navigator owns, foreign schemes, junk and bad escapes', () => {
  expect(parseIntentLink('onemind://approvals')).toBeUndefined();
  expect(parseIntentLink('onemind://ask')).toBeUndefined();
  expect(parseIntentLink('https://stop')).toBeUndefined();
  expect(parseIntentLink('onemind://stopper')).toBeUndefined();
  expect(parseIntentLink('onemind://assistant?feature=%E0%A4%A')).toBeUndefined();
  expect(parseIntentLink(undefined)).toBeUndefined();
  expect(parseIntentLink(null)).toBeUndefined();
});
