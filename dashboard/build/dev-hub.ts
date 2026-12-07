// SPDX-License-Identifier: Apache-2.0
/// <reference types="node" />
// Dev server against a real box (docs/learning/lab-live-loop.md). Without ONEMIND_DEV_HUB the dashboard dev server
// proxies /v1 and /healthz to a local gateway on :8080, exactly as before. With ONEMIND_DEV_HUB=https://<box> it
// proxies them to that box over HTTPS and trusts only that box's own CA, pinned once in a file on this computer
// (`npm run dev:hub-pin`). TLS checks stay on; ONEMIND_DEV_HUB_INSECURE=1 turns them off as a loud, explicit opt-in.
// Nothing here changes the gateway: every production check (cookies, CSRF header, Origin on websockets) still runs.
import { createHash, X509Certificate } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import type { ClientRequest, IncomingMessage } from 'node:http';
import { Agent, get } from 'node:https';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';
import type { ProxyOptions } from 'vite';

export const LOCAL_GATEWAY = 'http://localhost:8080';
export const PREFIXES = ['/v1', '/healthz'] as const;
type Env = Record<string, string | undefined>;
type ReadFile = (path: string) => string;

const LOOPBACK = new Set(['localhost', '127.0.0.1', '[::1]']);

/** The box address: https://<name or address>[:port], nothing else. Plain http only for a gateway on this computer. */
export function parseHub(raw: string): URL {
  let url: URL;
  try {
    url = new URL(raw.trim());
  } catch {
    throw new Error(`ONEMIND_DEV_HUB is not a URL: ${raw}`);
  }
  if (url.username || url.password || url.search || url.hash || (url.pathname !== '/' && url.pathname !== '')) {
    throw new Error('ONEMIND_DEV_HUB must be only https://<box>[:port] (no path, query or user name)');
  }
  if (url.protocol === 'http:' && !LOOPBACK.has(url.hostname)) {
    throw new Error('ONEMIND_DEV_HUB must use https:// for a box (plain http only for localhost)');
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') throw new Error('ONEMIND_DEV_HUB must use https://');
  return url;
}

/** Where the pinned box CA lives on this computer (never in the repo): ONEMIND_DEV_HUB_CA, or one file per box. */
export function caPinPath(hub: URL, env: Env = process.env): string {
  if (env.ONEMIND_DEV_HUB_CA) return env.ONEMIND_DEV_HUB_CA;
  const base = env.XDG_CONFIG_HOME || join(env.HOME || homedir(), '.config');
  const name = hub.host.replace(/[^A-Za-z0-9.-]/g, '_');
  return join(base, 'onemind', 'dev-hub', `${name}.ca.pem`);
}

/** sha256 (hex) of the CA certificate's DER bytes: the same fingerprint as the box (ca.py ca_fingerprint) and the join QR. */
export function caSha256(pem: string): string {
  return createHash('sha256').update(new X509Certificate(pem).raw).digest('hex');
}

const sameFingerprint = (a: string, b: string) => a.replace(/[:\s]/g, '').toLowerCase() === b.replace(/[:\s]/g, '').toLowerCase();

/**
 * Websockets to the box are checked by Origin against Host (machine console, MCP). The proxy sends Host as the box
 * (changeOrigin), so a page served by this dev server would carry the dev server's Origin and be refused. Rewrite
 * Origin to the box only when it is this dev server's own origin; any other site's Origin goes through untouched,
 * so the gateway still refuses it (cross-site websocket hijacking stays blocked).
 */
export function rewriteOwnOrigin(hubOrigin: string) {
  return (proxyReq: ClientRequest, req: IncomingMessage) => {
    const origin = req.headers.origin;
    const host = req.headers.host;
    if (!origin || !host) return;
    let originHost: string;
    try {
      originHost = new URL(origin).host;
    } catch {
      return;
    }
    if (originHost.toLowerCase() === host.toLowerCase()) proxyReq.setHeader('origin', hubOrigin);
  };
}

/** The dev server's proxy table. Unset ONEMIND_DEV_HUB = the local gateway, unchanged. */
export function devProxy(env: Env = process.env, read: ReadFile = (p) => readFileSync(p, 'utf8')): Record<string, string | ProxyOptions> {
  if (!env.ONEMIND_DEV_HUB) return { '/v1': { target: LOCAL_GATEWAY, ws: true }, '/healthz': LOCAL_GATEWAY };
  const hub = parseHub(env.ONEMIND_DEV_HUB);
  const insecure = env.ONEMIND_DEV_HUB_INSECURE === '1';
  const base: ProxyOptions = { target: hub.origin, changeOrigin: true, ws: true };
  if (hub.protocol === 'https:') {
    if (insecure) {
      console.warn(`\n  WARNING: ONEMIND_DEV_HUB_INSECURE=1: TLS is NOT checked for ${hub.origin}. Anyone on the network path can read and change this traffic.\n`);
      base.secure = false;
    } else {
      const path = caPinPath(hub, env);
      let pem: string;
      try {
        pem = read(path);
      } catch {
        throw new Error(`No pinned CA for ${hub.host} at ${path}. Pin it once: ONEMIND_DEV_HUB=${hub.origin} npm run dev:hub-pin`);
      }
      base.secure = true;
      base.agent = new Agent({ ca: pem });
    }
  }
  const rewrite = rewriteOwnOrigin(hub.origin);
  base.configure = (proxy) => {
    proxy.on('proxyReq', (proxyReq, req) => rewrite(proxyReq, req));
    proxy.on('proxyReqWs', (proxyReq, req) => rewrite(proxyReq, req));
  };
  return Object.fromEntries(PREFIXES.map((prefix) => [prefix, { ...base }]));
}

function fetchText(url: string, options: { ca?: string; rejectUnauthorized?: boolean }): Promise<string> {
  return new Promise((resolve, reject) => {
    const req = get(url, { ...options, timeout: 10_000 }, (res) => {
      const chunks: Buffer[] = [];
      res.on('data', (c: Buffer) => chunks.push(c));
      res.on('end', () => (res.statusCode === 200 ? resolve(Buffer.concat(chunks).toString('utf8')) : reject(new Error(`${url} answered HTTP ${res.statusCode}`))));
    });
    req.on('timeout', () => req.destroy(new Error(`${url} timed out`)));
    req.on('error', reject);
  });
}

/**
 * Pin the box CA once (trust on first use, like the phone's pairing, which checks the sha256 from the join QR):
 * fetch /v1/tls/ca.crt, check it is a CA, check the box's own HTTPS chain verifies against it, compare it with
 * ONEMIND_DEV_HUB_CA_SHA256 when given, and refuse to replace a different pin unless ONEMIND_DEV_HUB_REPIN=1.
 */
export async function pinHubCa(env: Env = process.env, log: (line: string) => void = console.log): Promise<string> {
  if (!env.ONEMIND_DEV_HUB) throw new Error('Set ONEMIND_DEV_HUB=https://<box> first');
  const hub = parseHub(env.ONEMIND_DEV_HUB);
  if (hub.protocol !== 'https:') throw new Error('Only an https:// box has a CA to pin');
  const path = caPinPath(hub, env);
  // The CA is public data; this one unverified download is checked below before it is trusted for anything.
  const pem = await fetchText(`${hub.origin}/v1/tls/ca.crt?format=pem`, { rejectUnauthorized: false });
  const cert = new X509Certificate(pem);
  if (!cert.ca) throw new Error('The box served a certificate that is not a CA; nothing pinned');
  const sha = caSha256(pem);
  log(`Box CA for ${hub.host}: ${cert.subject.replace(/\n/g, ', ')}`);
  log(`sha256: ${sha}`);
  if (env.ONEMIND_DEV_HUB_CA_SHA256 && !sameFingerprint(sha, env.ONEMIND_DEV_HUB_CA_SHA256)) {
    throw new Error('The served CA does not match ONEMIND_DEV_HUB_CA_SHA256; nothing pinned');
  }
  await fetchText(`${hub.origin}/healthz`, { ca: pem }); // the box's own chain and name verify against this CA
  let old: string | null = null;
  try {
    old = readFileSync(path, 'utf8');
  } catch {
    old = null;
  }
  if (old !== null && caSha256(old) !== sha && env.ONEMIND_DEV_HUB_REPIN !== '1') {
    throw new Error(`A different CA is already pinned at ${path} (box reinstalled, or someone in between). Check, then rerun with ONEMIND_DEV_HUB_REPIN=1`);
  }
  mkdirSync(dirname(path), { recursive: true, mode: 0o700 });
  writeFileSync(path, pem, { mode: 0o644 });
  if (!env.ONEMIND_DEV_HUB_CA_SHA256) {
    log('Compare that sha256 with the box before you trust it: scripts/lab-dev.sh status <host> prints it over SSH.');
  }
  log(`Pinned: ${path}`);
  return path;
}
