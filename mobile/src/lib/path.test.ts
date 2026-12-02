// SPDX-License-Identifier: Apache-2.0
import { connectionPath } from './path';

describe('connectionPath: which way the phone reaches the box', () => {
  it.each([
    ['https://onemind.local', 'lan'],
    ['https://box1.local:8443', 'lan'],
    ['https://192.168.1.20', 'lan'],
    ['https://10.0.0.5:8443', 'lan'],
    ['https://172.20.1.1', 'lan'],
    ['https://onemind', 'lan'],
    ['https://100.64.0.1', 'mesh'],
    ['https://100.127.255.254', 'mesh'],
    ['https://box.tail1234.ts.net', 'mesh'],
    ['https://hub.onemind.internal', 'mesh'],
    ['https://[fd7a:115c:a1e0::1]', 'mesh'],
    ['https://100.128.0.1', 'outside'],
    ['https://172.32.0.1', 'outside'],
    ['https://box.example.org', 'outside'],
    ['https://203.0.113.9', 'outside'],
    ['not a url', 'unknown'],
  ])('%s is %s', (url, kind) => {
    expect(connectionPath(url).kind).toBe(kind);
  });

  it('gives a plain label and sentence for each path', () => {
    expect(connectionPath('https://onemind.local')).toMatchObject({ label: 'Home network' });
    expect(connectionPath('https://100.64.0.1').detail).toMatch(/mesh/i);
  });
});
