// SPDX-License-Identifier: Apache-2.0
// Report a problem: the browser's copy of the hub's report redaction (core/onemind_core/reports/redact.py).
// The hub redacts every text part again when it files and when it reads a report; this copy exists so text never
// leaves the browser with a secret in it, and so the screenshot (an image the hub cannot read) is drawn from a page
// whose secret-looking text was masked first (snapshot.ts).
export const R = '[redacted]';

const CROCKFORD = '0-9A-HJKMNP-TV-Z';
const RECOVERY = 'A-HJKMNP-Z2-9';
const SECRET_WORDS = 'key|token|secret|sig|signature|auth|password|passwd|pwd|pass|session|ticket|otp|pin|jwt|credential|code|cookie|nonce|state';
const NAMED = 'passw(?:or)?d|passwd|pwd|secret|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|client[_-]?secret|credential|session[_-]?id|cookie';

const RULES: Array<[RegExp, string | ((m: string, ...g: string[]) => string)]> = [
  [/-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)/g, R],
  [/\b((?:set-)?cookie\s*[:=]\s*).+/gi, `$1${R}`],
  [/\b(authorization\s*[:=]\s*(?:bearer|basic|token)\s+)[^\s"',;]+/gi, `$1${R}`],
  [/\b(bearer\s+)[A-Za-z0-9._~+/=-]{8,}/gi, `$1${R}`],
  [/\b(basic\s+)[A-Za-z0-9+/=]{8,}/gi, `$1${R}`],
  [/onemind-join:v[0-9]+\?\S+/gi, R],
  [/\bom_[a-z]{2,6}_[A-Za-z0-9_-]{8,}/g, R],
  [new RegExp(`([?&#;][\\w.-]*(?:${SECRET_WORDS})[\\w.-]*=)[^&#\\s"'<>]+`, 'gi'), `$1${R}`],
  // A quoted value is hidden whole, spaces and all, before the rule below that stops at the first space.
  [new RegExp(`(["']?\\b[\\w.-]*(?:${NAMED}|passphrase|recovery[_-]?(?:code|key)|join[_-]?code|box[_-]?code)[\\w.-]*["']?\\s*[:=]\\s*)(?:"[^"\\n]*"|'[^'\\n]*')`, 'gi'), `$1"${R}"`],
  [new RegExp(`(["']?\\b[\\w.-]*(?:${NAMED})[\\w.-]*["']?\\s*[:=]\\s*["']?)[^\\s"',;&}]+`, 'gi'), `$1${R}`],
  [/\b([A-Z][A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASS|PWD|AUTH|CRED|SEED|PIN|SALT|PRIVATE|SIGNATURE|COOKIE)[A-Z0-9_]*\s*=\s*)(?:"[^"]*"|'[^']*'|\S+)/g, `$1${R}`],
  [/(["']?\b(?:box|join|recovery|pair(?:ing)?|setup|invite|one[_-]?time|verification)[_ -]?(?:code|key|phrase)s?["']?\s*[:=]\s*["']?)[^\s"',;&}]+/gi, `$1${R}`],
  [/(["']?\b(?:pin|otp|totp|passphrase|seed)["']?\s*[:=]\s*["']?)[^\s"',;&}]+/gi, `$1${R}`],
  [/\b([a-z][a-z0-9+.-]*:\/\/)[^\s/:@]+:[^\s/@]+@/gi, `$1${R}@`],
  [/\beyJ[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}\.[A-Za-z0-9_-]{6,}/g, R],
  [/\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g, R],
  [/\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|glpat-[A-Za-z0-9_-]{20,})/g, R],
  [/\bxox[abpors]-[A-Za-z0-9-]{10,}/g, R],
  [/\b[rs]k_(?:live|test)_[A-Za-z0-9]{16,}/g, R],
  [new RegExp(`(?<![0-9A-Za-z-])[${CROCKFORD}]{4}-[${CROCKFORD}]{4}-[${CROCKFORD}]{4}(?![0-9A-Za-z-])`, 'gi'), R],
  [new RegExp(`(?<![0-9A-Za-z-])[${RECOVERY}]{5}-[${RECOVERY}]{5}(?![0-9A-Za-z-])`, 'g'), R],
  [/(?<![a-z-])[cbdefghijklnrtuv]{8}(?:-[cbdefghijklnrtuv]{8}){7}(?![a-z])/g, R],
  [/(?<![0-9a-f])[0-9a-f]{48,}(?![0-9a-f])/gi, R],
  [/(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{43}=(?![A-Za-z0-9+/=])/g, R],
  [/(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{32,}(?![A-Za-z0-9_-])/g, (m) => (/[a-z]/.test(m) && /[A-Z]/.test(m) && /[0-9]/.test(m) ? R : m)],
];

/** `text` with every secret-looking part replaced by [redacted]. */
export function redactText(text: string): string {
  let out = text;
  for (const [rx, repl] of RULES) out = out.replace(rx, repl as string);
  return out;
}
