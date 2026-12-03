// SPDX-License-Identifier: Apache-2.0
// Fabric (G6d): which machines belong to your OneMind, read only. Counts, each node's role and state, the leaf
// link, certificate expiry and joins waiting for approval. Approving a join happens in Needs you; adding a machine
// stays on the dashboard. Everything is what `GET /v1/fabric` returned.
import { Text, View } from 'react-native';
import { OP } from '../../api/client';
import { arr, obj, str, useHubRead } from '../../lib/hubRead';
import { ReadGate } from '../../screens/HubRead';
import { EmptyState } from '../../ui/atlas';
import { Badge, Card, H2, P, Row, s } from '../../ui/bits';
import { font, useTheme } from '../../ui/theme';

const day = (v: unknown) => (str(v) && Number.isFinite(Date.parse(String(v))) ? new Date(String(v)).toLocaleDateString() : 'unknown');

export function FabricApp() {
  const t = useTheme();
  const read = useHubRead('/v1/fabric', OP.fabric);
  return (
    <ReadGate read={read} what="the Fabric" absent="This box does not serve the Fabric summary to the phone yet. Nothing is shown rather than a guess.">
      {(d) => {
        const f = obj(d);
        const counts = obj(f.counts);
        const nodes = arr(f.nodes).map(obj);
        const joining = arr(f.joining).map(obj);
        if (nodes.length === 0) return <EmptyState testID="fabric-empty" title="No machines reported yet" hint="Machines that join your OneMind appear here." />;
        return (
          <View style={{ gap: 12 }} testID="fabric">
            <Card>
              <View style={s.wrap}>
                {Object.entries(counts).map(([role, n]) => <Badge key={role} label={`${String(n)} ${role}`} />)}
              </View>
            </Card>
            {nodes.map((n) => (
              <Card key={str(n.node_id)} testID={`fabric-node-${str(n.node_id)}`}>
                <View style={s.row}>
                  <Text style={{ color: t.text, fontSize: font.md, fontWeight: font.semibold, flexShrink: 1 }}>{str(n.hostname) ?? str(n.node_id)}</Text>
                  <Badge label={str(n.state) ?? 'unknown'} tone={n.state === 'online' ? 'ok' : n.state === 'offline' ? 'bad' : 'warn'} />
                </View>
                <Row label="Role" value={str(n.role) ?? 'unknown'} />
                <Row label="Leaf link" value={str(n.leaf_link) ?? 'none'} />
                <Row label="Certificate ends" value={day(n.cert_expires_at)} />
              </Card>
            ))}
            {joining.length > 0 && (
              <>
                <H2>Waiting to join</H2>
                {joining.map((j) => (
                  <Card key={str(j.join_request_id)} testID={`fabric-join-${str(j.join_request_id)}`}>
                    <Text style={{ color: t.text, fontSize: font.md }}>{str(j.hostname) ?? str(j.node_id)}</Text>
                    <P muted small>{`Wants to join as ${str(j.role) ?? 'a node'}. Match code ${str(j.match_code) ?? 'not shown'}. Approve it in Needs you.`}</P>
                  </Card>
                ))}
              </>
            )}
          </View>
        );
      }}
    </ReadGate>
  );
}
