// SPDX-License-Identifier: Apache-2.0
// "Your brief": the rule-made brief from the box, then the OneMind rail of moments. The OneMind sheet (G1l,
// after #1531) shows the same two components; until it lands, the Ask tab and the brief notification open this.
import { useNavigation } from '@react-navigation/native';
import { useEffect, useState } from 'react';
import { Switch, Text, View } from 'react-native';
import { sdkOf } from '../api/client';
import { BriefView } from '../brief/BriefView';
import type { PhoneTarget } from '../brief/model';
import { briefNotificationsOn, setBriefNotifications } from '../brief/schedule';
import { useNow } from '../data';
import { MomentsRail } from '../moments/MomentsRail';
import { useSignedIn } from '../session';
import { Card, H1, P, Screen } from '../ui/bits';
import { touchTarget, useTheme } from '../ui/theme';

function BriefNotificationSwitch() {
  const t = useTheme();
  const [on, setOn] = useState<boolean>();
  const [scheduled, setScheduled] = useState(true);
  useEffect(() => void briefNotificationsOn().then(setOn), []);
  if (on === undefined) return null;
  const change = (next: boolean) => {
    setOn(next);
    void setBriefNotifications(next).then(setScheduled);
  };
  return (
    <Card testID="brief-schedule">
      <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', minHeight: touchTarget }}>
        <Text style={{ color: t.text, flexShrink: 1 }}>Morning and evening brief (7:30 and 18:30)</Text>
        <Switch testID="brief-schedule-switch" value={on} onValueChange={change} accessibilityLabel="Morning and evening brief notifications" />
      </View>
      {on && !scheduled && <P muted small>Notifications are off for OneMind on this phone. Allow them in Settings to get the brief.</P>}
      <P muted small>The lock screen shows only that your brief is ready.</P>
    </Card>
  );
}

export function BriefScreen() {
  const nav = useNavigation();
  const { api } = useSignedIn();
  const now = useNow(30_000);
  const client = sdkOf(api);
  const open = (to: PhoneTarget) => {
    if (to.name === 'Tabs') nav.navigate('Tabs', to.params);
    else if (to.name === 'BuiltinApp') nav.navigate('BuiltinApp', to.params);
    else if (to.name === 'Inbox') nav.navigate('Tabs', { screen: 'Inbox' });
    else nav.navigate(to.name);
  };
  return (
    <Screen testID="brief-screen">
      <H1>Your brief</H1>
      {client
        ? <>
          <BriefView client={client} now={now} onOpen={open} />
          <MomentsRail client={client} onOpen={open} />
        </>
        : <Card><P>Connect to your box to read your brief.</P></Card>}
      <BriefNotificationSwitch />
    </Screen>
  );
}
