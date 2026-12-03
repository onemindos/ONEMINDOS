// SPDX-License-Identifier: Apache-2.0
// Portable body of a built-in contact record. Keep this format in sync with the gateway.
const PREFIX = "onemind.contact/v1\n";
const FIELD_NAMES = ["phone", "email", "address", "notes"] as const;
export type ContactBody = Record<(typeof FIELD_NAMES)[number], string>;

export function encodeContactBody(contact: ContactBody): string {
  return PREFIX + JSON.stringify(contact);
}

export function decodeContactBody(body = ""): ContactBody {
  const freeText = { phone: "", email: "", address: "", notes: body };
  if (!body.startsWith(PREFIX)) return freeText;
  try {
    const value: unknown = JSON.parse(body.slice(PREFIX.length));
    if (!value || typeof value !== "object" || Array.isArray(value)) return freeText;
    const source = value as Record<string, unknown>;
    const result = { ...freeText, notes: "" };
    for (const [field, text] of Object.entries(source)) {
      if (!Object.hasOwn(result, field) || typeof text !== "string") return freeText;
      result[field as keyof ContactBody] = text;
    }
    return result;
  } catch {
    return freeText;
  }
}
