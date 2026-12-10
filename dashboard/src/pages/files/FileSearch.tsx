// SPDX-License-Identifier: Apache-2.0
import { useId, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { Button, Card } from '@onemind/ui';
import { useGateway } from '../../lib/gateway';
import { searchHitPath, searchHits } from '../../shell/ask/hubSearch';

export function FileSearch({ token }: { token: string }) {
  const sdk = useGateway(token);
  const id = useId();
  const [query, setQuery] = useState('');
  const [asked, setAsked] = useState('');
  const [hits, setHits] = useState<Awaited<ReturnType<typeof searchHits>>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event: FormEvent) {
    event.preventDefault();
    const text = query.trim();
    if (!text || busy) return;
    setBusy(true);
    setAsked(text);
    setHits(undefined);
    setError('');
    try {
      const result = await searchHits(sdk, text, undefined, 'file,folder');
      setHits(result.filter(hit => hit.provider === 'files'));
    } catch {
      setError('Files search is unavailable. Try again.');
    } finally {
      setBusy(false);
    }
  }

  return <>
    <form role="search" aria-label="Search files" className="dash-search" onSubmit={submit}>
      <label htmlFor={id} className="om-visually-hidden">Search files by name or document text</label>
      <input id={id} className="om-input" type="search" maxLength={200} autoComplete="off"
        placeholder="Search files by name or document text" value={query} onChange={e => setQuery(e.target.value)} />
      <Button type="submit" disabled={busy || !query.trim()}>{busy ? 'Searching…' : 'Search'}</Button>
    </form>
    {busy && <p role="status">Searching files…</p>}
    {error && <p role="alert">{error}</p>}
    {hits?.length === 0 && <p role="status">No files or folders found for “{asked}”.</p>}
    {!!hits?.length && <Card title={`Results for “${asked}”`}>
      {hits.length === 50 && <p>Showing the first 50 matches. Add a word to narrow the results.</p>}
      <ul>{hits.map(hit => {
        const to = searchHitPath(hit.link);
        return <li key={hit.id}>{to ? <Link to={to}>{hit.title}</Link> : hit.title}
          {hit.subtitle && <> · {hit.subtitle}</>}</li>;
      })}</ul>
    </Card>}
  </>;
}
