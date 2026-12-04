// SPDX-License-Identifier: Apache-2.0
// Market 2.0 (M2-6, #1515): the signed catalogue of upstream references and the proposed app updates, and the one
// registry of every app (M2-8, #1516). All three are read through the generated client; nothing is cached or invented.
import { type OneMind, type components } from '@onemind/sdk';
import { viaSdk } from '../lib/gateway';
import { uuidv4 } from '../lib/uuid';

export type CatalogueEntry = components['schemas']['MarketCatalogueEntry'];
export type UpdateCandidate = components['schemas']['UpdateCandidate'];
export type ProposeResult = components['schemas']['ProposeResult'];
export type RegistryRow = components['schemas']['RegistryRow'];

export function readCatalogue(client: OneMind) {
  return viaSdk(() => client.call<CatalogueEntry[]>({ method: 'GET', path: '/v1/market/catalogue' }));
}
export function readUpdates(client: OneMind) {
  return viaSdk(() => client.call<UpdateCandidate[]>({ method: 'GET', path: '/v1/market/updates' }));
}
/** Files one app.update request per ready candidate. Each waits for an owner; nothing is approved or applied here. */
export function proposeUpdates(client: OneMind) {
  return viaSdk(() => client.call<ProposeResult>({ method: 'POST', path: '/v1/market/updates/propose', headers: { 'Idempotency-Key': uuidv4() } }));
}
export function readRegistry(client: OneMind) {
  return viaSdk(() => client.call<RegistryRow[]>({ method: 'GET', path: '/v1/app-registry' }));
}
