// SPDX-License-Identifier: Apache-2.0
// The OneMind rail (ONEMIND-EXPERIENCE §2.8): at most five moments the box chose by its written rules and the
// mode. A card only opens things; holding it (or the screen-reader actions) explains it and mutes it. Nothing
// here can approve, deny or stop.
import type { Moment, MomentList, OneMind } from '@onemind/sdk';
import { Alert, Pressable, Text, View, type AccessibilityActionEvent } from 'react-native';
import { useLoad } from '../lib/useLoad';
import { Badge, Button, Card, H2, Loading, P } from '../ui/bits';
import { font, touchTarget, useTheme } from '../ui/theme';
import { heldNote, MOMENT_TONE, MOMENT_WORD, phoneTarget, RAIL_MAX, type PhoneTarget } from '../brief/model';

export type MomentsClient = { me: Pick<OneMind['me'], 'moments'> };
type Scope = 'this' | 'kind' | 'app';

const ACTIONS = [
  { name: 'why', label: 'Why am I seeing this?' },
  { name: 'this', label: 'Hide this card' },
  { name: 'kind', label: 'Fewer like this' },
  { name: 'app', label: 'Not from this app' },
] as const;

function MomentCard({ moment, onOpen, onMute }: { moment: Moment; onOpen(to: PhoneTarget): void; onMute(scope: Scope): void }) {
  const t = useTheme();
  const [open, extra] = moment.actions;
  const openTo = phoneTarget(open?.href);
  const extraTo = phoneTarget(extra?.href);
  const explain = () => Alert.alert(moment.title, moment.why, [
    { text: 'Fewer like this', onPress: () => onMute('kind') },
    { text: `Not from ${moment.app}`, onPress: () => onMute('app'), style: 'destructive' },
    { text: 'Hide this card', onPress: () => onMute('this') },
    { text: 'Keep', style: 'cancel' },
  ]);
  const onAction = (e: AccessibilityActionEvent) => {
    const name = e.nativeEvent.actionName;
    if (name === 'why') explain();
    else if (name === 'this' || name === 'kind' || name === 'app') onMute(name);
  };
  return (
    <Pressable testID={`moment-${moment.id}`} accessibilityRole={openTo ? 'link' : 'text'}
      accessibilityLabel={`${MOMENT_WORD[moment.class]}. ${moment.title}. ${moment.line}`}
      accessibilityHint="Hold for why it is here and to see fewer like it"
      accessibilityActions={ACTIONS.map((a) => ({ name: a.name, label: a.label }))} onAccessibilityAction={onAction}
      onPress={openTo ? () => onOpen(openTo) : undefined} onLongPress={explain} delayLongPress={400}
      style={{ minHeight: touchTarget, gap: 4, paddingVertical: 6 }}>
      <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}>
        <Badge label={MOMENT_WORD[moment.class]} tone={MOMENT_TONE[moment.class]} />
        <Text style={{ color: t.text, fontWeight: font.semibold, flexShrink: 1 }}>{moment.title}</Text>
      </View>
      {moment.line ? <P muted small>{moment.line}</P> : null}
      {extra && extraTo && <Button label={extra.label} variant="secondary" onPress={() => onOpen(extraTo)} />}
    </Pressable>
  );
}

export function MomentsRail({ client, onOpen }: { client: MomentsClient; onOpen(to: PhoneTarget): void }) {
  const rail = useLoad<MomentList>(() => client.me.moments.list(), [client]);
  const mute = async (id: string, scope: Scope) => {
    try {
      await client.me.moments.dismiss(id, scope);
    } finally {
      await rail.reload();
    }
  };
  const list = rail.data;
  const note = list ? heldNote(list) : null;
  return (
    <Card testID="moments">
      <H2>From your apps</H2>
      {!list && rail.loading && <Loading what="moments" />}
      {!list && !rail.loading && <>
        <P>Could not read moments from the box.</P>
        <Button label="Try again" variant="secondary" onPress={() => void rail.reload()} />
      </>}
      {/* The box says whether anything offers moments at all; an empty rail on such a box is not "nothing right now". */}
      {list && list.available === false && <P muted>{list.reason ?? 'Moments are not available on this box yet.'}</P>}
      {list && list.available !== false && list.moments.length === 0 && <P muted>Nothing from your apps right now.</P>}
      {list?.moments.slice(0, RAIL_MAX).map((m) => (
        <MomentCard key={m.id} moment={m} onOpen={onOpen} onMute={(scope) => void mute(m.id, scope)} />
      ))}
      {note && <P muted small>{note}</P>}
    </Card>
  );
}
