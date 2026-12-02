// SPDX-License-Identifier: Apache-2.0
export const playbackPath = '/apps/recorder/playback';

export function recordingFilename(value: string | null | undefined) {
  return value && /^recording-[a-f0-9-]{36}\.(?:m4a|webm|ogg|wav|mp4)$/.test(value) ? value : undefined;
}

export function recordingPlaybackHref(filename: string) {
  return playbackPath + '?' + new URLSearchParams({ file: filename });
}

/** Link only the trailing attachment marker emitted by the Recorder gateway. */
export function recordingNoteAttachment(body: string) {
  const marker = /\[Play recording\]\(\/apps\/recorder\?file=([^()\r\n]+)\)$/.exec(body);
  const filename = recordingFilename(marker?.[1]);
  if (marker && filename) return { text: body.slice(0, marker.index), href: recordingPlaybackHref(filename) };
}
