// SPDX-License-Identifier: Apache-2.0
// The page asks for a "Name". The hub signs people in by username, so a typed name becomes one the same way everywhere:
// at setup, when an invited person chooses it, at sign-in and at a password reset.

function usernameFromName(name: string): string {
  return name.normalize('NFKD').toLowerCase().replace(/\p{Mark}/gu, '').replace(/[^a-z0-9]+/g, '-').replace(/^[^a-z]+|-+$/g, '').slice(0, 32);
}

export function ownerUsername(name: string): string {
  const candidate = usernameFromName(name);
  return candidate.length >= 2 ? candidate : 'owner';
}

// Onboarding pass 2026-12-08: setup asks for "Your name" and makes the username from it (ownerUsername), so an owner
// who later types that name ("Lab Owner") at sign-in was refused. A typed value that cannot be a username (the
// gateway's rule: a-z first, then a-z 0-9 . _ -, 2 to 32 characters) is turned into one the same way; a real
// username goes through as typed.
const USERNAME = /^[a-z][a-z0-9._-]{1,31}$/;
export function signInUsername(typed: string): string {
  const name = typed.trim();
  if (USERNAME.test(name.toLowerCase())) return name;
  const made = usernameFromName(name);
  return made.length >= 2 ? made : name;
}
