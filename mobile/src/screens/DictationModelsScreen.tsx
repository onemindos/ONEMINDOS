// SPDX-License-Identifier: Apache-2.0
// Settings → Dictation: pick the speech model, see sizes, read the history kept on the box. Models arrive with the
// speech kit from Market, not with the base image, so a model that is not installed says so and how to get it.
import { useCallback, useEffect, useState } from 'react';
import { useSignedIn } from '../session';
import type { DictationEntry, DictationStatus } from '../api/client';
import { Button, Card, H1, H2, P, Row, Screen } from '../ui/bits';
import { formatAgo } from '../lib/time';

function size(mb: number) {
  return mb >= 1000 ? `${(mb / 1000).toFixed(1)} GB` : `${mb} MB`;
}

export function DictationModelsScreen() {
  const { api, principal } = useSignedIn();
  const [status, setStatus] = useState<DictationStatus>();
  const [history, setHistory] = useState<DictationEntry[]>([]);
  const [problem, setProblem] = useState('');
  const [offered, setOffered] = useState(true);
  const owner = principal?.role === 'owner';

  const load = useCallback(async () => {
    if (!api.dictationStatus) { setOffered(false); return; }
    try {
      setStatus(await api.dictationStatus());
      setHistory(api.dictationHistory ? await api.dictationHistory() : []);
    } catch { setProblem('The box could not be reached.'); }
  }, [api]);
  useEffect(() => { void load(); }, [load]);

  async function choose(id: string) {
    setProblem('');
    try { setStatus(await api.dictationChooseModel!(id)); }
    catch (e) { setProblem(e instanceof Error ? e.message : 'The model could not be chosen.'); }
  }

  return <Screen testID="dictation-models">
    <H1>Dictation</H1>
    {!offered ? <Card><P>This box does not offer dictation yet.</P></Card> : null}
    {status ? <Card><P>{status.message}</P></Card> : null}
    {problem ? <P>{problem}</P> : null}
    {status ? <>
      <H2>Models</H2>
      {/* The box says whether choosing changes anything (model_choice); until it does, offer no choice that fails. */}
      {status.model_choice?.available !== true ? <Card><P>{status.model_choice?.reason ?? 'Choosing a speech model is not available on this box yet.'}</P></Card> : <Card>
        {status.models.map(m => <Row key={m.id} label={m.label}
          value={`${size(m.size_mb)} · ${m.active ? 'in use' : m.installed ? 'installed' : 'not installed'}`} />)}
        {owner ? status.models.filter(m => m.installed && !m.active).map(m =>
          <Button key={m.id} label={`Use ${m.label}`} variant="secondary" onPress={() => void choose(m.id)} />) : null}
        {status.models.some(m => !m.installed)
          ? <P muted small>Models come in the {status.kit} from Market. Install it on your box, then choose a model here.</P> : null}
      </Card>}
      <H2>History</H2>
      <Card>
        {history.length === 0 ? <P>Nothing dictated yet. Each dictation is kept on your box in Notes.</P>
          : history.map(h => <Row key={h.id} label={h.text} value={formatAgo(Math.max(0, Math.round((Date.now() - Date.parse(h.created_at)) / 1000)))} />)}
      </Card>
    </> : null}
  </Screen>;
}
