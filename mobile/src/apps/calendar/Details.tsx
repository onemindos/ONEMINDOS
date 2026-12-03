// SPDX-License-Identifier: Apache-2.0
import type { BuiltinRecord } from '../../api/client';
import { P } from '../../ui/bits';

export function CalendarRecordDetails({ record }: { record: BuiltinRecord }) {
  try {
    const event = JSON.parse(record.body ?? '') as {
      schema_version?: string; starts_at?: string; ends_at?: string; notes?: string;
    } | null;
    if (event?.schema_version === 'onemind.calendar-event/v1' && event.starts_at && event.ends_at) {
      const start = new Date(event.starts_at);
      const end = new Date(event.ends_at);
      if (Number.isFinite(+start) && Number.isFinite(+end)) return <>
        <P>{start.toLocaleString()} – {end.toLocaleString()}</P>
        {event.notes ? <P>{event.notes}</P> : null}
      </>;
    }
  } catch { /* Earlier records have plain-text bodies. */ }
  return <P>{record.body}</P>;
}
