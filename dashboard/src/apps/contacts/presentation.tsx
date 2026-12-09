// SPDX-License-Identifier: Apache-2.0
import { decodeContactBody, encodeContactBody, type components } from '@onemind/sdk';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import type { BuiltinRecordPresentation } from '../BuiltinAppScreen';
import { useBuiltinClient, type BuiltinRecord } from '../registry';

const DIALABLE = /^[+\d\s().-]{3,40}$/;

function ContactBody({ record }: { record: BuiltinRecord }) {
  const { phone, email, address, notes } = decodeContactBody(record.body);
  const fields = [['Phone', phone], ['Email', email], ['Address', address], ['Notes', notes]].filter(([, value]) => value);
  const dial = phone && DIALABLE.test(phone) ? phone.replace(/[^+\d]/g, '') : undefined;
  return <>
    {(dial || email) && <div className="builtin-actions">
      {dial && <a className="om-button" href={`tel:${dial}`}>Call</a>}
      {email && <a className="om-button" href={`mailto:${encodeURIComponent(email)}`}>Email</a>}
    </div>}
    <dl>{fields.map(([label, value]) => <div key={label}>
      <dt>{label}</dt><dd style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{value}</dd>
    </div>)}</dl>
  </>;
}

function contactLine(record: BuiltinRecord) {
  const { phone, email } = decodeContactBody(record.body);
  return [phone, email].filter(Boolean).join(' · ') || undefined;
}

function ContactFields({ id, record }: { id: string; record?: BuiltinRecord }) {
  const { phone, email, address, notes } = decodeContactBody(record?.body);
  return <>
    <label htmlFor={`${id}-phone`}>Phone</label>
    <input id={`${id}-phone`} className="om-input" type="tel" name="phone" maxLength={80} defaultValue={phone} />
    <label htmlFor={`${id}-email`}>Email</label>
    <input id={`${id}-email`} className="om-input" type="email" name="email" maxLength={254} defaultValue={email} />
    <label htmlFor={`${id}-address`}>Address</label>
    <textarea id={`${id}-address`} className="om-input" name="address" rows={3} maxLength={1024} defaultValue={address} />
    <label htmlFor={`${id}-notes`}>Notes</label>
    <textarea id={`${id}-notes`} className="om-input" name="notes" rows={4} maxLength={60_000} defaultValue={notes} />
  </>;
}

function encodeBody(fields: FormData) {
  const field = (name: string) => String(fields.get(name) ?? '');
  return encodeContactBody({
    phone: field('phone').trim(),
    email: field('email').trim(),
    address: field('address').trim(),
    notes: field('notes'),
  });
}

function useSites() {
  const client = useBuiltinClient();
  return usePoll(() => viaSdk(() => client.call<components['schemas']['GeoSite'][]>({
    method: 'GET', path: '/v1/sites',
  })), 0);
}

function ContactPlace({ placeId }: { placeId: string }) {
  const { data } = useSites();
  return <p>Place · {data?.find((site) => site.id === placeId)?.name ?? placeId}</p>;
}

function ContactPlaceField({ id, value }: { id: string; value?: string | null }) {
  const { data } = useSites();
  return <>
    <label htmlFor={id}>Place</label>
    <input id={id} className="om-input" name="place" list={`${id}-options`} maxLength={100} defaultValue={value ?? ''} />
    <datalist id={`${id}-options`}>
      {data?.map((site) => <option key={site.id} value={site.id} label={site.name} />)}
    </datalist>
  </>;
}

export default {
  label: 'contact', titleLabel: 'Name', layout: 'grid', subtitle: contactLine,
  empty: { icon: 'user', title: 'No contacts yet', hint: 'Keep phone numbers, emails and addresses for the people and places you rely on. They stay on this box.', action: 'Add your first contact' }, Body: ContactBody, BodyField: ContactFields, encodeBody, Place: ContactPlace, PlaceField: ContactPlaceField,
} satisfies BuiltinRecordPresentation;
