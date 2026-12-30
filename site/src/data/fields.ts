// SPDX-License-Identifier: Apache-2.0
import { PRODUCT_NAME } from '../brand.mjs';
import { PERSONAL_FIELD_LABEL } from './experience.mjs';
import type { FeatureId } from './features';
import type { State } from './status';
import type { fieldColors } from './field-colors.mjs';

// Illustrative scenarios, never deployments. Vault themes only (SO, LE, GE, HP).
// Working means available in the developer build, not a stable product release.
// See site/src/data/status.ts and docs/map/ for the feature-level distinction.
interface Field {
  slug: keyof typeof fieldColors;
  name: string;
  short: string;
  icon: string;
  headline: string;
  lead: string;
  example: string;
  features: FeatureId[];
  steps: [string, State, string][];
  work: string;
  links: [string, string][];
  ask: string;
}

export const fields: Field[] = [
  {
    // docs/map/clients-and-map.md (offline pack, placing the box, TAK), docs/DECISIONS.md
    // D-027–029, D-032, docs/learning/founder/10-c2-and-physical-ai-paths.md.
    // Founder brief: community safety, TAK/ATAK and C2/JADC2. No affiliations implied.
    slug: 'defense', name: 'Defense', short: 'A shared map for neighbors',
    icon: 'M12 2 3 6v6c0 4 5 9 9 10 4-1 9-6 9-10V6z M8 12l3 3 5-6',
    headline: 'Who needs to see this?',
    lead: 'After a storm, a neighborhood team needs to know which paths are still open. A map on a local computer gives everyone a starting point.',
    example: 'A footpath floods.',
    features: ['onemap', 'gateway', 'approvals', 'ai'],
    steps: [
      ['OneMap', 'works', 'With a map pack installed, check local streets offline on the desktop.'],
      ['Team positions from ATAK', 'planned', 'Imagine seeing which volunteers are near the flooded path on OneMap.'],
      ['Owner approval', 'works', 'AI can ask, only you approve. The gate logs app decisions. Sharing closures is planned.'],
    ],
    work: 'We use TAK tools, including ATAK. Command and control (C2) and Joint All-Domain Command and Control (JADC2) inform how we think about bringing observations together for human review. The optional TAK Server app has an installation block.',
    links: [['Offline maps', 'apps/offline-maps/'], ['TAK Server', 'apps/tak-server/'], ['Approval guide', 'docs/concepts/approvals-and-agents/']],
    ask: 'What would your neighbors want on a shared map?',
  },
  {
    // docs/REQUIREMENTS.md P-8, N-6, F-11, docs/map/clients-and-map.md,
    // site/src/content/docs/docs/concepts/fabric.md, apps/{mosquitto,home-assistant}/onemind.app.yaml.
    slug: 'agriculture', name: 'Agriculture', short: 'Local readings for growers',
    icon: 'M4 20 16 8 M5 18C1 5 12 6 21 3 20 15 16 20 5 18Z M11 13v-3 M11 13h5',
    headline: 'What changed in the greenhouse?',
    lead: 'A grower in the house wants to know how quickly the greenhouse warmed up before deciding whether to open a vent.',
    example: 'The morning gets warmer.',
    features: ['desktop', 'fabric', 'onemap', 'market'],
    steps: [
      ['A box by the plants', 'works', 'Join a second computer to your hub and check its last heartbeat on the desktop.'],
      ['Fabric between boxes', 'building', 'The mesh connects sites. Eventually a box could hold readings until the link returns.'],
      ['Greenhouse on OneMap', 'planned', 'Place your box on the map and compare sensor readings before opening a vent.'],
    ],
    work: 'The Market lists Mosquitto for sensor messages and Home Assistant for automation. Linking readings to a greenhouse record on OneMap is a proposed workflow.',
    links: [['Home Assistant', 'apps/home-assistant/'], ['Mosquitto', 'apps/mosquitto/'], ['Connecting machines', 'docs/concepts/fabric/']],
    ask: 'Which reading would help you make a better decision?',
  },
  {
    // apps/{homebox,paperless-ngx}/onemind.app.yaml, site/src/content/docs/docs/{guides,concepts}/backups.md.
    slug: 'homesteading', name: 'Homesteading', short: 'One hub for house and land',
    icon: 'M2 11 12 3l10 8 M5 10v11h14V10 M9 21v-7h6v7',
    headline: 'Where is the spare part?',
    lead: 'A pump breaks. You need the spare part, the manual and a way to recover a missing copy.',
    example: 'Find the pump manual.',
    features: ['market', 'backups', 'approvals'],
    steps: [
      ['Market catalog', 'works', 'Check trust cards for Homebox and Paperless-ngx before installing either app.'],
      ['Backup setup', 'works', 'Approve a destination, save the emergency kit and verify a snapshot.'],
      ['Image recovery', 'building', 'Developer tools can restore a file. Recovery on a released image still needs testing.'],
    ],
    work: 'Try a recovery drill with a practice copy of the manual from Paperless-ngx. Homebox could tell you which shelf holds the part. Keep a separate copy of important files while the system is in development.',
    links: [['Homebox', 'apps/homebox/'], ['Paperless-ngx', 'apps/paperless-ngx/'], ['Backup guide', 'docs/guides/backups/']],
    ask: 'What do you want to keep running close to home?',
  },
  {
    // docs/map/{interface-shell,market-and-app-hosting,clients-and-map}.md,
    // apps/{paperless-ngx,vikunja}/onemind.app.yaml, site/src/data/status.ts (phone distribution).
    slug: 'entrepreneurship', name: 'Entrepreneurship', short: 'Documents and team tasks',
    icon: 'M3 7h18v14H3z M8 7V3h8v4 M3 12h18 M10 12v3h4v-3',
    headline: 'Where does the work live?',
    lead: 'A small team wants to keep its documents on its own computer and make it clear who reviews each one.',
    example: 'A document needs a decision.',
    features: ['desktop', 'market', 'approvals', 'phone'],
    steps: [
      ['Desktop and apps', 'works', 'Open the Market. Look up Paperless-ngx for archiving documents and Vikunja for review tasks.'],
      ['Install approval', 'works', 'Check the trust card and scan. Only an owner can approve an agent’s request.'],
      ['Phone app', 'building', 'Review requests away from your desk. For now, build the app yourself.'],
    ],
    work: `${PRODUCT_NAME} handles the decision to install an app. Your team handles the document review. In this example, a person moves the task from the archive to the reviewer’s list.`,
    links: [['Paperless-ngx', 'apps/paperless-ngx/'], ['Vikunja', 'apps/vikunja/'], ['Trust cards', 'docs/concepts/apps-and-trust-cards/']],
    ask: 'Which document moves through too many tools?',
  },
  {
    // apps/{memos,vikunja}/onemind.app.yaml, docs/map/clients-and-map.md (Inbox, push),
    // site/src/data/status.ts (notifications, quiet hours).
    slug: 'personal-performance', name: PERSONAL_FIELD_LABEL, short: 'Your notes and daily routines',
    icon: 'M12 2a10 10 0 1 0 .01 0 M12 6v6l4 3',
    headline: 'What helped you focus?',
    lead: 'Try keeping a short journal of interruptions, then change one part of your morning and compare notes.',
    example: 'A quieter start to the day.',
    features: ['market', 'notifications', 'phone'],
    steps: [
      ['Personal apps', 'works', 'Look up Memos for private notes and Vikunja for a short task list.'],
      ['Notifications', 'building', 'Set quiet hours while working. Phone push delivery is still in development.'],
      ['Phone inbox', 'works', 'After a break, read an alert in the developer app and open the request.'],
    ],
    work: 'The inbox works in the developer app. Push delivery is a separate project. The aim is to alert you without putting the message text in the push itself.',
    links: [['Memos', 'apps/memos/'], ['Vikunja', 'apps/vikunja/'], ['Phone guide', 'docs/guides/phone-app/']],
    ask: 'Which part of your day would you like to understand?',
  },
  {
    // docs/REQUIREMENTS.md W-2, docs/learning/, site/src/components/ApprovalDemo.astro,
    // docs/DECISIONS.md D-027–029, site/src/content/docs/docs/concepts/approvals-and-agents.md.
    slug: 'home-education', name: 'Home Education', short: 'Learn by running a box',
    icon: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
    headline: 'Who gave the app permission?',
    lead: 'Follow one request from an AI assistant to a human decision. Then look for the record that tells you what happened.',
    example: 'An agent asks to install ntfy.',
    features: ['market', 'ai', 'gateway', 'approvals', 'activity'],
    steps: [
      ['Read a trust card', 'works', 'Find ntfy in the Market. Does the latest scan allow installation?'],
      ['Try the approval demo', 'works', 'Deny, reset and approve. Compare the results. This browser exercise installs nothing.'],
      ['Check the audit log', 'works', 'On a developer hub, compare who asked for an action with who decided.'],
    ],
    work: `The lessons behind ${PRODUCT_NAME} started with the founder learning how to build an operating system. Use the same lessons to go from the browser exercise to a practice hub.`,
    links: [['ntfy', 'apps/ntfy/'], ['Try the demo', 'os/#approval'], ['Lessons', 'learn/']],
    ask: 'What would you like to learn on your own box?',
  },
];
