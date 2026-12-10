// SPDX-License-Identifier: Apache-2.0
import { useLocation, useNavigate } from 'react-router';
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
  const navigate = useNavigate();
  const conversationId = new URLSearchParams(location.search).get('conversation');
  const draft = location.state as { askDraft?: unknown; placeId?: unknown; conversationView?: string } | null;
  const initialPrompt = typeof draft?.askDraft === 'string' ? draft.askDraft : undefined;
  const initialPlaceId = typeof draft?.placeId === 'string' ? draft.placeId : undefined;
  const conversationView = draft?.conversationView ?? location.key;
  const tabsKey = conversationId ? `saved:${conversationView}` : initialPrompt ? location.key : 'legacy';

  function updateConversationAddress(id: string) {
    if (id === conversationId) return;
    const search = new URLSearchParams(location.search);
    search.set('conversation', id);
    // Keep the live transcript mounted. A fresh load still opens the record named in the address.
    void navigate({ search: `?${search}`, hash: location.hash }, { replace: true, state: { conversationView } });
  }

  return <div className="dash-stack">
    <LegacyMark size={40} />
    <PageHeader title="Legacy" />
    <Tabs key={tabsKey} label="Legacy" tabs={[
      { id: 'chat', label: 'Chat', keepMounted: true, content: mock
        ? <Card title="Chat"><p>Connect to a hub to chat with Legacy.</p></Card>
        : conversationId ? <SavedLegacyChat id={conversationId} onSaved={updateConversationAddress} />
          : <LegacyChat initialPrompt={initialPrompt} initialPlaceId={initialPlaceId} /> },
      { id: 'agents', label: 'Agents', content: <LegacyAgents /> },
      { id: 'teams', label: 'Teams', content: <LegacyTeams /> },
      { id: 'runs', label: 'Runs', content: <LegacyRuns /> },
      { id: 'saved', label: 'Saved', content: <LegacySaved /> },
      { id: 'activity', label: 'Activity', content: <LegacyActivity /> },
    ]} />
  </div>;
}
