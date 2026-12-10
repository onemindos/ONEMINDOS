// SPDX-License-Identifier: Apache-2.0
import { useLocation } from 'react-router';
import { Card, LegacyMark, PageHeader, Tabs } from '@onemind/ui';
import { LegacyActivity } from './legacy/LegacyActivity';
import { LegacyAgents } from './legacy/LegacyAgents';
import { LegacyChat } from './legacy/LegacyChat';
import { LegacyTeams } from './legacy/LegacyTeams';
import { LegacyRuns } from './legacy/LegacyRuns';
import { LegacySaved, SavedLegacyChat } from './legacy/LegacySaved';
import { useSignedIn } from '../session';

export function Legacy() {
  const { mock } = useSignedIn();
  const location = useLocation();
  const conversationId = new URLSearchParams(location.search).get('conversation');
  const draft = location.state as { askDraft?: unknown; placeId?: unknown } | null;
  const initialPrompt = typeof draft?.askDraft === 'string' ? draft.askDraft : undefined;
  const initialPlaceId = typeof draft?.placeId === 'string' ? draft.placeId : undefined;
  const tabsKey = conversationId ? `saved:${conversationId}` : initialPrompt ? location.key : 'legacy';

  return <div className="dash-stack">
    <LegacyMark size={40} />
    <PageHeader title="Legacy" />
    <Tabs key={tabsKey} label="Legacy" tabs={[
      { id: 'chat', label: 'Chat', keepMounted: true, content: mock
        ? <Card title="Chat"><p>Connect to a hub to chat with Legacy.</p></Card>
        : conversationId ? <SavedLegacyChat id={conversationId} />
          : <LegacyChat initialPrompt={initialPrompt} initialPlaceId={initialPlaceId} /> },
      { id: 'agents', label: 'Agents', content: <LegacyAgents /> },
      { id: 'teams', label: 'Teams', content: <LegacyTeams /> },
      { id: 'runs', label: 'Runs', content: <LegacyRuns /> },
      { id: 'saved', label: 'Saved', content: <LegacySaved /> },
      { id: 'activity', label: 'Activity', content: <LegacyActivity /> },
    ]} />
  </div>;
}
