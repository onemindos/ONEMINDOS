// SPDX-License-Identifier: Apache-2.0
// @vitest-environment node
import { EventEmitter } from 'node:events';
import { mkdtempSync, writeFileSync } from 'node:fs';
import type { ClientRequest, IncomingMessage } from 'node:http';
import { Agent } from 'node:https';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { ProxyOptions } from 'vite';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { caPinPath, devProxy, LOCAL_GATEWAY, parseHub, rewriteOwnOrigin } from './dev-hub';

const PEM = '-----BEGIN CERTIFICATE-----\nnot parsed by devProxy\n-----END CERTIFICATE-----\n';
const asOptions = (v: string | ProxyOptions | undefined) => v as ProxyOptions;

function pinned(hub: string) {
  const dir = mkdtempSync(join(tmpdir(), 'dev-hub-'));
  const path = join(dir, 'ca.pem');
  writeFileSync(path, PEM);
  return { ONEMIND_DEV_HUB: hub, ONEMIND_DEV_HUB_CA: path };
}

afterEach(() => { vi.unstubAllEnvs(); vi.resetModules(); vi.restoreAllMocks(); });

describe('devProxy', () => {
  it('keeps the local gateway exactly as before when ONEMIND_DEV_HUB is unset', () => {
    expect(devProxy({})).toEqual({ '/v1': { target: LOCAL_GATEWAY, ws: true }, '/healthz': LOCAL_GATEWAY });
  });

  it('sends /v1 and /healthz to the box with the pinned CA, changeOrigin and websockets', () => {
    const proxy = devProxy(pinned('https://lab.example'));
    for (const prefix of ['/v1', '/healthz']) {
      const o = asOptions(proxy[prefix]);
      expect(o.target).toBe('https://lab.example');
      expect(o.changeOrigin).toBe(true);
      expect(o.ws).toBe(true);
      expect(o.secure).toBe(true);
      expect(o.agent).toBeInstanceOf(Agent);
      expect((o.agent as Agent).options.ca).toBe(PEM);
      expect(o.configure).toBeTypeOf('function');
    }
  });

  it('keeps a port and refuses to start without a pinned CA, naming the pin command', () => {
    expect(() => devProxy({ ONEMIND_DEV_HUB: 'https://lab.example:8443', ONEMIND_DEV_HUB_CA: '/nonexistent/ca.pem' }))
      .toThrow(/No pinned CA for lab.example:8443 .*npm run dev:hub-pin/);
  });

  it('turns TLS checks off only with the explicit insecure flag, and says so', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
    const o = asOptions(devProxy({ ONEMIND_DEV_HUB: 'https://lab.example', ONEMIND_DEV_HUB_INSECURE: '1' })['/v1']);
    expect(o.secure).toBe(false);
    expect(o.agent).toBeUndefined();
    expect(warn).toHaveBeenCalledWith(expect.stringContaining('TLS is NOT checked'));
    // Any other value is not the opt-in.
    expect(() => devProxy({ ONEMIND_DEV_HUB: 'https://lab.example', ONEMIND_DEV_HUB_INSECURE: 'yes', ONEMIND_DEV_HUB_CA: '/nonexistent' }))
      .toThrow(/No pinned CA/);
  });
});

describe('parseHub', () => {
  it('accepts https boxes and plain http only on this computer', () => {
    expect(parseHub('https://lab.example').origin).toBe('https://lab.example');
    expect(parseHub('http://localhost:8080').origin).toBe('http://localhost:8080');
    expect(() => parseHub('http://lab.example')).toThrow(/https/);
    expect(() => parseHub('ftp://lab.example')).toThrow(/https/);
  });

  it('refuses paths, queries and user names', () => {
    for (const bad of ['https://lab.example/v1', 'https://lab.example/?a=1', 'https://me:pw@192.0.2.10', 'lab.example']) {
      expect(() => parseHub(bad)).toThrow();
    }
  });
});

it('keeps the pinned CA outside the repo, one file per box', () => {
  expect(caPinPath(new URL('https://lab.example:8443'), { HOME: '/home-x' })).toBe('/home-x/.config/onemind/dev-hub/lab.example_8443.ca.pem');
  expect(caPinPath(new URL('https://lab.example'), { XDG_CONFIG_HOME: '/cfg' })).toBe('/cfg/onemind/dev-hub/lab.example.ca.pem');
  expect(caPinPath(new URL('https://lab.example'), { ONEMIND_DEV_HUB_CA: '/x/ca.pem' })).toBe('/x/ca.pem');
});

describe('Origin rewrite for the gateway Origin checks', () => {
  const run = (origin: string | undefined, host = 'localhost:5173') => {
    const setHeader = vi.fn();
    rewriteOwnOrigin('https://lab.example')({ setHeader } as unknown as ClientRequest,
      { headers: { origin, host } } as unknown as IncomingMessage);
    return setHeader;
  };

  it("rewrites only the dev server's own Origin to the box", () => {
    expect(run('http://localhost:5173')).toHaveBeenCalledWith('origin', 'https://lab.example');
  });

  it("leaves another site's Origin alone so the gateway still refuses it", () => {
    expect(run('https://evil.example')).not.toHaveBeenCalled();
    expect(run('http://localhost:5174')).not.toHaveBeenCalled();
    expect(run(undefined)).not.toHaveBeenCalled();
    expect(run('null')).not.toHaveBeenCalled();
  });

  it('is attached to both HTTP and websocket proxy requests', () => {
    const o = asOptions(devProxy(pinned('https://lab.example'))['/v1']);
    const proxy = new EventEmitter();
    o.configure?.(proxy as never, o);
    const setHeader = vi.fn();
    const req = { headers: { origin: 'http://localhost:5173', host: 'localhost:5173' } };
    proxy.emit('proxyReq', { setHeader }, req);
    proxy.emit('proxyReqWs', { setHeader }, req);
    expect(setHeader).toHaveBeenCalledTimes(2);
  });
});

it('vite.config.ts uses ONEMIND_DEV_HUB for the dev proxy', async () => {
  const env = pinned('https://lab.example');
  vi.stubEnv('ONEMIND_DEV_HUB', env.ONEMIND_DEV_HUB);
  vi.stubEnv('ONEMIND_DEV_HUB_CA', env.ONEMIND_DEV_HUB_CA);
  const { default: config } = await import('../vite.config');
  for (const prefix of ['/v1', '/healthz']) {
    const o = asOptions(config.server?.proxy?.[prefix]);
    expect(o.target).toBe('https://lab.example');
    expect(o.changeOrigin).toBe(true);
  }
});

it('vite.config.ts keeps the local gateway when ONEMIND_DEV_HUB is unset', async () => {
  vi.stubEnv('ONEMIND_DEV_HUB', '');
  const { default: config } = await import('../vite.config');
  expect(config.server?.proxy).toEqual({ '/v1': { target: LOCAL_GATEWAY, ws: true }, '/healthz': LOCAL_GATEWAY });
});
