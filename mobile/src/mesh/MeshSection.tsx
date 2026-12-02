// SPDX-License-Identifier: Apache-2.0
// Settings → Reach from anywhere (G10): this phone joins the box's own Headscale mesh, so the whole phone
// reaches the box and its apps by their mesh names from anywhere. Owner only for now; the hub asks for the
// passkey step-up before it hands out the one-time key (src/mesh/mesh.ts).
import { useEffect, useState } from 'react';
import { Platform, View } from 'react-native';
import { OP } from '../api/client';
import { requestError } from '../lib/manage';
import { loadPin } from '../pair/pair';
import { useSignedIn } from '../session';
import { Button, Card, H2, Notice, P, s } from '../ui/bits';
import { joinMesh, leaveMesh, loadMeshState, MeshJoinError, meshNotice, type MeshState } from './mesh';
import { meshVpn, type VpnStatus } from './vpn';

export function MeshSection({ name }: { name: string }) {
  const { api, features, principal } = useSignedIn();
  const [vpn] = useState(() => meshVpn());
  const [state, setState] = useState<MeshState>();
  const [status, setStatus] = useState<VpnStatus | 'no_module'>(vpn ? 'stopped' : 'no_module');
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string>();

  useEffect(() => {
    void loadMeshState().then(setState);
    if (vpn) void vpn.status().then(setStatus).catch(() => setStatus('stopped'));
  }, [vpn]);

  const owner = principal?.kind === 'person' && principal.role === 'owner';
  if (!features.has(OP.meshDeviceKey) || !owner) return null;

  async function turnOn() {
    setBusy(true);
    setErr(undefined);
    try {
      const pin = await loadPin();
      const platform = Platform.OS === 'ios' ? 'ios' : 'android';
      setState(await joinMesh(api, vpn, { pinnedCa: pin?.ca, label: name.trim() || 'OneMind phone', platform }));
      setStatus((await vpn?.status().catch(() => undefined)) ?? 'connecting');
    } catch (e) {
      setErr(e instanceof MeshJoinError ? e.message : requestError(e, 'adding this phone to the mesh').text);
    } finally {
      setBusy(false);
    }
  }

  async function turnOff() {
    await leaveMesh(vpn);
    setState(undefined);
    setStatus(vpn ? 'stopped' : 'no_module');
  }

  return (
    <>
      <H2>Reach from anywhere</H2>
      <Card testID="mesh">
        <P>{meshNotice(state, status)}</P>
        {err && <Notice tone="bad" text={err} />}
        {vpn && (
          <View style={s.wrap}>
            {state ? <Button variant="secondary" label="Turn off on this phone" onPress={() => void turnOff()} />
              : <Button label={busy ? 'Asking your box…' : 'Turn on'} disabled={busy} onPress={() => void turnOn()} />}
          </View>
        )}
      </Card>
    </>
  );
}
