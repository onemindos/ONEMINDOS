// SPDX-License-Identifier: Apache-2.0
// The arrival card (ONEMIND-EXPERIENCE 2.5): quiet, at the top of the Spaces tab while the phone is at one of the
// box's places. It shows only what the box has: that place's Space panels (each opens the same screen as on the hub,
// where the gateway decides), what needs the person here (Review opens Needs you, where approving takes the
// biometric check), and the person's other devices seen at the place. It has no control of its own and nothing here
// can approve or run anything.
import type { components, SpacesDocument } from '@onemind/sdk';
import { useNavigation } from '@react-navigation/native';
import { useEffect, useState, type ReactNode } from 'react';
import { AppState, View } from 'react-native';
import { sdkOf } from '../api/client';
import { useHubData } from '../data';
import { actionTitle } from '../lib/approvals';
import { useSignedIn } from '../session';
import { Badge, Button, Card, H2, Notice, P } from '../ui/bits';
import { actionPlace, distanceM, siteCircle, spaceForPlace } from './arrival';
import { PlaceTagScanner } from './PlaceTagScanner';
import { usePlaceArrival } from './usePlaceArrival';

type FindView = components['schemas']['FindView'];
const MAX_PANELS = 3;

function DevicesHere({ siteId, sites }: { siteId: string; sites: NonNullable<ReturnType<typeof usePlaceArrival>['sites']> }) {
  const sdk = sdkOf(useSignedIn().api);
  const [view, setView] = useState<FindView | null>();
  useEffect(() => {
    if (!sdk || AppState.currentState !== 'active') return;
    let live = true;
    sdk.call<FindView>({ method: 'GET', path: '/v1/find' }).then((v) => live && setView(v), () => live && setView(null));
    return () => void (live = false);
  }, [sdk]);
  const circle = siteCircle(sites.find((s) => s.id === siteId)!);
  if (!view || !circle) return null; // nothing to say when Find is off or unreadable: no invented rows
  const here = view.devices.filter((d) => !d.current && d.location && distanceM(circle, { lat: d.location.latitude, lon: d.location.longitude }) <= circle.radiusM);
  return <View style={{ gap: 4 }}>
    <P>Your other devices here</P>
    {here.length === 0 ? <P muted small>None of your other devices are located here.</P>
      : here.map((d) => <P key={d.id} small>{`${d.label}, seen ${d.last_seen_at ? new Date(d.last_seen_at).toLocaleTimeString() : 'at an unknown time'}`}</P>)}
  </View>;
}

export function ArrivalCard({ spaces, panelContent, panelLabel }: { spaces?: SpacesDocument['spaces']; panelContent: (tab: string) => ReactNode; panelLabel: (tab: string) => string }) {
  const nav = useNavigation();
  const data = useHubData();
  const place = usePlaceArrival();
  const [scanning, setScanning] = useState(false);
  const { arrival, sites } = place;
  if (!sites?.length) return null; // a box with no places has no arrival card, and no placeholder one

  const siteId = arrival?.site.id;
  const space = siteId && spaces ? spaceForPlace(spaces, siteId) : undefined;
  const panels = (space?.slots ?? []).slice(0, MAX_PANELS).map((s) => s.tabs[s.active_tab] ?? s.tabs[0]!);
  const waitingHere = (siteId: string | undefined) => (data.actions ?? []).filter((a) => a.state === 'awaiting_approval' && actionPlace(a.params) === siteId);
  const waiting = waitingHere(siteId);
  const left = place.lastSite ? waitingHere(place.lastSite.id).length : 0;

  return <View style={{ gap: 8 }} testID="places">
    {arrival && <Card testID="arrival-card">
      <H2>{`You are at ${arrival.site.name}`}</H2>
      <P muted small>{arrival.line}</P>
      {space ? panels.map((tab, i) => <View key={`${tab}:${i}`} style={{ gap: 4 }}>
        <P>{panelLabel(tab)}</P>
        {panelContent(tab)}
      </View>) : <P muted>{`No Space is set up for ${arrival.site.name} yet. Make one on your box and its panels show here.`}</P>}
      <View style={{ gap: 4 }}>
        <P>Needs you here</P>
        {data.actions === undefined ? <P muted small>Waiting decisions are not available.</P>
          : waiting.length === 0 ? <P muted small>Nothing is waiting for you here.</P>
          : waiting.map((a) => <View key={a.id} style={{ gap: 4 }}>
            <P small>{actionTitle(a)}</P>
            <Button label={`Review ${actionTitle(a)}`} variant="secondary"
              onPress={() => nav.navigate('Tabs', { screen: 'Approvals', params: { id: a.id, reviewKey: Date.now() } }, { pop: true })} />
          </View>)}
      </View>
      <DevicesHere siteId={arrival.site.id} sites={sites} />
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6 }}>
        {space && <Button label={`Open ${arrival.site.name} Space`} variant="secondary"
          onPress={() => nav.navigate('Tabs', { screen: 'Spaces', params: { space: space.id } }, { pop: true })} />}
        {arrival.how === 'tag' && <Button label="I have left" variant="secondary" onPress={place.leave} />}
      </View>
    </Card>}
    {!arrival && place.lastSite && left > 0 && <Notice tone="warn" text={`Still waiting at ${place.lastSite.name}: ${left} decision${left === 1 ? '' : 's'}`} />}
    <Card testID="place-settings">
      <H2>Your places</H2>
      <P muted small>OneMind knows you are at a place from your home network, a place tag you scan, or, if you allow it below, your location while the app is open. Your position stays on this phone.</P>
      {scanning
        ? <PlaceTagScanner onCancel={() => setScanning(false)} onCode={(text) => { place.readTag(text); setScanning(false); }} />
        : <Button label="Scan a place tag" variant="secondary" onPress={() => setScanning(true)} />}
      {sites.map((s) => {
        const on = place.watch.includes(s.id);
        return <View key={s.id} style={{ flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <Badge label={on ? 'Watching' : 'Off'} tone={on ? 'ok' : 'neutral'} />
          <Button label={on ? `Stop noticing ${s.name}` : `Notice when I am near ${s.name}`} variant="secondary" onPress={() => void place.setWatch(s.id, !on)} />
        </View>;
      })}
      {place.note && <Notice tone="warn" text={place.note} />}
    </Card>
  </View>;
}
