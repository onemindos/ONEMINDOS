// SPDX-License-Identifier: Apache-2.0
// The Ask tab (G1). Legacy chat with push-to-talk (E5) is the next slice; until it lands this says so plainly
// instead of showing a made-up conversation.
import { useNavigation } from '@react-navigation/native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Button, Card, H1, P, Screen } from '../ui/bits';

export function AskScreen() {
  const nav = useNavigation();
  return (
    <SafeAreaView edges={['top']} style={{ flex: 1 }}>
      <Screen testID="ask">
        <H1>Ask</H1>
        <Button testID="open-brief" label="Your brief and moments" variant="secondary" onPress={() => nav.navigate('Brief')} />
        <Card>
          <P>Asking Legacy from the phone is not set up yet.</P>
          <P muted>Until it is, ask on your box's dashboard. Anything that needs a decision still arrives under Needs you.</P>
        </Card>
      </Screen>
    </SafeAreaView>
  );
}
