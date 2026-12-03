// SPDX-License-Identifier: Apache-2.0
// G8: keeps the box told about this phone while the app is open, and puts every sensor request in front of the
// person as an approval. Nothing runs while the app is closed, and nothing runs when the switch is off.
import { useCallback, useEffect, useRef, useState } from 'react';
import { Alert, AppState } from 'react-native';
import { OP, type OneMindApi } from '../api/client';
import type { PhoneSensorRequest } from '../api/types';
import { uuidv4 } from './uuid';
import { askText, loadSettings, OFF, POLL_EVERY_MS, REPORT_EVERY_MS, reportNow, saveSettings, type PhoneNodeSettings } from './phoneNode';

const listeners = new Set<(s: PhoneNodeSettings) => void>();

/** This phone's switches: loaded once, shared by the screen and the sync: a change on one reaches the other. */
export function usePhoneNodeSettings(): [PhoneNodeSettings | undefined, (next: PhoneNodeSettings) => Promise<void>] {
  const [value, setValue] = useState<PhoneNodeSettings>();
  useEffect(() => {
    let live = true;
    const on = (s: PhoneNodeSettings) => live && setValue(s);
    listeners.add(on);
    void loadSettings().then(on);
    return () => { live = false; listeners.delete(on); };
  }, []);
  const set = useCallback(async (next: PhoneNodeSettings) => {
    await saveSettings(next);
    const kept = next.report ? next : OFF;
    listeners.forEach((l) => l(kept));
  }, []);
  return [value, set];
}

/** Show one request as an approval; resolves with the person's answer, or undefined if it was dismissed. */
export function askPerson(r: PhoneSensorRequest): Promise<boolean | undefined> {
  const { title, body } = askText(r);
  return new Promise((resolve) =>
    Alert.alert(title, body, [
      { text: 'Deny', style: 'cancel', onPress: () => resolve(false) },
      { text: 'Allow', onPress: () => resolve(true) },
    ], { cancelable: true, onDismiss: () => resolve(undefined) }),
  );
}

export function usePhoneNodeSync({ api, features, label, ask = askPerson }: {
  api: OneMindApi;
  features: { has(op: string): boolean };
  label: string;
  ask?: (r: PhoneSensorRequest) => Promise<boolean | undefined>;
}) {
  const [settings] = usePhoneNodeSettings();
  const shown = useRef(new Set<string>());
  const served = features.has(OP.phoneNodeReport);
  const on = served && settings?.report === true;
  useEffect(() => {
    if (!on || !settings) return;
    let live = true;
    const report = () => { if (AppState.currentState === 'active') void reportNow(api, label, settings).catch(() => undefined); };
    const poll = async () => {
      if (AppState.currentState !== 'active') return;
      const waiting = await api.phoneNodeRequests().catch(() => [] as PhoneSensorRequest[]);
      for (const r of waiting) {
        if (shown.current.has(r.id) || !settings.lends.includes(r.sensor)) continue;
        shown.current.add(r.id);
        const allow = await ask(r);
        if (allow !== undefined && live) await api.answerPhoneRequest(r.id, allow, uuidv4()).catch(() => undefined);
        else shown.current.delete(r.id); // dismissed: ask again at the next look while it still waits
      }
    };
    report();
    void poll();
    const a = setInterval(report, REPORT_EVERY_MS);
    const b = setInterval(() => void poll(), POLL_EVERY_MS);
    return () => { live = false; clearInterval(a); clearInterval(b); };
  }, [on, settings, api, label, ask]);
}
