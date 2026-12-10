// SPDX-License-Identifier: Apache-2.0
import { useState } from 'react';
import { Text, TextInput, View } from 'react-native';
import { useSignedIn } from '../../session';
import { useInputStyle } from '../../ui/atlas';
import { Button, Card, P } from '../../ui/bits';
import { font, useTheme } from '../../ui/theme';

export function CalculatorApp() {
  const { api } = useSignedIn();
  const t = useTheme();
  const inputStyle = useInputStyle();
  const [focused, setFocused] = useState(false);
  const [expression, setExpression] = useState('');
  const [answer, setAnswer] = useState<string>();
  const [busy, setBusy] = useState(false);
  return <Card>
    <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold }}>Expression</Text>
    <TextInput
      accessibilityLabel="Expression"
      placeholder="Try (6 + 8) * 3"
      placeholderTextColor={t.muted}
      value={expression}
      maxLength={160}
      autoCorrect={false}
      autoCapitalize="none"
      underlineColorAndroid="transparent"
      style={[inputStyle, { borderColor: focused ? t.focus : t.controlBorder }]}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      onChangeText={setExpression}
    />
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
