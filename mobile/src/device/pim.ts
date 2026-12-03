// SPDX-License-Identifier: Apache-2.0
// Contacts and calendar access state for the permissions screen. Reading only checks; Move to OneMind asks.
import * as Calendar from 'expo-calendar/legacy';
import * as Contacts from 'expo-contacts/legacy';
import { permissionState } from './permission';

export async function contactsPermission(): Promise<string> {
  return permissionState(await Contacts.getPermissionsAsync());
}

export async function calendarPermission(): Promise<string> {
  return permissionState(await Calendar.getCalendarPermissionsAsync());
}
