// SPDX-License-Identifier: Apache-2.0
import { useImperativeHandle, useRef, useState, type RefObject } from 'react';
import { uuid4, type components } from '@onemind/sdk';
import { Button, useToast } from '@onemind/ui';
import { viaSdk } from '../../lib/gateway';
import { usePoll } from '../../lib/hooks';
import { Load, useBusy, useRun } from '../../pages/parts';
import { MAX_FILES, pictureType, prepare, whyNot, type Prepared } from './attachFile';
import { useBuiltinClient, type BuiltinRecord } from '../registry';

type Attachment = components['schemas']['NoteAttachment'];
type Data = components['schemas']['NoteAttachmentData'];

/** Lets the note hand over files that were pasted into it or dropped on it. */
export interface FileDoor { add: (files: File[]) => void }

function toBase64(file: Blob): Promise<string> {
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

/** Hand the browser a file to save. */
export function download(name: string, content: BlobPart, type = 'application/octet-stream') {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Picture({ load, type }: { load: () => Promise<Data>; type: string }) {
  const res = usePoll(load, 0);
  // The name stands below and says what it is, also when the picture cannot be read.
  return res.data ? <img className="notes-file-picture" src={`data:${type};base64,${res.data.content_b64}`} alt="" /> : null;
}

export function Attachments({ record, canEdit, door }: { record: BuiltinRecord; canEdit: boolean; door?: RefObject<FileDoor | null> }) {
  const client = useBuiltinClient();
  const noteId = encodeURIComponent(record.id);
  const list = usePoll(() => viaSdk(() => client.call<Attachment[]>({ method: 'GET', path: `/v1/builtin-apps/notes/records/${noteId}/attachments` })), 0);
  const read = (file: Attachment) => viaSdk(() => client.call<Data>({ method: 'GET', path: `/v1/builtin-apps/notes/records/${noteId}/attachments/${encodeURIComponent(file.id)}` }));
  const input = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const request = useRef<{ file: string; key: string; ready: Prepared } | undefined>(undefined);
  const [notes, setNotes] = useState<Record<string, string>>({}); // What was done to a file, by its id.
  const [busy, withBusy] = useBusy();
  const run = useRun();
  const addOne = async (file: File) => {
    try {
      // The same file again after a failure is the same request, so it is never added twice.
      const same = JSON.stringify([file.name, file.size, file.lastModified]);
      if (request.current?.file !== same) request.current = { file: same, key: uuid4(), ready: await prepare(file) };
      const { key, ready } = request.current;
      const content_b64 = await toBase64(ready.content);
      const added = await viaSdk(() => client.call<Attachment>({ method: 'POST', path: `/v1/builtin-apps/notes/records/${noteId}/attachments`, body: { name: ready.name, content_b64 }, headers: { 'Idempotency-Key': key } }));
      request.current = undefined;
      if (ready.note) setNotes((now) => ({ ...now, [added.id]: ready.note! }));
    } catch (e) {
      toast.show({ tone: 'bad', title: `Could not add ${file.name || 'the file'}`, body: whyNot(e) });
    }
  };
  // One after the other, also when more are pasted while the first is on its way.
  const line = useRef(Promise.resolve());
  const add = (files: File[]) => {
    line.current = line.current.then(() => withBusy(async () => {
      for (const file of files) await addOne(file);
      await list.reload();
    }));
  };
  useImperativeHandle(door, () => ({ add }));
  return <section aria-label="Note attachments" className="notes-files">
    <Load res={list} what="attachments">{(files) => <>
      {files.length > 0 && <ul>{files.map((file) => {
        const type = pictureType(file.name);
        return <li key={file.id}>
          <button type="button" className="notes-file" title={`Download ${file.name}`} onClick={() => void run(async () => {
            const data = await read(file);
            download(data.name, Uint8Array.from(atob(data.content_b64), (char) => char.charCodeAt(0)));
          }, 'Could not download attachment')}>
            {type && <Picture load={() => read(file)} type={type} />}
            <span className="notes-file-name">{file.name}</span>
            <span className="om-hint">{Math.max(1, Math.round(file.size / 1024))} KiB</span>
          </button>
          {notes[file.id] && <p className="om-hint notes-file-note" role="status">{notes[file.id]}</p>}
        </li>;
      })}</ul>}
      {canEdit && <div className="notes-bar">
        <Button size="sm" icon="plus" busy={busy} disabled={files.length >= MAX_FILES} onClick={() => input.current?.click()}>Add a file</Button>
        <span className="om-hint">{files.length >= MAX_FILES ? `This note has ${MAX_FILES} files, the most it can hold.` : `Choose, paste or drop. Up to 180 KiB each, ${MAX_FILES} files at most; bigger pictures are made smaller.`}</span>
        <input ref={input} className="om-visually-hidden" type="file" tabIndex={-1} multiple aria-label="Files to add" onChange={(e) => {
          const files = [...(e.target.files ?? [])];
          e.target.value = '';
          if (files.length) add(files);
        }} />
      </div>}
    </>}</Load>
  </section>;
}
