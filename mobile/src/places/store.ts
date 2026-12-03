// SPDX-License-Identifier: Apache-2.0
// What the phone remembers about places, only on the phone: the tag last scanned and which places the person
// let the phone watch for. The keychain-backed store is used because that is where the app keeps its other private
// choices; a failed read just means "nothing remembered".
import * as SecureStore from 'expo-secure-store';
import type { TagSeen } from './arrival';

const PLACES_ITEM = 'onemind.places.v1';
export interface PlaceMemory { tag?: TagSeen; watch: string[] }

export async function loadPlaces(): Promise<PlaceMemory> {
  try {
    const raw = await SecureStore.getItemAsync(PLACES_ITEM);
    const v = raw ? (JSON.parse(raw) as Partial<PlaceMemory>) : {};
    const tag = v.tag && typeof v.tag.siteId === 'string' && typeof v.tag.at === 'number' ? v.tag : undefined;
    return { tag, watch: Array.isArray(v.watch) ? v.watch.filter((x): x is string => typeof x === 'string') : [] };
  } catch {
    return { watch: [] };
  }
}

export async function savePlaces(m: PlaceMemory): Promise<void> {
  try {
    await SecureStore.setItemAsync(PLACES_ITEM, JSON.stringify(m), { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY });
  } catch {
    // Not saved: the choice still holds until the app closes.
  }
}
