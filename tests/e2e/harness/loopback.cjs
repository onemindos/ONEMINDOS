// SPDX-License-Identifier: Apache-2.0
// Keep the TLS name of the disposable box while dialing its local forwarded port.
// The Playwright API transport uses dns.lookup. Leave the host's resolver alone.
const dns = require('node:dns');
const lookup = dns.lookup;
dns.lookup = (hostname, ...args) => lookup(hostname === 'onemind.local' ? '127.0.0.1' : hostname, ...args);
