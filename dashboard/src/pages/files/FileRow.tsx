// SPDX-License-Identifier: Apache-2.0
import { File, Folder, Image, type LucideIcon } from 'lucide-react';
import { Icon } from '@onemind/ui';
import type { Entry, FileRoot, FilesApi } from '../../files/api';
import { FileThumbnail } from './FileViewer';

const calendar = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
const clock = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });

export function fileDay(iso: string, now: number): 'Today' | 'Yesterday' | 'Earlier' {
  const date = new Date(iso);
  const start = new Date(now);
  start.setHours(0, 0, 0, 0);
  const next = new Date(start);
  next.setDate(next.getDate() + 1);
  if (date >= start && date < next) return 'Today';
  const yesterday = new Date(start);
  yesterday.setDate(yesterday.getDate() - 1);
  return date >= yesterday && date < start ? 'Yesterday' : 'Earlier';
}

export function fileWhen(iso: string, now: number) {
  const date = new Date(iso);
  if (!Number.isFinite(date.getTime())) return '—';
  const day = fileDay(iso, now);
  return day === 'Earlier' ? calendar.format(date) : `${day}, ${clock.format(date)}`;
}

export const spaceLabel = (space: FileRoot) => space.kind === 'home' ? 'My files' : space.name;

type FileIdentity = Pick<Entry, 'name' | 'type'>;
export function entryKind(entry: FileIdentity) {
  if (entry.type === 'dir') return 'Folder';
  return /\.([^.]+)$/.exec(entry.name)?.[1]?.toUpperCase() ?? 'File';
}

export function EntryName({ name }: { name: string }) {
  const dot = name.lastIndexOf('.');
  const split = dot > 0 ? Math.max(dot, name.length - 14) : Math.max(0, name.length - 5);
  return <span className="files-entry-name" title={name}><span className="files-entry-stem">{name.slice(0, split)}</span>
    <span className="files-entry-ending">{name.slice(split)}</span></span>;
}

export function EntryArt({ entry, thumbnail }: { entry: FileIdentity; thumbnail?: { api: FilesApi; root: string; entry: Entry; native: boolean } }) {
  const kind = entryKind(entry);
  // Discovery results have names and kinds but no MIME, so the file sign uses the name in every view.
  const photo = /^(PNG|JPE?G|GIF|WEBP|AVIF|HEIC|HEIF|TIFF?|BMP|ICO|SVG)$/.test(kind);
  const glyph = /^(MP3|WAV|FLAC|OGG|M4A|AAC)$/.test(kind) ? 'sound'
    : /^(WEBM|MP4|MOV|M4V|MKV)$/.test(kind) ? 'monitor'
    : /^(PDF|TXT|TEXT|MD|MARKDOWN|LOG|CSV|TSV|JSON|XML|YAML|YML|HTML?|XHTML|CSS)$/.test(kind) ? 'text' : undefined;
  const Sign: LucideIcon = entry.type === 'dir' ? Folder : photo ? Image : File;
  return <span className="files-art" data-kind={glyph ?? (entry.type === 'dir' ? 'folder' : 'file')} aria-hidden="true">
    {glyph ? <Icon name={glyph} size={18} /> : <Sign size={18} />}
    {entry.type !== 'dir' && <small>{kind}</small>}
    {thumbnail && <FileThumbnail key={`${thumbnail.entry.path}:${thumbnail.entry.mtime}`} {...thumbnail} />}
  </span>;
}
