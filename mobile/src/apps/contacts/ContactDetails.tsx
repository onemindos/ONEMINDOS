// SPDX-License-Identifier: Apache-2.0
import { decodeContactBody } from '@onemind/sdk';
import type { BuiltinRecord } from '../../api/client';
import { P } from '../../ui/bits';

export function ContactDetails({ record }: { record: BuiltinRecord }) {
  const { phone, email, address, notes } = decodeContactBody(record.body);
  return <>
    {phone && <P>Phone · {phone}</P>}
    {email && <P>Email · {email}</P>}
    {address && <P>Address · {address}</P>}
    {record.place_id && <P>Place · {record.place_id}</P>}
    {notes && <P>{notes}</P>}
  </>;
}
