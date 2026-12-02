// SPDX-License-Identifier: Apache-2.0
// The phone's own Contacts and Calendar (expo-contacts, expo-calendar: MIT, Expo SDK 58, read only: the write
// permissions are blocked in app.json), the photo library count and the system file picker. Kept apart from
// the screen so its tests load no native module.
import * as Calendar from 'expo-calendar/legacy';
import * as Contacts from 'expo-contacts/legacy';
import { DocumentPicker, File, MediaLibrary } from '../device/files';
import type { PhoneContact, PhoneEvent } from './readers';

export interface PickedFile {
  name: string;
  text(): Promise<string>;
  /** Removes the app's own cached copy of the picked file (never the person's original). */
  discard(): void;
}

export interface MoveDevice {
  /** Undefined when the person did not allow access. */
  contacts(): Promise<PhoneContact[] | undefined>;
  /** Event times inside [from, to), every calendar on the phone. Undefined when not allowed. */
  events(from: Date, to: Date): Promise<PhoneEvent[] | undefined>;
  /** How many photos and videos the phone holds, or undefined when not allowed. */
  photoCount(): Promise<number | undefined>;
  pickFile(): Promise<PickedFile | undefined>;
  timeZone(): string | undefined;
}

const PAGE = 500;

export const nativeMove: MoveDevice = {
  async contacts() {
    if ((await Contacts.requestPermissionsAsync()).status !== 'granted') return undefined;
    const fields = [Contacts.Fields.Name, Contacts.Fields.PhoneNumbers, Contacts.Fields.Emails, Contacts.Fields.Addresses,
      Contacts.Fields.Company, Contacts.Fields.Note];
    const out: PhoneContact[] = [];
    for (let offset = 0; ; offset += PAGE) {
      const page = await Contacts.getContactsAsync({ fields, pageSize: PAGE, pageOffset: offset });
      out.push(...(page.data as PhoneContact[]));
      if (!page.hasNextPage || page.data.length === 0) return out;
    }
  },
  async events(from, to) {
    if ((await Calendar.requestCalendarPermissionsAsync()).status !== 'granted') return undefined;
    const calendars = await Calendar.getCalendarsAsync(Calendar.EntityTypes.EVENT);
    if (calendars.length === 0) return [];
    return (await Calendar.getEventsAsync(calendars.map((c) => c.id), from, to)) as PhoneEvent[];
  },
  async photoCount() {
    const p = await MediaLibrary.getPermissionsAsync(false, ['photo', 'video']);
    if (!p.granted) return undefined;
    const page = await MediaLibrary.getAssetsAsync({ first: 1, mediaType: [MediaLibrary.MediaType.photo, MediaLibrary.MediaType.video] });
    return page.totalCount;
  },
  async pickFile() {
    const r = await DocumentPicker.getDocumentAsync({ copyToCacheDirectory: true, multiple: false });
    const a = r.canceled ? undefined : r.assets[0];
    if (!a) return undefined;
    const f = new File(a.uri);
    return {
      name: a.name,
      text: () => f.text(),
      discard: () => {
        try {
          f.delete();
        } catch {
          // already gone
        }
      },
    };
  },
  timeZone() {
    try {
      return Intl.DateTimeFormat().resolvedOptions().timeZone || undefined;
    } catch {
      return undefined;
    }
  },
};
