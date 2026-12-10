// SPDX-License-Identifier: Apache-2.0
import { sha256 } from '@noble/hashes/sha2.js';
import { bytesToHex, utf8ToBytes } from '@noble/hashes/utils.js';
import { deleteSecret, loadSecret, saveSecret } from '../storage';

export interface LastSeenBox {
  name: string;
  at: number;
}

const key = (hubUrl: string) => `onemind.box-last-seen.v1.${bytesToHex(sha256(utf8ToBytes(hubUrl)))}`;

export async function readLastSeenBox(hubUrl: string): Promise<LastSeenBox | undefined> {
  try {
    const box = JSON.parse((await loadSecret(key(hubUrl))) ?? 'null') as LastSeenBox | null;
    if (box && typeof box.name === 'string' && box.name.trim() && Number.isFinite(box.at)) return box;
  } catch {
    // A missing secure store or an older invalid record leaves Home without a saved name.
  }
}

export const saveLastSeenBox = (hubUrl: string, box: LastSeenBox) => saveSecret(key(hubUrl), JSON.stringify(box));
export const clearLastSeenBox = (hubUrl: string) => deleteSecret(key(hubUrl));
