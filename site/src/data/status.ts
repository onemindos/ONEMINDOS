// SPDX-License-Identifier: Apache-2.0
import { PRODUCT_NAME } from '../brand.mjs';
// "What works today", shown on the home page and on the tour (/os/). Every status must match the
// docs page src/content/docs/docs/index.md; a pull request that changes what works updates both.
import type { App } from '../lib/apps';

export type State = 'works' | 'review' | 'building' | 'planned';
export type Row = { what: string; state: State; note: string };
export const stateLabel = { works: 'Works today', review: 'In review', building: 'Being built', planned: 'Planned' } as const;

export function statusRows(apps: App[]): Row[] {
  return [
    { what: 'Node agent and heartbeat', state: 'works', note: 'onemindd reports board, OS, k3s and disk every 10 s; never serials, MACs or IPs.' },
    { what: 'Approval gate and audit log', state: 'works', note: 'Every change is an action; only an owner approves; hash-chained audit.' },
    { what: 'Dashboard', state: 'works', note: 'A desktop with wallpaper, windows, dock and Spaces, plus Market, Installed, Approvals, Activity, Nodes, Settings and built-in apps such as calendar, contacts, notes, photos and mail. Stale data is never shown as live.' },
    { what: 'CLI', state: 'works', note: 'About 80 command groups, among them login, status, nodes, apps, actions (install, approve, deny, watch), audit verify, backup, storage, mesh, stop, update and the mcp bridge.' },
    { what: `Apps (${apps.length})`, state: 'works', note: 'Each has a manifest, pinned images and a trust card, and installs only while its latest scan passes.' },
    { what: 'One-command developer install', state: 'works', note: 'deploy/install.sh on stock Debian 13, hub or node, plus a Mac practice hub. No OS rollback.' },
    { what: 'Scan gate, AI agents over MCP', state: 'works', note: 'No install without a fresh passing scan; agents can request, never approve.' },
    { what: 'App intake at scale', state: 'works', note: 'Scaffolder + CI gate: licence, digest pins, Trivy, ClamAV, smoke test; daily rescan.' },
    { what: 'OS updates with rollback', state: 'building', note: 'Update client (signed TUF channel, policy, pre-update snapshot, RAUC A/B) is on main, and the security channel publishes signed alpha bundles. An update is kept only after k3s and core services prove healthy.' },
    { what: `${PRODUCT_NAME} image (Debian 13)`, state: 'building', note: 'Read-only image built and boot-tested in CI. Signed alpha builds are published as GitHub pre-releases for testing; no stable release yet.' },
    { what: 'Backups', state: 'building', note: 'restic ships in the image, with whole-box restore. First boot prepares the backup agent on a hub; nothing is backed up until the owner adds a destination and approves it.' },
    { what: 'Multi-site fabric', state: 'building', note: 'NATS leaf nodes with store-and-forward over a self-hosted Headscale mesh. On the image the hub starts its mesh at first boot and other boxes join with a join code.' },
    { what: 'Notifications', state: 'building', note: 'Alerts, inbox, email, webhook, ntfy and SMS channels, encrypted push that carries no message text, quiet hours on main. Matrix and Telegram channels still open.' },
    { what: 'Phone apps', state: 'building', note: 'Android and iPhone app for nodes, apps, approvals and activity. On main; build it yourself, no store release.' },
    { what: 'Plugin UI extension points', state: 'building', note: 'Five defined places (home tile, map layer, settings panel, commands, dock item) and a Plugins screen are on main; headless stays first-class.' },
  ];
}
