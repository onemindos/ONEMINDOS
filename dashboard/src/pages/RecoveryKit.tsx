// SPDX-License-Identifier: Apache-2.0
import { useId, useState, type FormEvent } from 'react';
import { Button } from '@onemind/ui';
import type { components } from '@onemind/sdk';
import { t } from '../i18n';
import { inKiosk } from '../shell/lock/state';
import { TextField } from './parts';

type Kit = components['schemas']['SetupKit'];
type Method = components['schemas']['SetupFinishBody']['method'];

export function RecoveryKit({ kit, busy, onSaved }: { kit: Kit; busy: boolean; onSaved: (method: Method) => void }) {
  const id = useId();
  const kiosk = inKiosk();
  const [method, setMethod] = useState<Method>();
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState(false);
  const [copied, setCopied] = useState<Record<string, string>>({});
  const paper = method === 'paper';
  const codes = [
    { key: 'account', label: t('kit.code'), value: kit.recovery_code },
    ...(kit.disk_recovery_key ? [{ key: 'disk', label: t('kit.diskKey'), value: kit.disk_recovery_key }] : []),
    ...(kit.owner_key ? [{ key: 'owner', label: t('kit.ownerKey'), value: kit.owner_key }] : []),
    ...(kit.owner_key && kit.owner_key_check ? [{ key: 'check', label: t('kit.ownerKeyCheck'), value: kit.owner_key_check }] : []),
  ];
  const entryComplete = !paper || codes.every(({ key }) => copied[key]?.trim());
  const ready = !!method && confirmed && !busy && entryComplete;
  const save = (how: Exclude<Method, 'paper'>) => {
    try {
      if (how === 'download') {
        const text = [t('kit.title'), t('kit.warning'), '', t('kit.code'), kit.recovery_code,
          ...(kit.disk_recovery_key ? ['', t('kit.diskKey'), kit.disk_recovery_key] : []),
          ...(kit.owner_key ? ['', t('kit.ownerKey'), kit.owner_key, `${t('kit.ownerKeyCheck')}: ${kit.owner_key_check ?? ''}`] : [])].join('\n');
        const url = URL.createObjectURL(new Blob([text], { type: 'text/plain;charset=utf-8' }));
        const link = document.createElement('a');
        link.href = url;
        link.download = 'onemind-recovery-kit.txt';
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(URL.revokeObjectURL.bind(URL, url), 1000);
      } else {
        // This sheet also works from the password reset screen. Print CSS leaves only the kit visible.
        window.print();
      }
      setMethod(how);
      setConfirmed(false);
      setError(false);
    } catch {
      setError(true);
    }
  };
  const finish = (event: FormEvent) => {
    event.preventDefault();
    if (!method || !ready) return;
    if (paper && !codes.every(({ key, value }) => copied[key]?.trim() === value)) {
      setError(true);
      return;
    }
    onSaved(method);
  };
  return (
    <form onSubmit={finish} className="dash-signin-form">
      {paper ? <>
        <h2>{t('kit.verifyPaper')}</h2>
        <p>{t('kit.enterPaper')}</p>
        {codes.map(({ key, label }) => <TextField key={key} id={`${id}-paper-${key}`} label={label} type="password"
          value={copied[key] ?? ''} onChange={value => { setCopied(previous => ({ ...previous, [key]: value })); setError(false); }} />)}
        <Button type="button" variant="ghost" disabled={busy} onClick={() => {
          setMethod(undefined);
          setCopied({});
          setConfirmed(false);
          setError(false);
        }}>{t('kit.reviewPaper')}</Button>
      </> : <>
        <div className="dash-kit-sheet">
          <h2>{t('kit.title')}</h2>
          <p className="om-note om-tone-warn">{t('kit.warning')}</p>
          {kiosk && <p>{t('kit.paper')}</p>}
          <dl>
            <dt>{t('kit.code')}</dt><dd><code>{kit.recovery_code}</code></dd>
            {kit.disk_recovery_key && <><dt>{t('kit.diskKey')}</dt><dd><code>{kit.disk_recovery_key}</code></dd></>}
            {kit.owner_key && <><dt>{t('kit.ownerKey')}</dt><dd><code>{kit.owner_key}</code>
              {' '}<span>{t('kit.ownerKeyCheck')}: <code>{kit.owner_key_check}</code></span></dd></>}
          </dl>
        </div>
        <div className="dash-identity-actions">
          {kiosk ? <Button type="button" onClick={() => setMethod('paper')} disabled={busy}>{t('kit.verifyPaper')}</Button> : <>
            <Button type="button" onClick={() => save('download')} disabled={busy}>{t('kit.download')}</Button>
            <Button type="button" onClick={() => save('print')} disabled={busy}>{t('kit.print')}</Button>
          </>}
        </div>
      </>}
      {error && <p role="alert">{t(paper ? 'kit.paperMismatch' : 'kit.saveFailed')}</p>}
      <label className="dash-identity-check">
        <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} disabled={!method || !entryComplete || busy} />
        {t('kit.saved')}
      </label>
      <Button type="submit" variant="primary" disabled={!ready}>{t('kit.finish')}</Button>
    </form>
  );
}
