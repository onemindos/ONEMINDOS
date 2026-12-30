// SPDX-License-Identifier: Apache-2.0
import { browserLocales } from './index';

/** The signed-in Agenda and its Settings sample share region and clock conventions. */
export function agendaDateLocale(locale: string): string {
  if (locale.includes('-')) return locale;
  for (const tag of browserLocales()) {
    try {
      const { language, region, hourCycle } = new Intl.Locale(tag);
      if (language === locale.toLowerCase() && (region || hourCycle)) {
        return new Intl.Locale(locale, { region, hourCycle }).toString();
      }
    } catch {
      // A malformed browser language cannot supply a formatting preference.
    }
  }
  return locale;
}
