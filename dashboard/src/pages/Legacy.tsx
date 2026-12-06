// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { useLocation } from 'react-router';
import { Card, LegacyMark, PageHeader, Tabs } from '@onemind/ui';
import { LegacyActivity } from './legacy/LegacyActivity';
import { LegacyAgents } from './legacy/LegacyAgents';
import { LegacyChat } from './legacy/LegacyChat';
import { LegacyTeams } from './legacy/LegacyTeams';
import { LegacyRuns } from './legacy/LegacyRuns';
import { LegacySaved } from './legacy/LegacySaved';
import { useSignedIn } from '../session';

export function Legacy() {
  const { mock } = useSignedIn();
  const location = useLocation();
  const draft = location.state as { askDraft?: unknown; placeId?: unknown } | null;
  const initialPrompt = typeof draft?.askDraft === 'string' ? draft.askDraft : undefined;
  const initialPlaceId = typeof draft?.placeId === 'string' ? draft.placeId : undefined;
  const [ask, setAsk] = useState<{ key: string; prompt: string; placeId?: string }>();
  if (initialPrompt && ask?.key !== location.key) {
    setAsk({ key: location.key, prompt: initialPrompt, placeId: initialPlaceId });
  }

  return <div className="dash-stack">
    <LegacyMark size={40} />
    <PageHeader title="Legacy" />
    <Tabs key={ask?.key ?? 'legacy'} label="Legacy" tabs={[
      { id: 'chat', label: 'Chat', keepMounted: true, content: mock
        ? <Card title="Chat"><p>Connect to a hub to chat with Legacy.</p></Card>
        : <LegacyChat initialPrompt={ask?.prompt} initialPlaceId={ask?.placeId} /> },
      { id: 'agents', label: 'Agents', content: <LegacyAgents /> },
      { id: 'teams', label: 'Teams', content: <LegacyTeams /> },
      { id: 'runs', label: 'Runs', content: <LegacyRuns /> },
      { id: 'saved', label: 'Saved', content: <LegacySaved /> },
      { id: 'activity', label: 'Activity', content: <LegacyActivity /> },
    ]} />
  </div>;
}
