// SPDX-License-Identifier: Apache-2.0
// Files > Manage: the requests, share links, trash, held downloads, access and app passwords of your files, from the phone.
// Each part shows only when the hub serves its route.
import { useState } from 'react';
import { OP } from '../../api/client';
import { useSignedIn } from '../../session';
import { H1, Screen, s } from '../../ui/bits';
import { View } from 'react-native';
import { AppPasswordsSection, FilesGrants, FilesShares } from './FilesAccess';
import { FilesChoice } from './FilesChoice';
import { FilesRequests } from './FilesRequests';
import { FilesHeld, FilesTrash } from './FilesStorage';

type Part = 'requests' | 'shares' | 'trash' | 'held' | 'access' | 'passwords';

export function FilesManageScreen({ initial }: { initial?: Part } = {}) {
  const { features } = useSignedIn();
  const parts: { id: Part; label: string; show: boolean }[] = [
    { id: 'requests', label: 'Requests', show: features.has(OP.filesRequests) },
    { id: 'shares', label: 'Share links', show: features.has(OP.filesShares) },
    { id: 'trash', label: 'Trash', show: features.has(OP.filesTrash) },
    { id: 'held', label: 'Held downloads', show: features.has(OP.filesHeldDownloads) },
    { id: 'access', label: 'Access', show: features.has(OP.filesGrants) },
    { id: 'passwords', label: 'App passwords', show: features.has(OP.appPasswords) },
  ];
  const shown = parts.filter((p) => p.show);
  const [part, setPart] = useState<Part | undefined>(initial);
  const current = shown.find((p) => p.id === part)?.id ?? shown[0]?.id;
  return (
    <Screen testID="files-manage-screen">
      <H1>Manage files</H1>
      <View style={s.wrap}>
        {shown.map((p) => <FilesChoice key={p.id} testID={`manage-${p.id}`} selected={current === p.id} label={p.label} onPress={() => setPart(p.id)} />)}
      </View>
      {current === 'requests' ? <FilesRequests /> : null}
      {current === 'shares' ? <FilesShares /> : null}
      {current === 'trash' ? <FilesTrash /> : null}
      {current === 'held' ? <FilesHeld /> : null}
      {current === 'access' ? <FilesGrants /> : null}
      {current === 'passwords' ? <AppPasswordsSection /> : null}
    </Screen>
  );
}
