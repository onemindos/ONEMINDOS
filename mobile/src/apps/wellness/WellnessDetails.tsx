// SPDX-License-Identifier: Apache-2.0
import { decodeWellnessBody, WELLNESS_METRICS } from '@onemind/sdk';
import type { BuiltinRecord } from '../../api/client';
import { P } from '../../ui/bits';

export function WellnessDetails({ record }: { record: BuiltinRecord }) {
  const { entry, notes } = decodeWellnessBody(record.body);
  return <>
    {entry && <>
      <P>Date · {entry.date}</P>
      {WELLNESS_METRICS.map(({ key, label, unit }) => entry[key] != null
        ? <P key={key}>{label} · {entry[key]}{unit && ` ${unit}`}</P>
        : null)}
    </>}
    {notes && <P>{notes}</P>}
  </>;
}
