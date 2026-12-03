// SPDX-License-Identifier: Apache-2.0
// The morning and evening brief (ONEMIND-EXPERIENCE §2.4): a short set of cards made by box rules from real
// views, then it ends. Every line with a phone screen is a door; Legacy words it only when asked.
import { OneMindError, type LegacyBriefing, type OneMind } from '@onemind/sdk';
import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { useLoad } from '../lib/useLoad';
import { Badge, Button, Card, H2, Loading, Notice, P } from '../ui/bits';
import { font, touchTarget, useTheme } from '../ui/theme';
import { ageOf, phoneTarget, plainFactsNote, SECTION_TONE, SECTION_WORD, type PhoneTarget } from './model';

export type BriefClient = Pick<OneMind, 'legacy'>;

const zone = () => Intl.DateTimeFormat().resolvedOptions().timeZone;

export function BriefView({ client, now, onOpen }: { client: BriefClient; now: number; onOpen(to: PhoneTarget): void }) {
  const t = useTheme();
  const [asked, setAsked] = useState(false);
  const brief = useLoad<{ body?: LegacyBriefing; denied?: true }>(async () => {
    try {
      return { body: await client.legacy.briefing(zone(), asked ? { words: 'legacy' } : {}) };
    } catch (e) {
      if (e instanceof OneMindError && (e.status === 403 || e.status === 404)) return { denied: true };
      throw e;
    }
  }, [client, asked]);
  const body = brief.data?.body;
  if (!body) {
    if (brief.loading) return <Loading what="your brief" />;
    return (
      <Card testID="brief-error">
        <P>{brief.data?.denied
          ? 'The brief is not available to your account on this box.'
          : 'Could not read the brief from the box.'}</P>
        <Button label="Try again" variant="secondary" onPress={() => void brief.reload()} />
      </Card>
    );
  }
  const note = plainFactsNote(body, asked);
  return (
    <View testID="brief" style={{ gap: 12 }}>
      <View accessible accessibilityRole="header" accessibilityLabel={`${body.text} Read ${ageOf(body.generated_at, now) ?? 'just now'}.`}>
        <Text style={{ color: t.text, fontSize: font.lg, fontWeight: font.semibold }}>{body.text}</Text>
        <P muted small>read {ageOf(body.generated_at, now) ?? 'just now'}</P>
      </View>
      {note && <Notice text={note} tone="neutral" />}
      {body.summary && (
        <Card testID="brief-summary">
          <P small muted>Legacy, in its words</P>
          <P>{body.summary}</P>
        </Card>
      )}
      {body.legacy === 'ready' && !body.summary && !asked && (
        <Button testID="brief-word" label="Word it with Legacy" variant="secondary" onPress={() => setAsked(true)} />
      )}
      {body.sections.map((section) => (
        <Card key={section.id} testID={`brief-${section.id}`}>
          <View style={{ flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
            <H2>{section.title}</H2>
            <Badge label={SECTION_WORD[section.state]} tone={SECTION_TONE[section.state]} />
          </View>
          {section.lines.map((line, i) => {
            const to = phoneTarget(line.href);
            const age = ageOf(line.as_of, now);
            const words = <>
              <Text style={{ color: to ? t.accent : t.text, fontSize: font.sm }}>{line.text}</Text>
              {age && <P muted small>{`reported ${age}`}</P>}
            </>;
            return to
              ? <Pressable key={i} accessibilityRole="link" accessibilityLabel={line.text + (age ? `, reported ${age}` : '')}
                  testID={`brief-${section.id}-line-${i}`} onPress={() => onOpen(to)} style={{ minHeight: touchTarget, justifyContent: 'center' }}>
                  {words}
                </Pressable>
              : <View key={i} accessible accessibilityLabel={line.text}>{words}</View>;
          })}
        </Card>
      ))}
    </View>
  );
}
