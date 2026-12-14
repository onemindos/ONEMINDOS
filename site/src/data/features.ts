// SPDX-License-Identifier: Apache-2.0
import type { fieldColors } from './field-colors.mjs';
import type { State } from './status';

// "Works today" refers to the named capability in the developer build.
// For mixed features, match src/data/status.ts and state the boundary at the point of use.
// Examples are questions to explore, not integrations. See src/data/fields.ts for
// each scenario's requirements, app manifests and proposed parts.
type Feature = {
  name: string;
  short: string;
  icon: string;
  state: State;
  intro: string;
  detail: string;
  guide: string;
  uses: Record<keyof typeof fieldColors, string>;
};

export const features = {
  // docs/DECISIONS.md D-027–029, site/src/content/docs/docs/concepts/approvals-and-agents.md.
  gateway: {
    name: 'Gateway', short: 'Check permissions', state: 'works',
    icon: 'M4 20V4h16v16 M2 20h5m10 0h5 M3 12h12m-4-4 4 4-4 4',
    intro: 'A request to change the box goes through the gateway. It checks what was requested and whether it has permission to run.',
    detail: 'An approval covers the exact request. It expires, and retrying the same request after a connection drops doesn’t create a second action.',
    guide: 'docs/concepts/approvals-and-agents/',
    uses: {
      defense: 'Check a request to install offline maps.',
      agriculture: 'Review a request to add a sensor messaging app.',
      homesteading: 'Check a new backup destination.',
      entrepreneurship: 'Review a request to share an app.',
      'personal-performance': 'Check which app an agent wants to add.',
      'home-education': 'What happens when a request expires?',
    },
  },
  // docs/map/clients-and-map.md (Dashboard Map, region download, map twin, TAK).
  onemap: {
    name: 'OneMap', short: 'Explore offline maps', state: 'works',
    icon: 'M2 6l6-3 8 3 6-3v15l-6 3-8-3-6 3z M8 3v15 M16 6v15',
    intro: 'With a local map pack installed, the desktop shows streets, machines and tracked assets around your site, even offline.',
    detail: 'A fresh box needs a pack. Region downloads and the phone map are being built. Placing your box on the map and showing team positions from ATAK are planned.',
    guide: 'docs/',
    uses: {
      defense: 'Find the streets beside a flooded path.',
      agriculture: 'Could a greenhouse pin hold a temperature history?',
      homesteading: 'Check the map around the house and shed.',
      entrepreneurship: 'Locate machines at a work site.',
      'personal-performance': 'Check a familiar street without going online.',
      'home-education': 'Compare OneMap before and after installing a pack.',
    },
  },
  // docs/map/{interface-shell,fabric-agents-and-identity}.md, docs/DECISIONS.md D-027–029.
  approvals: {
    name: 'Approvals', short: 'Review changes', state: 'works',
    icon: 'M12 2 3 6v6c0 4 5 9 9 10 4-1 9-6 9-10V6z M8 12l3 3 5-6',
    intro: 'AI can ask, only you approve. As the owner, you can read the plan and say yes or no.',
    detail: 'You can approve some low-risk requests in advance. Physical actions and high-risk changes still require a person.',
    guide: 'docs/concepts/approvals-and-agents/',
    uses: {
      defense: 'Decline an app request you do not recognize.',
      agriculture: 'Decide whether to install Home Assistant.',
      homesteading: 'Confirm a restore before overwriting a file.',
      entrepreneurship: 'Review a request to install a team task list.',
      'personal-performance': 'Decide whether to add another tool.',
      'home-education': 'Try both choices in the approval demo.',
    },
  },
  // docs/map/interface-shell.md and docs/map/built-in-apps-and-connectors.md.
  desktop: {
    name: 'Desktop and apps', short: 'Arrange your workspace', state: 'works',
    icon: 'M3 3h18v14H3z M12 17v4 M7 21h10 M3 7h18',
    intro: 'Open apps from the dock, arrange windows and move between workspaces. Notes, Calendar and Contacts are built in.',
    detail: 'Start in Overview to see places, machines, alerts and pending decisions. When data is missing, the desktop tells you.',
    guide: 'docs/getting-started/first-steps/',
    uses: {
      defense: 'Keep the map beside a note about a storm.',
      agriculture: 'Compare a crop note with the calendar.',
      homesteading: 'Keep a repair checklist beside a manual.',
      entrepreneurship: 'Separate planning and document review into workspaces.',
      'personal-performance': 'Set aside a workspace for a single task.',
      'home-education': 'Learn the dock by opening two apps.',
    },
  },
  // docs/map/market-and-app-hosting.md, site/src/content/docs/docs/concepts/apps-and-trust-cards.md.
  market: {
    name: 'Market', short: 'Inspect trust cards', state: 'works',
    icon: 'M3 4h7v7H3z M14 4h7v7h-7z M3 15h7v6H3z M14 18h7 M17.5 14.5v7',
    intro: 'Each app has a trust card with its licence, the exact software images it uses and the results of security scans.',
    detail: 'A catalog listing doesn’t guarantee installation. The gateway requires a recent passing scan. Check the card for any installation block.',
    guide: 'apps/',
    uses: {
      defense: 'Read the installation block on TAK Server.',
      agriculture: 'Inspect Mosquitto for sensor messages.',
      homesteading: 'Look up Homebox for spare parts.',
      entrepreneurship: 'Compare the roles of Paperless-ngx and Vikunja.',
      'personal-performance': 'Check Memos before starting a journal.',
      'home-education': 'Find the latest scan on the ntfy trust card.',
    },
  },
  // docs/map/os-image-and-platform.md, site/src/content/docs/docs/guides/backups.md.
  backups: {
    name: 'Backups and recovery', short: 'Restore a file', state: 'building',
    icon: 'M4 11a8 8 0 1 1 1 5 M4 4v7h7 M12 8v5l3 2',
    intro: 'A developer hub can take encrypted snapshots after you add and approve a destination and save the emergency kit.',
    detail: 'You can verify a snapshot and restore a path or an app. Whole-box recovery is still being tested. Keep a separate copy of important files.',
    guide: 'docs/guides/backups/',
    uses: {
      defense: 'Keep a separate copy of a neighborhood plan.',
      agriculture: 'Test recovery of a crop log.',
      homesteading: 'Recover a missing pump manual.',
      entrepreneurship: 'Verify a snapshot before relying on the archive.',
      'personal-performance': 'Check that yesterday’s journal can be recovered.',
      'home-education': 'Practice restoring a disposable test file.',
    },
  },
  // docs/REQUIREMENTS.md N-6, docs/map/fabric-agents-and-identity.md,
  // site/src/content/docs/docs/concepts/fabric.md.
  fabric: {
    name: 'Fabric mesh', short: 'Connect boxes', state: 'building',
    icon: 'M10 5a2 2 0 1 0 4 0 2 2 0 1 0-4 0 M2 19a2 2 0 1 0 4 0 2 2 0 1 0-4 0 M18 19a2 2 0 1 0 4 0 2 2 0 1 0-4 0 M5 17l6-10m2 0 6 10M6 19h12',
    intro: 'A hub can already welcome another machine and show when it last checked in. The Fabric mesh is how boxes connect across sites.',
    detail: 'We’re building the ability to hold messages when a site loses its connection and forward them when it reconnects.',
    guide: 'docs/concepts/fabric/',
    uses: {
      defense: 'Check which machines have stopped reporting.',
      agriculture: 'Connect a machine by the plants to the house.',
      homesteading: 'Add a workshop computer to the hub.',
      entrepreneurship: 'Review a second machine before it joins.',
      'personal-performance': 'See your computers together in one place.',
      'home-education': 'Observe a machine go from online to stale.',
    },
  },
  // docs/map/clients-and-map.md (inbox and push), site/src/data/status.ts (channels).
  notifications: {
    name: 'Notifications', short: 'Review alerts', state: 'building',
    icon: 'M4 17l2-4V9a6 6 0 0 1 12 0v4l2 4z M10 21h4',
    intro: 'The inbox collects alerts. Open a request from an alert or mark it read. Quiet hours help you choose when to be interrupted.',
    detail: 'The phone inbox works in developer builds. Push delivery is still being tested. The design sends a ping so the phone can fetch the message from the box.',
    guide: 'docs/guides/phone-app/',
    uses: {
      defense: 'Check the inbox for outstanding requests.',
      agriculture: 'Check hub alerts before visiting the greenhouse.',
      homesteading: 'Review an alert after finishing a repair.',
      entrepreneurship: 'Follow an alert to a pending app request.',
      'personal-performance': 'Set quiet hours for a focused morning.',
      'home-education': 'Compare an unread alert with its request.',
    },
  },
  // docs/map/clients-and-map.md, site/src/content/docs/docs/guides/phone-app.md.
  phone: {
    name: 'Phone app', short: 'Check your hub', state: 'building',
    icon: 'M7 2h10q2 0 2 2v16q0 2-2 2H7q-2 0-2-2V4q0-2 2-2 M10 5h4 M11 19h2',
    intro: 'Pair a phone with your hub to check machines, review requests and read activity. The box still makes the permission checks.',
    detail: 'Android and iPhone test builds are available from source. There’s no app store release yet. You can also open the dashboard in your phone browser.',
    guide: 'docs/guides/phone-app/',
    uses: {
      defense: 'Review an alert on your phone.',
      agriculture: 'Check whether the greenhouse computer is online.',
      homesteading: 'Check a request while you are in the shed.',
      entrepreneurship: 'Review an app install away from your desk.',
      'personal-performance': 'Read the inbox during a planned break.',
      'home-education': 'Pair a phone and compare Activity with the desktop.',
    },
  },
  // docs/DECISIONS.md D-027–029, site/src/content/docs/docs/guides/agents.md.
  ai: {
    name: 'AI agents', short: 'Request actions', state: 'works',
    icon: 'M5 6h14v13H5z M12 2v4 M2 10h3m14 0h3 M9 11v1m6-1v1 M9 16h6',
    intro: 'An AI assistant can request an action through the gateway. It has no tool to approve its own request.',
    detail: 'The developer build supports the Model Context Protocol (MCP), a common way for assistants to use tools. The gateway enforces permissions outside the conversation.',
    guide: 'docs/guides/agents/',
    uses: {
      defense: 'Review a request for a mapping app.',
      agriculture: 'Consider a request for a sensor messaging app.',
      homesteading: 'Review a request for an inventory app.',
      entrepreneurship: 'Decide whether to allow a task manager.',
      'personal-performance': 'Consider a request to add a journal.',
      'home-education': 'Compare the agent’s role with the owner’s.',
    },
  },
  // docs/map/fabric-agents-and-identity.md (audit log), site/src/data/status.ts.
  activity: {
    name: 'Activity', short: 'Trace decisions', state: 'works',
    icon: 'M4 3h16v18H4z M8 8h8 M8 12h8 M8 16h5',
    intro: 'The audit log records requests and decisions. You can check the history in Activity and verify the chain of records.',
    detail: 'Each record is linked to the previous one with a digital fingerprint. Changing an earlier entry breaks the chain.',
    guide: 'docs/concepts/approvals-and-agents/',
    uses: {
      defense: 'Check who approved an app change.',
      agriculture: 'Review a request to add a node.',
      homesteading: 'Look for a backup destination change.',
      entrepreneurship: 'Trace an app installation decision.',
      'personal-performance': 'Review a change you made yesterday.',
      'home-education': 'Compare the history after a yes and a no.',
    },
  },
  // docs/map/os-image-and-platform.md, site/src/content/docs/docs/concepts/updates-and-rollback.md.
  updates: {
    name: 'OS updates', short: 'Roll back safely', state: 'building',
    icon: 'M4 8a9 9 0 0 1 15-2l2 2m0-5v5h-5 M20 16a9 9 0 0 1-15 2l-2-2m0 5v-5h5',
    intro: 'The box tries a signed update on a second copy of the operating system. It keeps the new version only after key services pass their checks.',
    detail: 'This is part of the OS image in testing. The developer install on an existing Debian machine does not have OS rollback.',
    guide: 'docs/concepts/updates-and-rollback/',
    uses: {
      defense: 'Check the installed version on a shared box.',
      agriculture: 'Consider when the greenhouse can go offline.',
      homesteading: 'Plan a maintenance window for the hub.',
      entrepreneurship: 'Schedule a trial outside working hours.',
      'personal-performance': 'Check update settings before a busy day.',
      'home-education': 'Compare an image update with an app update.',
    },
  },
} satisfies Record<string, Feature>;

export type FeatureId = keyof typeof features;
export const featureIds = Object.keys(features) as FeatureId[];
