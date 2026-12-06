// SPDX-License-Identifier: Apache-2.0
// Settings → Push: request ntfy on the box, set up a phone distributor, and check registration and ping delivery.
import { useCallback, useEffect, useMemo, useState } from 'react';
import { AppState, Linking, Platform, Share, View } from 'react-native';
import type { PushRegistration } from '../api/types';
import { requestAction } from '../lib/approvals';
import { loadThisPhone, type ThisPhone } from '../lib/install';
import {
  blockerMessage,
  boxNtfy,
  boxNtfyAddress,
  disablePush,
  enablePush,
  loadPushRecord,
  NTFY_APP,
  NTFY_FDROID,
  platformTransport,
  PushError,
  pushBlocker,
  urlHost,
  type BoxNtfy,
  type PushBlocker,
  type PushRecord,
  type PushTransport,
} from '../lib/push';
import { lastPing } from '../pushPings';
import { useSignedIn } from '../session';
import { Button, Card, H2, Notice, P, Row, s } from '../ui/bits';

type Msg = { text: string; ok: boolean };

export function PushSection({
  deviceApproved,
  phone,
  os = Platform.OS,
  transport: given,
}: {
  deviceApproved: boolean;
  phone: ThisPhone | undefined;
  /** For tests: the platform and the push transport; defaults to this phone's. */
  os?: string;
  transport?: PushTransport;
}) {
  const { api, features, connection, canRequest } = useSignedIn();
  const hubUrl = connection.mode === 'live' ? connection.hubUrl : undefined;
  const android = os === 'android';
  const transport = useMemo(() => given ?? platformTransport(os), [given, os]);
  const [rec, setRec] = useState<PushRecord>();
  const [blocker, setBlocker] = useState<PushBlocker>();
  const [ntfy, setNtfy] = useState<BoxNtfy | 'unknown'>();
  const [reg, setReg] = useState<PushRegistration | 'unavailable' | null>();
  const [pinged, setPinged] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<Msg>();

  const refresh = useCallback(async () => {
    if (!hubUrl) return;
    const r = await loadPushRecord(hubUrl);
    setRec(r);
    setBlocker(await pushBlocker(transport, { features, deviceApproved }).catch(() => undefined));
    if (android) {
      const [apps, actions] = await Promise.all([api.apps().catch(() => undefined), api.actions().catch(() => [])]);
      setNtfy(apps ? boxNtfy(apps, actions) : 'unknown');
    }
    if (r) {
      const regs = await api.pushRegistrations().catch(() => undefined);
      setReg(regs ? (regs.find((x) => x.id === r.id) ?? null) : 'unavailable');
      setPinged(await lastPing().catch(() => undefined));
    }
  }, [hubUrl, transport, features, deviceApproved, android, api]);

  useEffect(() => {
    void refresh();
    // Back from installing ntfy, setting its server or deciding in Approvals: look again.
    const sub = AppState.addEventListener('change', (st) => st === 'active' && void refresh());
    return () => sub.remove();
  }, [refresh]);

  if (!hubUrl) return null;

  async function askNtfy() {
    setBusy(true);
    setMsg(undefined);
    try {
      await requestAction(api, 'app.install', NTFY_APP);
      setNtfy('requested');
      setMsg({ text: 'Request sent. An owner can review the ntfy install in Needs you.', ok: true });
    } catch (e) {
      setMsg({ text: `Could not send the request: ${String(e instanceof Error ? e.message : e)}`, ok: false });
    } finally {
      setBusy(false);
    }
  }

  async function turnOn() {
    setBusy(true);
    setMsg(undefined);
    try {
      const me = phone ?? (await loadThisPhone());
      setRec(await enablePush(api, transport, { features, hubUrl: hubUrl!, label: me.name, installId: me.installId, deviceApproved }));
      setMsg({ text: 'Push registration saved. The box sends only IDs through push. The phone reads the message from the box.', ok: true });
    } catch (e) {
      setMsg({ text: e instanceof PushError ? blockerMessage(e.blocker, os) : `Push could not be turned on: ${String(e)}`, ok: false });
    } finally {
      setBusy(false);
      void refresh();
    }
  }

  async function turnOff() {
    setBusy(true);
    await disablePush(api, transport, rec);
    setRec(undefined);
    setReg(undefined);
    setMsg({ text: 'Push is off for this phone.', ok: true });
    setBusy(false);
    void refresh();
  }

  const how = android
    ? 'Android receives pings from your configured UnifiedPush server, such as ntfy.'
    : 'Closed-app iPhone delivery requires an Apple push relay on the hub.';
  const hardBlock = blocker === 'hub_unsupported' || blocker === 'needs_device' || blocker === 'no_module' || blocker === 'ios_relay_missing';
  const address = boxNtfyAddress(hubUrl);
  const noDistributor = blocker === 'no_distributor';
  const distributorHost = android && rec?.platform === 'unifiedpush' ? urlHost(rec.handle) : undefined;
  const usesBoxAddress = !!address && distributorHost === urlHost(address);
  const boxAddressBlocked = android && address && (!rec || usesBoxAddress);

  const turnOnButton = (
    <Button
      testID="push-on"
      label={busy ? 'Turning on…' : 'Turn on push'}
      disabled={busy || hardBlock || (android && noDistributor)}
      onPress={() => void turnOn()}
    />
  );

  return (
    <>
      <H2>Push</H2>
      <Card testID="push">
        <Row label="Push setup" value={rec ? 'Saved on this phone' : 'Off'} />
        <P muted small>{how}</P>
        {!rec && blocker && (hardBlock || !android) && <Notice tone={blocker === 'hub_unsupported' ? 'info' : 'warn'} text={blockerMessage(blocker, os)} />}
        {msg && <Notice tone={msg.ok ? 'ok' : 'bad'} text={msg.text} />}
        {rec ? (
          <View testID="push-registration">
            {reg === 'unavailable' ? (
              <P muted small>Could not verify this phone’s registration on the box.</P>
            ) : reg ? (
              <>
                <Row label="Registered as" value={reg.label || 'this phone'} />
                <Row label="Registered since" value={(reg.created_at ?? rec.since).slice(0, 10)} />
              </>
            ) : reg === null ? (
              <Notice tone="warn" text="The box has no registration for this phone any more. Turn push off and on again." />
            ) : null}
            {distributorHost && !usesBoxAddress && (
              <Notice
                text={`This phone’s endpoint uses ${distributorHost}. The box and phone both need to be able to reach that server.`}
              />
            )}
            <Row label="Last ping seen by this phone" value={pinged ? `${pinged.replace('T', ' ').slice(0, 16)} UTC` : 'None recorded'} />
            <P muted small>This time is shared across hub registrations on this phone, including pings received while OneMind was closed.</P>
          </View>
        ) : null}
        {boxAddressBlocked && (
          <Notice tone="warn" text="The box’s local ntfy address requires OneMind sign-in. The ntfy app needs a server it can reach without that sign-in to deliver closed-app pings." />
        )}
        {!rec && android && !hardBlock ? (
          <>
            <View testID="push-step-box">
              <P>1. ntfy on your box</P>
              {ntfy === 'installed' ? (
                <P muted small>ntfy is installed on the box.</P>
              ) : ntfy === 'requested' ? (
                <P muted small>An ntfy install request is open. Review pending requests in Needs you.</P>
              ) : ntfy === 'missing' ? (
                <>
                  <P muted small>ntfy is available in the box’s Market. Installing it requires owner approval.</P>
                  {canRequest === 'no' ? (
                    <P muted small>Ask an owner to install ntfy from the Market.</P>
                  ) : (
                    <View style={s.wrap}>
                      <Button testID="push-ask-ntfy" label={busy ? 'Sending…' : 'Ask to install ntfy on the box'} disabled={busy} onPress={() => void askNtfy()} />
                    </View>
                  )}
                </>
              ) : ntfy === 'absent' ? (
                <P muted small>This box&apos;s Market has no ntfy app. If you run ntfy elsewhere, point the phone&apos;s ntfy app at it.</P>
              ) : ntfy === 'unknown' ? (
                <P muted small>Could not read the box&apos;s apps. If ntfy is installed on the box, carry on.</P>
              ) : null}
            </View>
            <View testID="push-step-phone">
              <P>2. ntfy on this phone</P>
              {address ? (
                <>
                  <Row label="Box ntfy address" value={address} />
                  <View style={s.wrap}>
                    <Button testID="push-copy" variant="secondary" label="Copy or share address" onPress={() => void Share.share({ message: address })} />
                  </View>
                </>
              ) : (
                <P muted small>
                  The box&apos;s ntfy address is ntfy.&lt;box name&gt;.local (for example ntfy.onemind.local). Connect to the box by its .local name to see it here.
                </P>
              )}
              {noDistributor ? (
                <>
                  <P muted small>Install the ntfy app from F-Droid and use its Default server setting to choose a reachable server.</P>
                  <View style={s.wrap}>
                    <Button testID="push-get-ntfy" variant="secondary" label="Get ntfy (F-Droid)" onPress={() => void Linking.openURL(NTFY_FDROID).catch(() => undefined)} />
                  </View>
                </>
              ) : blocker === undefined || blocker === 'no_permission' ? (
                <P muted small>A UnifiedPush distributor is available on this phone. Check its server settings before registering.</P>
              ) : null}
            </View>
            <View testID="push-step-on">
              <P>3. Turn on push</P>
              {blocker === 'no_permission' && <Notice tone="warn" text={blockerMessage(blocker, os)} />}
              <View style={s.wrap}>{turnOnButton}</View>
            </View>
          </>
        ) : (
          <View style={s.wrap}>
            {rec ? <Button testID="push-off" variant="secondary" label="Turn off push" disabled={busy} onPress={() => void turnOff()} /> : turnOnButton}
          </View>
        )}
      </Card>
    </>
  );
}
