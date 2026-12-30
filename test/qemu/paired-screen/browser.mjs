// SPDX-License-Identifier: Apache-2.0
import { spawn } from 'node:child_process';
import { mkdtempSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const WIZARD = 'http://127.0.0.1:18080/';
const DRIVER = 'http://127.0.0.1:18081';
const DEADLINE = 30_000;

function require(ok) {
  if (!ok) throw new Error('browser-probe-rejected');
}

export function allow(event, count, context, armed) {
  return armed && count === 0 && event.isBlocked === true && event.context === context
    && typeof event.navigation === 'string' && event.redirectCount === 0
    && event.request?.method === 'GET' && event.request?.url === WIZARD;
}

export function ready(value) {
  return value?.type === 'boolean' && value.value === true;
}

export function endpoint(url) {
  const parsed = new URL(url);
  require(parsed.protocol === 'ws:' && parsed.host === '127.0.0.1:18082'
    && !parsed.username && !parsed.password && !parsed.search && !parsed.hash
    && /^\/session\/[a-z0-9-]+$/i.test(parsed.pathname));
  return parsed.href;
}

async function webdriver(process, path, body) {
  const response = await fetch(DRIVER + path, {
    method: body === undefined ? 'GET' : 'POST', redirect: 'error', signal: AbortSignal.timeout(1500),
    ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      signal: AbortSignal.timeout(15000) }),
  });
  require(response.ok && process.exitCode === null);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let bytes = 0;
  let text = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    bytes += value.length;
    require(bytes <= 65536);
    text += decoder.decode(value, { stream: true });
  }
  return JSON.parse(text + decoder.decode()).value;
}

async function connect(socket, mode, signal) {
  let sequence = 0;
  const pending = new Map();
  const failure = Promise.withResolvers();
  // Install the failure sink before receiving any messages.
  void failure.promise.catch(() => {});
  let sessionContext;
  let armed = false;
  let count = 0;
  const fail = () => failure.reject(new Error('browser-probe-rejected'));
  const opened = Promise.withResolvers();
  socket.addEventListener('open', opened.resolve, { once: true });
  socket.addEventListener('error', fail);
  socket.addEventListener('close', fail);
  signal.addEventListener('abort', fail, { once: true });
  if (signal.aborted) fail();

  function send(method, params) {
    const id = ++sequence;
    const waiter = Promise.withResolvers();
    pending.set(id, waiter);
    socket.send(JSON.stringify({ id, method, params }));
    return waiter.promise;
  }
  socket.addEventListener('message', ({ data }) => {
    try {
      require(typeof data === 'string' && data.length <= 65536);
      const message = JSON.parse(data);
      if (message.id !== undefined) {
        const waiter = pending.get(message.id);
        pending.delete(message.id);
        if (message.type === 'success') waiter?.resolve(message.result);
        else fail();
      } else if (message.method === 'network.beforeRequestSent') {
        const event = message.params;
        require(event.isBlocked === true && typeof event.request?.request === 'string');
        const proceed = allow(event, count, sessionContext, armed);
        if (proceed) count += 1;
        void send(proceed ? 'network.continueRequest' : 'network.failRequest',
          { request: event.request.request }).catch(fail);
      }
    } catch {
      fail();
    }
  });

  await Promise.race([failure.promise, (async () => {
    await opened.promise;
    const { contexts } = await send('browsingContext.getTree', { maxDepth: 0 });
    require(contexts.length === 1 && contexts[0].url === 'about:blank');
    sessionContext = contexts[0].context;
    await send('session.subscribe', { events: ['network.beforeRequestSent'] });
    await send('network.addIntercept', { phases: ['beforeRequestSent'] });
    if (mode === 'wizard') {
      armed = true;
      await send('browsingContext.navigate', { context: sessionContext, url: WIZARD, wait: 'complete' });
      armed = false;
      require(count === 1);
    }
    const expression = mode === 'blank' ? "location.href === 'about:blank'" : `(
      location.href === ${JSON.stringify(WIZARD)} &&
      document.title === 'OneMind setup' &&
      document.querySelector('h1')?.textContent?.trim() === 'Set up this OneMind box' &&
      !!document.querySelector('form[method="post"] input[name="code"][required]')
    )`;
    const result = await send('script.evaluate', {
      expression, target: { context: sessionContext }, awaitPromise: false,
    });
    require(result.type === 'success' && ready(result.result));
  })()]);
}

async function browser(mode, firefox, geckodriver) {
  require(mode === 'blank' || mode === 'wizard');
  const home = mkdtempSync('/tmp/paired-firefox-');
  const driver = spawn(geckodriver, [
    '--host', '127.0.0.1', '--port', '18081', '--websocket-port', '18082', '--profile-root', home,
  ], {
    env: { PATH: '/usr/bin:/bin', HOME: home, TMPDIR: home, XDG_RUNTIME_DIR: home },
    stdio: 'ignore',
  });
  const exited = new Promise(resolve => {
    driver.once('exit', resolve);
    driver.once('error', resolve);
  });
  let socket;
  try {
    const signal = AbortSignal.timeout(DEADLINE);
    let available = false;
    for (let attempt = 0; attempt < 25 && driver.exitCode === null; attempt += 1) {
      try {
        if ((await webdriver(driver, '/status')).ready === true) {
          available = true;
          break;
        }
      } catch {
        await new Promise(resolve => setTimeout(resolve, 100));
      }
    }
    require(available && !signal.aborted);
    const { capabilities } = await webdriver(driver, '/session', { capabilities: { alwaysMatch: {
      browserName: 'firefox', webSocketUrl: true, acceptInsecureCerts: false,
      'moz:firefoxOptions': { binary: firefox, args: ['-headless'], prefs: {
        'browser.startup.page': 0,
        'browser.startup.homepage': 'about:blank',
        'network.cookie.cookieBehavior': 2,
        'network.proxy.type': 0,
        'javascript.enabled': false,
      } },
    } } });
    socket = new WebSocket(endpoint(capabilities.webSocketUrl));
    await connect(socket, mode, signal);
  } finally {
    socket?.close();
    if (driver.exitCode === null && driver.signalCode === null) driver.kill('SIGKILL');
    await exited;
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  // Never expose WebDriver payloads, cookies, page contents, or exceptions.
  await browser(...process.argv.slice(2)).catch(() => { process.exitCode = 1; });
}
