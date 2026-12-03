// SPDX-License-Identifier: Apache-2.0
// Whether this build can use a passkey at all (founder decision A1, mobile/README.md "Passkeys"). iOS lets an
// app use a passkey only for a name it is linked to (Associated Domains `webcredentials:<name>`). This repo does
// not invent a domain, so app.json carries none and the iPhone build has no usable passkey: the app then falls
// back to the approval key (Secure Enclave) and says so, instead of offering "Approve with passkey" that cannot work.
import Constants from 'expo-constants';
import { Platform } from 'react-native';

type Cfg = { ios?: { associatedDomains?: string[] } } | null | undefined;

export function passkeysLinked(os: string = Platform.OS, config: Cfg = Constants.expoConfig as Cfg): boolean {
  if (os !== 'ios') return true; // Android asset links are checked by the platform, not visible in the config
  return !!config?.ios?.associatedDomains?.some((d) => d.startsWith('webcredentials:') && d.length > 'webcredentials:'.length);
}
