// SPDX-License-Identifier: Apache-2.0
import { PRODUCT_NAME } from '../brand.mjs';
import type { fieldColors } from './field-colors.mjs';

// The screenplay also supplies the accessible chapter transcript. All examples
// use demo screens or conceptual models. No live data or connected equipment.
export const film = [
  // docs/REQUIREMENTS.md (W-1), site/src/content/docs/docs/index.md.
  { id: 'scattered', light: 'entrepreneurship', title: 'Scattered.', line: 'Who holds your digital life?',
    copy: 'Photos on a phone. Files in someone else’s cloud. Notes in another app. What if you could bring them together?',
    state: 'The problem', path: 'about/', action: 'Why we build' },
  // site/src/data/status.ts (developer install and OS image), docs/REQUIREMENTS.md P-8.
  { id: 'box', light: 'home-education', title: 'One box.', line: 'Start with a computer you own.',
    copy: `${PRODUCT_NAME} brings apps, storage, AI and an approval gate to your machine. Open the layers to see how they fit.`,
    state: 'Developer build · Concept model', path: 'features/', action: 'Inside the box' },
  // docs/map/{interface-shell,built-in-apps-and-connectors,market-and-app-hosting}.md.
  { id: 'windows', light: 'defense', title: 'Your desktop.', line: 'Your apps come home.',
    copy: 'Open Files and Notes side by side. Before installing another app, read its trust card in the Market.',
    state: 'Works today · Demo screens', path: 'features/desktop/', action: 'Explore the desktop' },
  // docs/map/clients-and-map.md (photo backup), docs/map/os-image-and-platform.md,
  // site/src/content/docs/docs/guides/backups.md (path restore).
  { id: 'memory', light: 'homesteading', title: 'A photo.', line: 'From your phone to your box.',
    copy: 'The developer phone app can copy photos home. Approve a backup destination and save the emergency kit before relying on a restore.',
    state: 'Photo transfer works · Recovery in development', path: 'features/backups/', action: 'Explore recovery' },
  // site/src/content/docs/docs/guides/agents.md, mobile/docs/screenshots/atlas-approvals/.
  // The owner decision is a scripted UI demonstration requested by the founder.
  { id: 'decision', light: 'personal-performance', title: 'Your call.', line: 'AI can ask. Only you approve.',
    copy: 'An agent requests an app. The owner reads the plan, then decides whether to let it run.',
    state: 'Approvals work · Phone app in development', path: '#approval', action: 'Make a decision' },
  // docs/DECISIONS.md D-027–029, docs/map/fabric-agents-and-identity.md.
  { id: 'gate', light: 'home-education', title: 'The gateway.', line: 'Permission lives in the system.',
    copy: 'The gateway checks the exact request. An AI agent can’t approve its own action. The audit log records the decision.',
    state: 'Works today · Illustrated flow', path: 'features/gateway/', action: 'Follow a request' },
  // docs/map/clients-and-map.md (installed offline map works, position tracks absent).
  // The drawn footpath is a concept for the storm example in fields.ts.
  { id: 'place', light: 'defense', title: 'OneMap.', line: 'See the places you care about.',
    copy: 'A map pack puts local streets on the desktop offline. Imagine volunteers sharing positions from ATAK after a storm. That connection is planned.',
    state: 'Desktop map works · ATAK tracks planned', path: 'fields/defense/', action: 'Explore TAK and C2' },
  // docs/REQUIREMENTS.md P-8, W-2, F-11 and per-scenario sources in fields.ts.
  { id: 'worlds', light: 'agriculture', title: 'Six fields.', line: 'Where would you begin?',
    copy: 'Follow a greenhouse reading, find a missing manual or teach someone to run a box. Start with a question from your world.',
    state: 'Illustrative scenarios', path: 'fields/', action: 'Visit the six fields' },
  // docs/map/fabric-agents-and-identity.md and site/src/content/docs/docs/concepts/fabric.md.
  { id: 'mesh', light: 'entrepreneurship', title: 'The Fabric.', line: 'Home. Homestead. Village.',
    copy: 'Another computer can join your hub today. We’re building a mesh across sites. A village sharing only what each home chooses is the vision.',
    state: 'Fabric in development · Village planned', path: '#growth', action: 'Change the scale' },
  // docs/REQUIREMENTS.md W-1, W-2, W-8. Founder and company attribution in about.astro.
  { id: 'together', light: 'home-education', title: 'OneMind.', line: 'Build it with us.',
    copy: `Try ${PRODUCT_NAME}, learn with founder Zeus Delacruz or bring us a project. What would you put on your box?`,
    state: 'Open source · Developer build', path: '#work', action: 'Work with us' },
] satisfies Array<{id: string; light: keyof typeof fieldColors; title: string; line: string; copy: string; state: string; path: string; action: string}>;
