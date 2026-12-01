// SPDX-License-Identifier: Apache-2.0
import { useId, useRef } from 'react';
import { uuid4, type components } from '@onemind/sdk';
import { Button } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { useBuiltinClient, type BuiltinRecord } from '../registry';

type Attachment = components['schemas']['NoteAttachment'];
type Data = components['schemas']['NoteAttachmentData'];

function toBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const data = String(reader.result).split(',')[1];
      if (data) resolve(data);
      else reject(new Error('Could not read the file.'));
    };
    reader.onerror = () => reject(new Error('Could not read the file.'));
    reader.readAsDataURL(file);
  });
}

export function Attachments({ record, canEdit }: { record: BuiltinRecord; canEdit: boolean }) {
  const client = useBuiltinClient();
  const noteId = encodeURIComponent(record.id);
  const list = usePoll(() => viaSdk(() => client.call<Attachment[]>({ method: 'GET', path: `/v1/builtin-apps/notes/records/${noteId}/attachments` })), 0);
  const inputId = useId();
  const input = useRef<HTMLInputElement>(null);
  const request = useRef<{ file: File; key: string } | undefined>(undefined);
  const [busy, withBusy] = useBusy();
  const run = useRun();
  return <section aria-label="Note attachments" className="dash-stack">
    <h3>Attachments</h3>
    <Load res={list} what="attachments">{(files) => files.length ? <ul>{files.map((file) => <li key={file.id}>
      <Button variant="ghost" onClick={() => void run(async () => {
        const data = await viaSdk(() => client.call<Data>({ method: 'GET', path: `/v1/builtin-apps/notes/records/${noteId}/attachments/${encodeURIComponent(file.id)}` }));
        const bytes = Uint8Array.from(atob(data.content_b64), (char) => char.charCodeAt(0));
        const url = URL.createObjectURL(new Blob([bytes], { type: 'application/octet-stream' }));
        const link = document.createElement('a');
        link.href = url;
        link.download = data.name;
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }, 'Could not download attachment')}>{file.name}</Button>
    </li>)}</ul> : <p>No attachments yet.</p>}</Load>
    {canEdit && <form className="dash-row" onSubmit={(event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const file = input.current?.files?.[0];
      if (!file?.name) return;
      if (!request.current || request.current.file !== file) request.current = { file, key: uuid4() };
      const { key } = request.current;
      void withBusy(() => run(async () => {
        if (!file.size || file.size > 180 * 1024) throw new Error('Choose a file between 1 byte and 180 KiB.');
        const content_b64 = await toBase64(file);
        await viaSdk(() => client.call<Attachment>({ method: 'POST', path: `/v1/builtin-apps/notes/records/${noteId}/attachments`, body: { name: file.name, content_b64 },
          headers: { 'Idempotency-Key': key } }));
        form.reset();
        request.current = undefined;
        await list.reload();
      }, 'Could not add attachment'));
    }}>
      <label htmlFor={inputId}>File up to 180 KiB</label>
      <input ref={input} id={inputId} type="file" name="file" required disabled={busy} />
      <Button type="submit" busy={busy}>Add attachment</Button>
    </form>}
  </section>;
}
