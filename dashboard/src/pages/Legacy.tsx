// SPDX-License-Identifier: Apache-2.0
import screen from '../screens/legacy/screen';
import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import type { components } from '@onemind/sdk';
import { Card, LegacyMark, PageHeader, StatusPill, Tabs } from '@onemind/ui';
import { useGateway, viaSdk } from '../lib/gateway';
import { usePoll } from '../lib/hooks';
import { LegacyActivity } from './legacy/LegacyActivity';
import { LegacyAgentRoster, LegacyAgents } from './legacy/LegacyAgents';
import { LegacyChat } from './legacy/LegacyChat';
import { LegacyTeams } from './legacy/LegacyTeams';
import { LegacyRuns } from './legacy/LegacyRuns';
import { LegacySaved, SavedLegacyChat } from './legacy/LegacySaved';
import { useSignedIn } from '../session';

function ChatContext({ onOpenAgents }: { onOpenAgents: () => void }) {
  const client = useGateway(useSignedIn().token);
  const provider = usePoll(() => viaSdk(() => client.call<components['schemas']['AIView']>({ method: 'GET', path: '/v1/ai' })), 15_000);
  const chat = provider.error ? undefined : provider.data?.chat;
  return <aside className="dash-stack om-legacy-context" aria-label="Chat context">
    <Card title="Model provider">
      {chat ? <>
        <StatusPill tone={chat.state === 'ready' || chat.state === 'on_box' ? 'info' : 'neutral'}
          label={chat.state === 'ready' ? 'Remote provider' : chat.state === 'on_box' ? 'On-box model' : 'Chat is off'} />
        <p>{chat.message}</p>
      </> : <p role="status">{provider.error ? 'Model provider is unavailable.' : 'Reading model status…'}</p>}
    </Card>
    <LegacyAgentRoster client={client} onOpen={onOpenAgents} />
  </aside>;
}

export function Legacy() {
  const { mock, principal } = useSignedIn();
  const location = useLocation();
  const navigate = useNavigate();
  const conversationId = new URLSearchParams(location.search).get('conversation');
  const draft = location.state as { askDraft?: unknown; placeId?: unknown; conversationView?: string } | null;
  const initialPrompt = typeof draft?.askDraft === 'string' ? draft.askDraft : undefined;
  const initialPlaceId = typeof draft?.placeId === 'string' ? draft.placeId : undefined;
  const [ask, setAsk] = useState<{ key: string; prompt: string; placeId?: string }>();
  const workspace = useRef<HTMLDivElement>(null);
  const focusAgents = useRef(false);
  if (initialPrompt && ask?.key !== location.key) {
    setAsk({ key: location.key, prompt: initialPrompt, placeId: initialPlaceId });
  }
  const conversationView = draft?.conversationView ?? location.key;
  const tabsKey = conversationId ? `saved:${conversationView}` : ask?.key ?? 'legacy';
  const [selection, setSelection] = useState({ view: tabsKey, tab: 'chat' });
  if (selection.view !== tabsKey) setSelection({ view: tabsKey, tab: 'chat' });
  const tab = selection.tab;
  const setTab = (tab: string) => setSelection({ view: tabsKey, tab });

  function updateConversationAddress(id: string) {
    if (id === conversationId) return;
    const search = new URLSearchParams(location.search);
    search.set('conversation', id);
    // Keep the live transcript mounted. A fresh load still opens the record named in the address.
    void navigate({ search: `?${search}`, hash: location.hash }, { replace: true, state: { conversationView } });
  }
  useEffect(() => {
    if (tab === 'agents' && focusAgents.current) {
      focusAgents.current = false;
      workspace.current?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')?.focus();
    }
  }, [tab]);
  const openAgents = () => { focusAgents.current = true; setTab('agents'); };

  return <div ref={workspace} className="dash-stack om-legacy-workspace">
    <LegacyMark size={40} />
    <PageHeader title={screen.title} />
    <Tabs key={tabsKey} label="Legacy" selected={tab} onChange={setTab} tabs={[
      { id: 'chat', label: 'Chat', keepMounted: true, content: mock
        ? <Card title="Chat"><p>Connect to a hub to chat with Legacy.</p></Card>
        : <div className="om-legacy-chat-layout">
          {conversationId ? <SavedLegacyChat id={conversationId} onSaved={updateConversationAddress} />
            : <LegacyChat initialPrompt={ask?.prompt} initialPlaceId={ask?.placeId} />}
          {principal?.role === 'owner' && tab === 'chat' && <ChatContext onOpenAgents={openAgents} />}
        </div> },
      { id: 'agents', label: 'Agents', content: <LegacyAgents /> },
      { id: 'teams', label: 'Teams', content: <LegacyTeams /> },
      { id: 'runs', label: 'Runs', content: <LegacyRuns /> },
      { id: 'saved', label: 'Saved', content: <LegacySaved /> },
      { id: 'activity', label: 'Activity', content: <LegacyActivity /> },
    ]} />
  </div>;
}
