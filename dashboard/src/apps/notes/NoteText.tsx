// SPDX-License-Identifier: Apache-2.0
import { recordingNoteAttachment } from '../recorder/attachment';
import { NoteMarkdown } from './Markdown';

export function NoteText({ body, tags, onTick }: { body: string; tags?: string[]; onTick?: (line: number) => void }) {
  // A Recorder note ends with the gateway's attachment marker. Markdown would turn it into an in-app
  // link; playback needs a freshly loaded document, so it is drawn as the same full-document link
  // the plain record body uses.
  const audio = tags?.includes('recording') ? recordingNoteAttachment(body) : undefined;
  if (!audio) return <NoteMarkdown source={body} onTick={onTick} />;
  return <>
    <NoteMarkdown source={audio.text} onTick={onTick} />
    <p><a href={audio.href} target="_self">Play recording</a></p>
  </>;
}
