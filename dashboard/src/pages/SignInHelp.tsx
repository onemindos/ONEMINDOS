// SPDX-License-Identifier: Apache-2.0
// "Need help?" on the sign-in page: every way in that a person needs now and then, each with one line that says when.
import { useId } from 'react';
import { t } from '../i18n';

export type HelpView = 'recovery' | 'recover' | 'boxcode' | 'enrol' | 'trust' | 'token' | 'setup';

function Row({ title, when, onClick }: { title: string; when: string; onClick: () => void }) {
  const id = useId();
  return <li>
    <button type="button" className="dash-signin-way" aria-labelledby={`${id}-title`} aria-describedby={`${id}-when`} onClick={onClick}>
      <span id={`${id}-title`} className="dash-signin-way-title">{title}</span>
      <span id={`${id}-when`} className="om-hint">{when}</span>
    </button>
  </li>;
}

/** What is offered depends on this box: a password reset needs a box with a screen and an owner, first setup one without. */
export function SignInHelp({ onPick, locked, setup, forgot, boxCode }: {
  onPick: (view: HelpView) => void; locked: boolean; setup: boolean; forgot: boolean; boxCode: boolean;
}) {
  const token = <Row title={t('signin.help.token')} when={t('signin.help.token.when')} onClick={() => onPick('token')} />;
  if (locked) return <>
    <p>{t('signin.help.unlock')}</p>
    <ul className="dash-signin-ways">{token}</ul>
  </>;
  return <ul className="dash-signin-ways">
    {setup && <Row title={t('signin.help.setup')} when={t('signin.help.setup.when')} onClick={() => onPick('setup')} />}
    {forgot && <Row title={t('signin.help.forgot')} when={t('signin.help.forgot.when')} onClick={() => onPick('recovery')} />}
    <Row title={t('signin.help.locked')} when={t('signin.help.locked.when')} onClick={() => onPick('recover')} />
    {boxCode && <Row title={t('signin.help.boxCode')} when={t('signin.help.boxCode.when')} onClick={() => onPick('boxcode')} />}
    <Row title={t('signin.help.invite')} when={t('signin.help.invite.when')} onClick={() => onPick('enrol')} />
    <Row title={t('signin.help.trust')} when={t('signin.help.trust.when')} onClick={() => onPick('trust')} />
    {token}
  </ul>;
}
