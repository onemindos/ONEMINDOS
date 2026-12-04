// SPDX-License-Identifier: Apache-2.0
// Studio (G6d): the checked templates the box offers for a custom app, read only. Authoring and the plan stay on
// the hub (PHONE-AUDIT: hub-only, with a "continue on the hub" hand-off). The phone files nothing from here.
import { View } from 'react-native';
import { OP } from '../../api/client';
import { arr, obj, str, useHubRead } from '../../lib/hubRead';
import { ReadGate } from '../../screens/HubRead';
import { EmptyState } from '../../ui/atlas';
import { Card, H2, Notice, P } from '../../ui/bits';

export function StudioApp() {
  const read = useHubRead('/v1/studio/templates', OP.studioTemplates);
  return (
    <ReadGate read={read} what="Studio templates" absent="This box does not offer Studio templates to the phone yet.">
      {(d) => {
        const rows = arr(obj(d).templates).map(obj).filter((x) => str(x.id));
        if (rows.length === 0) return <EmptyState testID="studio-empty" title="No templates on this box" hint="Studio has nothing checked to start from yet." />;
        return (
          <View style={{ gap: 12 }} testID="studio">
            {rows.map((x) => (
              <Card key={str(x.id)} testID={`template-${str(x.id)}`}>
                <H2>{str(x.name) ?? str(x.id) ?? 'Template'}</H2>
                <P>{str(x.description) ?? ''}</P>
                {str(x.image) ? <P muted small>{`Image ${str(x.image)}`}</P> : null}
              </Card>
            ))}
            <Notice text="Preparing a custom app is done in Studio on the dashboard. It asks an owner to approve before anything installs." />
          </View>
        );
      }}
    </ReadGate>
  );
}
