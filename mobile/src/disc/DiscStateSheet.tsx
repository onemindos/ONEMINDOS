// SPDX-License-Identifier: Apache-2.0
// P1: the state's own sheet, opened by holding the disc while Stopped or Not reachable (section 2.2). It says what is
// true and offers only safe next steps: Stopped points to Resume (which lives in the top bar, #1532, and asks for
// the owner's passkey there, never here); Not reachable offers "Try again". It never stops or resumes anything.
import { Modal, Pressable, View } from 'react-native';
import { useHubData } from '../data';
import { useSession } from '../session';
import { Button, H2, P } from '../ui/bits';
import { radius, space, useTheme } from '../ui/theme';
import type { Disc } from './useDisc';

function host(url: string): string {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

export function DiscStateSheet({ disc, open, onClose }: { disc: Disc; open: boolean; onClose(): void }) {
  const t = useTheme();
  const hub = useHubData();
  const { session } = useSession();
  const active = disc.stops.filter((s) => s.active);
  const stopped = disc.state === 'stopped';
  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={onClose}>
      <Pressable accessibilityLabel="Close" onPress={onClose} style={{ flex: 1, backgroundColor: '#00000066' }} />
      <View testID="disc-state-sheet" style={{ backgroundColor: t.bg, padding: space.lg, gap: space.md, borderTopLeftRadius: radius, borderTopRightRadius: radius }}>
        {stopped ? (
          <>
            <H2>Stopped</H2>
            {active.length > 0 ? active.map((s, i) => (
              <P key={s.id ?? i}>{s.scope?.kind === 'everything' ? 'Everything is stopped.' : `Stopped: ${s.scope?.id ?? s.scope?.kind ?? 'a part of the box'}.`}</P>
            )) : <P>{disc.kill?.on ? 'AI agents are stopped.' : 'A Stop is active.'}</P>}
            {disc.kill?.on && disc.kill.reason ? <P muted>{`Reason: ${disc.kill.reason}`}</P> : null}
            <P muted>Resume is in the top bar. The owner confirms it there.</P>
          </>
        ) : (
          <>
            <H2>Box not reachable</H2>
            <P>{`This phone could not reach ${session ? host(session.connection.hubUrl) : 'the box'}.`}</P>
            {hub.error ? <P muted>{hub.error.message}</P> : null}
            <P muted>{disc.lastSynced ? `Last synced ${disc.lastSynced}. What you see is saved on this phone.` : 'Nothing has been saved from this box yet.'}</P>
            <Button testID="disc-try-again" label="Try again" onPress={() => void hub.reload()} />
          </>
        )}
        <Button label="Close" variant="secondary" onPress={onClose} />
      </View>
    </Modal>
  );
}
