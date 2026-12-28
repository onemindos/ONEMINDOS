// SPDX-License-Identifier: Apache-2.0
import { useCallback, useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Button } from '@onemind/ui';
import { ApiError } from '../../api/types';
import { Markdown } from '../../apps/notes/Markdown';
import { MediaFacts, useMediaDetails } from '../../apps/photos/media';
import { human, type Entry, type FilesApi, type Preview } from '../../files/api';

const sourceFormat = (name: string, mime: string) => /\.(?:svg|html?|xhtml)$/i.test(name)
  || /^(?:image\/svg\+xml|text\/html|application\/xhtml\+xml)$/i.test(mime);

const previewThumbnailSize = 2048;
const thumbnailLimit = 2 * 1024 * 1024;

export async function thumbnailData(api: Pick<FilesApi, 'thumbnail'>, root: string, path: string, size: number) {
  const blob = await api.thumbnail(root, path, size);
  const limit = size === previewThumbnailSize ? 2 * thumbnailLimit : thumbnailLimit;
  if (blob.type !== 'image/jpeg' || blob.size > limit) throw new Error('The thumbnail could not be displayed.');
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => typeof reader.result === 'string' ? resolve(reader.result) : reject(new Error('The thumbnail could not be read.'));
    reader.onerror = () => reject(new Error('The thumbnail could not be read.'));
    reader.readAsDataURL(blob);
  });
}

function pictureCandidate(entry: Entry) {
  if (entry.type !== 'file' || sourceFormat(entry.name, entry.mime ?? '')) return false;
  return entry.mime?.startsWith('image/') || /\.(?:png|jpe?g|gif|webp|avif|heic|heif|tiff?|bmp)$/i.test(entry.name);
}

export function FileThumbnail({ api, root, entry, native }: { api: FilesApi; root: string; entry: Entry; native: boolean }) {
  const box = useRef<HTMLSpanElement>(null);
  const [visible, setVisible] = useState(false);
  const [data, setData] = useState<string>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    if (!pictureCandidate(entry) || !box.current) return;
    if (typeof IntersectionObserver === 'undefined') { setVisible(true); return; }
    const observer = new IntersectionObserver(([notice]) => {
      if (notice?.isIntersecting) { setVisible(true); observer.disconnect(); }
    });
    observer.observe(box.current);
    return () => observer.disconnect();
  }, [entry]);
  useEffect(() => {
    if (!visible || native) return;
    let alive = true;
    void thumbnailData(api, root, entry.path, 128).then(value => { if (alive) setData(value); }, () => undefined);
    return () => { alive = false; };
  }, [api, root, entry.path, visible, native]);
  if (!pictureCandidate(entry)) return null;
  const src = visible && !failed && (native ? api.thumbnailUrl(root, entry.path, 128) : data);
  return <span ref={box} className="files-thumbnail" aria-hidden="true">
    {src && <img alt="" src={src} loading="lazy" onError={() => setFailed(true)} />}
  </span>;
}

function previewIssue(error: unknown) {
  if (error instanceof ApiError) {
    if (error.status === 404) return 'This file is gone. Go back to the folder to refresh it.';
    if (error.status === 403) return 'You do not have access to this file. Go back to the folder.';
    if (error.status === 0 || error.status >= 500) return 'The hub is away. Try again when it is connected.';
  }
  return 'Could not read the preview. Try again from the folder.';
}

const scales = [50, 75, 100, 125, 150, 200, 300] as const;

export function FileViewer({ api, root, entry, full, native, previous, next, position, total, close, download, openWith }: {
  api: FilesApi; root: string; entry: Entry; full: boolean; native: boolean;
  previous?: () => void; next?: () => void; position: number; total: number; close: () => void;
  download?: ReactNode; openWith?: ReactNode;
}) {
  const panel = useRef<HTMLElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [preview, setPreview] = useState<Preview>();
  const [error, setError] = useState('');
  const [thumbnail, setThumbnail] = useState<string>();
  const [imageFailed, setImageFailed] = useState(false);
  const [thumbFailed, setThumbFailed] = useState(false);
  const [nativeThumbnailSize, setNativeThumbnailSize] = useState(previewThumbnailSize);
  const [unplayable, setUnplayable] = useState(false);
  const [wrap, setWrap] = useState(false);
  const [source, setSource] = useState(false);
  const [scale, setScale] = useState(0);
  const inert = !!preview && sourceFormat(entry.name, preview.mime);
  const image = !!preview && preview.kind === 'image' && !inert;
  const playback = !!preview && (preview.kind === 'audio' || preview.kind === 'video') && !inert;
  const markdown = /\.(?:md|markdown)$/i.test(entry.name) && !inert && !!preview?.text;
  const useThumbnail = image && (!native || !preview.inline_safe || imageFailed);
  const loadDetails = useCallback(() => api.details(root, entry.path), [api, root, entry.path]);
  const media = useMediaDetails(loadDetails, image || preview?.kind === 'video');
  useEffect(() => {
    const frame = panel.current?.closest('.files-frame');
    const covered = Array.from(frame?.querySelectorAll<HTMLElement>(':scope > :not(.files-overlay)') ?? []);
    for (const node of covered) node.inert = true;
    closeButton.current?.focus();
    return () => { for (const node of covered) node.inert = false; };
  }, []);
  useEffect(() => {
    const stop = new AbortController();
    void api.preview(root, entry.path).then(async details => {
      if (stop.signal.aborted) return;
      if (sourceFormat(entry.name, details.mime) && !details.text && details.size > 0) {
        details = { ...details, text: await api.source(root, entry.path, details.size, stop.signal) };
      }
      if (!stop.signal.aborted) setPreview(details);
    }).catch(reason => { if (!stop.signal.aborted) setError(previewIssue(reason)); });
    return () => stop.abort();
  }, [api, root, entry.path, entry.name]);
  useEffect(() => {
    if (!useThumbnail || (native && !thumbFailed)) return;
    let alive = true;
    const read = async () => {
      if (native && thumbFailed) return thumbnailData(api, root, entry.path, 1024);
      try { return await thumbnailData(api, root, entry.path, previewThumbnailSize); }
      catch (error) {
        if (error instanceof ApiError && error.status === 422) return thumbnailData(api, root, entry.path, 1024);
        throw error;
      }
    };
    void read().then(value => { if (alive) setThumbnail(value); }, () => {
      if (alive) setThumbnail('');
    });
    return () => { alive = false; };
  }, [api, root, entry.path, useThumbnail, native, thumbFailed]);
  const zoom = (delta: number) => setScale(current => {
    const at = current === 0 ? scales.indexOf(100) : scales.indexOf(current as typeof scales[number]);
    return scales[Math.max(0, Math.min(scales.length - 1, at + delta))] ?? 100;
  });
  const key = (event: KeyboardEvent<HTMLElement>) => {
    if (event.key === 'Tab') {
      const controls = Array.from(panel.current?.querySelectorAll<HTMLElement>('button:not(:disabled), a[href], audio, video, [tabindex="0"]') ?? []);
      const edge = event.shiftKey ? controls[0] : controls.at(-1);
      if (edge === document.activeElement) {
        event.preventDefault(); (event.shiftKey ? controls.at(-1) : controls[0])?.focus();
      }
      return;
    }
    const playbackControl = event.target instanceof Element && !!event.target.closest('audio, video');
    const control = event.target instanceof Element && !!event.target.closest('button, a, audio, video');
    if (event.key === 'Escape' || (event.key === ' ' && !control)) close();
    else if (playbackControl) return;
    else if (event.key === 'ArrowLeft') previous?.();
    else if (event.key === 'ArrowRight') next?.();
    else if (image && (event.key === '+' || event.key === '=')) zoom(1);
    else if (image && event.key === '-') zoom(-1);
    else if (image && event.key === '0') setScale(0);
    else return;
    event.preventDefault(); event.stopPropagation();
  };
  const src = api.downloadUrl(root, entry.path, true);
  const picture = useThumbnail ? thumbnail || (native && !thumbFailed ? api.thumbnailUrl(root, entry.path, nativeThumbnailSize) : undefined) : src;
  return <div className={`files-viewer-layer${full ? ' files-viewer-full' : ''}`} onClick={event => {
    if (!full && event.target === event.currentTarget) close();
  }}>
    <article ref={panel} className="files-viewer" role="dialog" aria-modal="true" aria-label={`Preview: ${entry.name}`} onKeyDown={key}>
      <header className="files-viewer-toolbar">
        <Button ref={closeButton} size="sm" variant="ghost" onClick={close}>Close preview</Button>
        <strong title={entry.name}>{entry.name}</strong>
        {total > 0 && <span>{position} of {total}</span>}
        <button type="button" className="files-icon-button" disabled={!previous} aria-label="Previous file" onClick={previous}>‹</button>
        <button type="button" className="files-icon-button" disabled={!next} aria-label="Next file" onClick={next}>›</button>
        {download}{openWith}
      </header>
      {image && <div className="files-viewer-tools">
        <Button size="sm" variant="ghost" aria-label="Zoom out" onClick={() => zoom(-1)}>−</Button>
        <Button size="sm" variant="ghost" onClick={() => setScale(0)} aria-pressed={scale === 0}>Fit</Button>
        <Button size="sm" variant="ghost" onClick={() => setScale(100)} aria-pressed={scale === 100}>{scale && scale !== 100 ? `${scale}% · Actual size` : 'Actual size'}</Button>
        <Button size="sm" variant="ghost" aria-label="Zoom in" onClick={() => zoom(1)}>+</Button>
      </div>}
      <div className="files-viewer-body">
        {error ? <p role="status">{error}</p> : !preview ? <p role="status">Loading preview…</p> : <>
          {preview.size === 0 ? <p>This file is empty.</p>
            : image ? <>
              {picture ? <div className={`files-picture files-picture-${scale}`} tabIndex={0} aria-label="Picture">
                <img src={picture} alt={entry.name} onError={() => {
                  if (!useThumbnail) setImageFailed(true);
                  else if (native && !thumbFailed && nativeThumbnailSize === previewThumbnailSize) setNativeThumbnailSize(1024);
                  else if (native && !thumbFailed) setThumbFailed(true);
                  else setThumbnail('');
                }} />
              </div> : thumbnail === '' ? <p>OneMind cannot show this picture. Download it to open it.</p> : <p role="status">Loading a smaller copy…</p>}
              {useThumbnail && picture && <p className="om-hint">A smaller copy. The original is {human(preview.size)}.</p>}
            </> : playback ? <>
              {!native ? <p>Sign in with your name and password to play this here.</p>
                : (unplayable || !preview.inline_safe) ? <p>This browser cannot play this file.</p>
                : preview.kind === 'audio'
                  ? <audio aria-label={entry.name} src={src} controls preload="metadata" onError={() => setUnplayable(true)} />
                  : <video aria-label={entry.name} src={src} controls playsInline preload="metadata" onError={() => setUnplayable(true)} />}
            </> : preview.text ? <>
              <div className="files-viewer-tools">
                {markdown && <Button size="sm" variant="ghost" onClick={() => setSource(!source)}>{source ? 'Show Markdown' : 'Show source'}</Button>}
                {(!markdown || source) && <Button size="sm" variant="ghost" onClick={() => setWrap(!wrap)} aria-pressed={wrap}>Wrap long lines</Button>}
              </div>
              {markdown && !source ? <Markdown source={preview.text.excerpt} />
                : <pre className={wrap ? 'files-source-wrap' : undefined} tabIndex={0} aria-label="File source">{preview.text.excerpt}</pre>}
              {preview.text.truncated && <p className="om-hint">Only the start of the file is shown.</p>}
            </> : <p>{preview.kind === 'pdf' ? 'OneMind cannot show this file yet.' : 'OneMind cannot show this kind of file.'}</p>}
          <dl className="om-facts"><div><dt>Type</dt><dd>{preview.mime}</dd></div><div><dt>Size</dt><dd>{human(preview.size)}</dd></div>
            {preview.image && !inert && <div><dt>Dimensions</dt><dd>{preview.image.width} × {preview.image.height}</dd></div>}</dl>
          {(image || preview.kind === 'video') && <MediaFacts details={media.details} failed={media.failed} />}
        </>}
      </div>
    </article>
  </div>;
}
