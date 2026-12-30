// SPDX-License-Identifier: Apache-2.0
// Settings > Appearance > Language. Saved for this person only; it changes nothing on the box, so
// it needs no approval.
import { Card } from '@onemind/ui';
import { localeStore } from '../i18n/localeStore';
import { availableLocales, getLocale, setLocale, t, useLocale } from '../i18n';
import { agendaDateLocale } from '../i18n/agendaDate';
import { useSignedIn } from '../session';

/** One evening and one number, as each language writes them. */
const SAMPLE = new Date(2026, 11, 31, 18, 5);
const sample = (id: string) =>
  `${new Intl.DateTimeFormat(agendaDateLocale(id), { dateStyle: 'full', timeStyle: 'short' }).format(SAMPLE)} · ${new Intl.NumberFormat(id).format(1234567.5)}`;

export function LanguagePicker() {
  const { person } = useSignedIn();
  const locale = useLocale();
  const options = availableLocales();
  const choose = (id: string) => {
    localeStore(person).save(id);
    setLocale(id);
  };
  return (
    <Card title={t('language.title')} level={2}>
      <p className="om-hint">{t('language.lede')}</p>
      <label htmlFor="ui-language">{t('language.label')}</label>{' '}
      <select id="ui-language" value={locale} onChange={(e) => choose(e.target.value)}>
        {options.map((o) => (
          <option key={o.id} value={o.id} lang={o.id}>
            {o.label}
          </option>
        ))}
      </select>
      <ul aria-label={t('language.preview')}>
        {options.map((o) => <li key={o.id} lang={o.id}>{o.label}: {sample(o.id)}</li>)}
      </ul>
      {options.length === 1 && <p className="om-hint">{t('language.only', { name: options[0]!.label })}</p>}
      <p className="om-hint">{t('language.current', { id: getLocale() })}</p>
    </Card>
  );
}
