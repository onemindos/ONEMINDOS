// SPDX-License-Identifier: Apache-2.0
// G4: "Add to home screen" for a Space or an installed app (Android pinned icons), and, for a Space, "Show on the
// Space widget". Hidden where the phone's launcher cannot pin (iPhone, some launchers): no dead buttons.
import { useState } from 'react';
import { View } from 'react-native';
import { useHubData } from '../data';
import { appPageLink, canPinIcons, pinToHome, saveSpacePanel, spaceLink } from '../lib/homeScreen';
import { Button, Notice } from '../ui/bits';

export function HomeScreenActions({ kind, id, name, panelLine }: { kind: 'space' | 'app'; id: string; name: string; panelLine?: string }) {
  const [note, setNote] = useState<{ text: string; tone: 'ok' | 'warn' }>();
  const { pendingCount, actions } = useHubData();
  if (!canPinIcons()) return null;
  const pin = () => {
    const ok = pinToHome(`${kind}:${id}`, name, kind === 'space' ? spaceLink(id) : appPageLink(id));
    setNote(ok ? { text: 'Your launcher will ask where to put the icon.', tone: 'ok' } : { text: 'This launcher would not add the icon.', tone: 'warn' });
  };
  const widget = () => {
    // Only words already on screen: the panel's name, and the waiting count when the panel is Approvals.
    const lines = [panelLine ?? 'Open the Space', ...(panelLine === 'Approvals' && actions !== undefined ? [`${pendingCount} awaiting a decision`] : [])];
    saveSpacePanel(name, lines);
    setNote({ text: 'The Space widget now shows this Space. Add the widget from your home screen if you have not.', tone: 'ok' });
  };
  return (
    <View style={{ gap: 6 }}>
      <Button testID="pin-home" label="Add to home screen" variant="secondary" onPress={pin} />
      {kind === 'space' && <Button testID="pin-widget" label="Show on the Space widget" variant="secondary" onPress={widget} />}
      {note && <Notice tone={note.tone} text={note.text} />}
    </View>
  );
}
