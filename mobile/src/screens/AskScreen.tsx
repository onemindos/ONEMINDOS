// SPDX-License-Identifier: Apache-2.0
// The Ask tab (G1). Legacy chat with push-to-talk (E5) is the next slice; until it lands this says so plainly
// instead of showing a made-up conversation. Long-pressing the Ask tab lands here with `talk` set: the push-to-talk
// entry, so when speech is wired up it starts from this one place.
import { useRoute, type RouteProp } from '@react-navigation/native';
import type { TabParams } from '../nav';
import { Card, H1, P, Screen } from '../ui/bits';

export function AskScreen() {
  const talk = useRoute<RouteProp<TabParams, 'Ask'>>().params?.talk;
  return (
    <Screen testID="ask">
      <H1>Ask</H1>
      {talk !== undefined && (
        <Card testID="ask-talk">
          <P>Push-to-talk is not set up yet.</P>
          <P muted>It needs Legacy and speech-to-text on your box, and neither is on this box yet. Nothing was recorded.</P>
        </Card>
      )}
      <Card>
        <P>Asking Legacy from the phone is not set up yet.</P>
        <P muted>Until it is, ask on your box's dashboard. Anything that needs a decision still arrives in your Inbox.</P>
      </Card>
    </Screen>
  );
}
