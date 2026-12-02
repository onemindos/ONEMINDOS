// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { TextInput, View } from 'react-native';
import { useSignedIn } from '../../session';
import { Button, Card, P } from '../../ui/bits';

export function CalculatorApp() {
  const { api } = useSignedIn();
  const [expression, setExpression] = useState('');
  const [answer, setAnswer] = useState<string>();
  const [busy, setBusy] = useState(false);
  return <Card>
    <TextInput accessibilityLabel="Expression" value={expression} maxLength={160}
      autoCorrect={false} autoCapitalize="none" onChangeText={setExpression} />
    <P muted>Use +, -, *, /, % for remainder, and parentheses.</P>
    <Button label="Calculate" disabled={!api.calculate || !expression.trim() || busy} onPress={async () => {
      if (!api.calculate) return;
      setBusy(true);
      try {
        const result = await api.calculate(expression);
        setAnswer(result.result);
      } catch (err) {
        setAnswer(err instanceof Error ? err.message : 'Could not calculate.');
      } finally {
        setBusy(false);
      }
    }} />
    {answer !== undefined && <View accessibilityLiveRegion="polite"><P>{answer}</P></View>}
  </Card>;
}
