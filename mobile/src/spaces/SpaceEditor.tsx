// SPDX-License-Identifier: Apache-2.0
// Edit one Space's panels on the phone: drag to reorder (or use the arrows), pick a size, add, remove, apply a kit.
// Nothing is saved until the person taps Save; the box then checks the version the phone read (If-Match).
import { useMemo, useRef, useState } from 'react';
import { Animated, PanResponder, Pressable, Text, View } from 'react-native';
import { Button, Card, H2, P } from '../ui/bits';
import { font, radius, space as gap, touchTarget as baseTarget, useTheme } from '../ui/theme';

/** The phone's minimum touch size is 48 dp, whatever the token says. */
const touchTarget = Math.max(48, baseTarget);
import {
  addPanel, applyKit, dropIndex, KITS, MAX_PANELS, movePanel, panelLabel, PHONE_PANELS, removePanel, resizePanel,
  sameSpace, SIZE_LABEL, sizeAt, sizeOptions, type Kit, type Rect, type Space,
} from './model';

function Icon({ label, glyph, onPress, disabled }: { label: string; glyph: string; onPress: () => void; disabled?: boolean }) {
  const t = useTheme();
  return <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityState={{ disabled: !!disabled }} disabled={disabled} onPress={onPress}
    style={{ width: touchTarget, height: touchTarget, alignItems: 'center', justifyContent: 'center', opacity: disabled ? 0.4 : 1 }}>
    <Text style={{ color: t.text, fontSize: font.lg }}>{glyph}</Text>
  </Pressable>;
}

function EditRow({ space, index, rects, onChange }: { space: Space; index: number; rects: React.MutableRefObject<Rect[]>; onChange: (s: Space) => void }) {
  const t = useTheme();
  const slot = space.slots[index]!;
  const title = panelLabel(slot.tabs[slot.active_tab] ?? slot.tabs[0]!);
  const lift = useRef(new Animated.Value(0)).current;
  const [dragging, setDragging] = useState(false);
  // The responder lives for the row's lifetime, so it reads the latest space through a ref.
  const latest = useRef({ space, index, onChange });
  latest.current = { space, index, onChange };
  const drag = useMemo(() => PanResponder.create({
    onStartShouldSetPanResponder: () => true,
    onPanResponderGrant: () => setDragging(true),
    onPanResponderMove: (_, g) => lift.setValue(g.dy),
    onPanResponderRelease: (_, g) => {
      const { space: sp, index: from, onChange: change } = latest.current;
      const to = dropIndex(rects.current, from, 0, g.dy);
      setDragging(false);
      lift.setValue(0);
      if (to !== from) change(movePanel(sp, from, to));
    },
    onPanResponderTerminate: () => { setDragging(false); lift.setValue(0); },
  }), [lift, rects]);
  const options = sizeOptions(space, index);
  const extra = slot.tabs.length > 1 ? ` (+${slot.tabs.length - 1} more tabs)` : '';
  return <Animated.View onLayout={e => { rects.current[index] = e.nativeEvent.layout; }}
    style={{ transform: [{ translateY: lift }], zIndex: dragging ? 2 : 0, borderRadius: radius, borderWidth: 1, backgroundColor: t.card,
      borderColor: dragging ? t.accent : t.border, padding: gap.sm, gap: gap.xs }}>
    <View style={{ flexDirection: 'row', alignItems: 'center' }}>
      <View {...drag.panHandlers} accessible accessibilityRole="adjustable" accessibilityLabel={`Drag to reorder ${title}`}
        accessibilityActions={[{ name: 'increment', label: 'Move later' }, { name: 'decrement', label: 'Move earlier' }]}
        onAccessibilityAction={e => onChange(movePanel(space, index, index + (e.nativeEvent.actionName === 'increment' ? 1 : -1)))}
        style={{ width: touchTarget, height: touchTarget, alignItems: 'center', justifyContent: 'center' }}>
        <Text style={{ color: t.muted, fontSize: font.xl }}>⠿</Text>
      </View>
      <Text style={{ flex: 1, color: t.text, fontSize: font.md, fontWeight: font.semibold }} numberOfLines={2}>{title}{extra}</Text>
      <Icon label={`Move ${title} earlier`} glyph="▲" disabled={index === 0} onPress={() => onChange(movePanel(space, index, index - 1))} />
      <Icon label={`Move ${title} later`} glyph="▼" disabled={index === space.slots.length - 1} onPress={() => onChange(movePanel(space, index, index + 1))} />
      <Icon label={`Remove ${title}`} glyph="✕" onPress={() => onChange(removePanel(space, index))} />
    </View>
    <View style={{ flexDirection: 'row', gap: gap.sm, alignItems: 'center' }}>
      <Text style={{ color: t.muted, fontSize: font.sm }}>Size</Text>
      {options.map(size => {
        const on = sizeAt(space, index) === size;
        return <Pressable key={size} accessibilityRole="button" accessibilityLabel={`Size ${SIZE_LABEL[size]} for ${title}`} accessibilityState={{ selected: on }}
          onPress={() => { const next = resizePanel(space, index, size); if (next) onChange(next); }}
          style={{ minHeight: touchTarget, minWidth: touchTarget, paddingHorizontal: gap.md, alignItems: 'center', justifyContent: 'center', borderRadius: radius,
            borderWidth: 1, borderColor: on ? t.accent : t.borderStrong, backgroundColor: on ? t.accentSoft : t.card }}>
          <Text style={{ color: on ? t.accentText : t.text, fontWeight: font.semibold }}>{SIZE_LABEL[size]}</Text>
        </Pressable>;
      })}
    </View>
  </Animated.View>;
}

export function SpaceEditor({ space, saved, onChange, onSave, onCancel, onReload, saving, error }: {
  space: Space; saved: Space; onChange: (s: Space) => void; onSave: () => void; onCancel: () => void; onReload: () => void;
  saving: boolean; error?: { text: string; stale: boolean };
}) {
  const t = useTheme();
  const rects = useRef<Rect[]>([]);
  const [picker, setPicker] = useState<'panel' | 'kit'>();
  const [kit, setKit] = useState<Kit>();
  const dirty = !sameSpace(space, saved);
  const have = new Set(space.slots.flatMap(s => s.tabs));
  const full = space.slots.length >= MAX_PANELS;
  return <View style={{ gap: gap.sm }} testID="space-editor">
    <P muted small>Drag a panel by its handle, or use the arrows. Nothing changes on your box until you tap Save.</P>
    {space.slots.length === 0 && <Card><P muted>This Space has no panels. Add one, or apply a kit.</P></Card>}
    {space.slots.map((_, i) => <EditRow key={`${i}:${space.slots[i]!.tabs.join(',')}`} space={space} index={i} rects={rects} onChange={onChange} />)}

    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
      <Button label={full ? `Add panel (up to ${MAX_PANELS})` : 'Add panel'} variant="secondary" disabled={full}
        onPress={() => { setKit(undefined); setPicker(picker === 'panel' ? undefined : 'panel'); }} />
      <Button label="Apply a kit" variant="secondary" onPress={() => { setKit(undefined); setPicker(picker === 'kit' ? undefined : 'kit'); }} />
    </View>

    {picker === 'panel' && <Card>
      <H2>Add a panel</H2>
      {PHONE_PANELS.filter(p => !have.has(p.id)).map(p => (
        <Button key={p.id} label={`Add ${p.label}: ${p.note}`} variant="secondary"
          onPress={() => { const next = addPanel(space, p.id); if (next) onChange(next); setPicker(undefined); }} />
      ))}
      {PHONE_PANELS.every(p => have.has(p.id)) && <P muted>Every panel the phone can show is already here.</P>}
    </Card>}

    {picker === 'kit' && !kit && <Card>
      <H2>Apply a kit</H2>
      <P muted small>A kit replaces this Space's panels. You can still change them before saving.</P>
      {KITS.map(k => <Button key={k.id} label={`${k.name}: ${k.description}`} variant="secondary" onPress={() => setKit(k)} />)}
    </Card>}
    {kit && <Card>
      <P>{`Replace the panels in ${space.name} with the ${kit.name} kit?`}</P>
      <View style={{ flexDirection: 'row', gap: 6 }}>
        <Button label={`Replace with ${kit.name}`} onPress={() => { onChange(applyKit(space, kit)); setKit(undefined); setPicker(undefined); }} />
        <Button label="Keep my panels" variant="secondary" onPress={() => { setKit(undefined); setPicker(undefined); }} />
      </View>
    </Card>}

    {error && <View accessibilityRole="alert" style={{ gap: 6 }}>
      <Text style={{ color: t.bad }}>{error.text}</Text>
      {error.stale && <Button label="Reload from the box" variant="secondary" onPress={onReload} />}
    </View>}
    <View style={{ flexDirection: 'row', gap: 6 }}>
      <Button label={saving ? 'Saving…' : 'Save'} disabled={!dirty || saving} onPress={onSave} />
      <Button label="Cancel" variant="secondary" disabled={saving} onPress={onCancel} />
    </View>
  </View>;
}
