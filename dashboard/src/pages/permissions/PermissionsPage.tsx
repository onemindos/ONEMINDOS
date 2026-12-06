// SPDX-License-Identifier: Apache-2.0
// Settings > Permissions (gateway permissions design §3.12, row "Settings → Permissions"). One page,
// one tab per question a first-time owner asks: who has access, how each requester's requests are
// handled (Modes), and the rules that answer for you. Each tab has its own address
// (/settings/permissions/<tab>) so a notification can open it directly.
import { useEffect, useState, type ComponentType } from 'react';
import { Link, useParams } from 'react-router';
import { useSignedIn } from '../../session';
import { PageHeader } from '@onemind/ui';
import { WhoHasAccess } from '../SettingsSecurity';
import { AutoApproved } from './AutoApproved';
import { Modes } from './Modes';
import { Never } from './Never';
import { Rules } from './Rules';

export interface PermissionsTab {
  id: string;
  label: string;
  Body: ComponentType<{ item?: string }>;
}

export const TABS: PermissionsTab[] = [
  { id: 'modes', label: 'Modes', Body: Modes },
  { id: 'rules', label: 'Rules', Body: Rules },
  { id: 'never', label: 'Never', Body: Never },
  { id: 'auto-approved', label: 'Auto-approved', Body: AutoApproved },
  { id: 'access', label: 'Who has access', Body: WhoHasAccess },
];

type FactorPolicy = 'password_bootstrap' | 'levels';

/** D-046: which factor policy covers this account's approvals, from GET /v1/me step_up.policy. */
export function FactorPolicyNote() {
  const { api } = useSignedIn();
  const [policy, setPolicy] = useState<FactorPolicy>();
  useEffect(() => {
    let alive = true;
    const me = (api as { me?: () => Promise<{ step_up?: Record<string, unknown> }> }).me;
    me?.call(api).then((m) => {
      const p = m?.step_up?.policy;
      if (alive && (p === 'password_bootstrap' || p === 'levels')) setPolicy(p);
    }).catch(() => undefined);
    return () => { alive = false; };
  }, [api]);
  if (policy !== 'password_bootstrap') return null;
  return (
    <p className="om-note om-tone-warn" role="status" data-testid="factor-policy">
      Approvals use your password. Add an authenticator or passkey to protect high-risk actions.{' '}
      <Link to="/settings/sign-in-keys">Add one</Link>. Until you do, your password approves every request on your home
      network, including erasing data and security changes.
    </p>
  );
}

export function PermissionsPage() {
  const { tab, item } = useParams();
  const current = TABS.find((t) => t.id === tab) ?? TABS[0]!;
  const Body = current.Body;
  return (
    <>
      <PageHeader
        title="Permissions"
        lede="Nothing on your box changes until a person approves it. Here you choose which requests wait for you, which are refused, and which your own rules may answer for you."
      />
      <FactorPolicyNote />
      <nav aria-label="Permissions sections" className="om-set-chips">
        {TABS.map((t) => (
          <Link key={t.id} to={`/settings/permissions/${t.id}`} className="om-set-chip" aria-current={t.id === current.id ? 'page' : undefined}>
            {t.label}
          </Link>
        ))}
      </nav>
      <Body key={current.id} item={item} />
    </>
  );
}
