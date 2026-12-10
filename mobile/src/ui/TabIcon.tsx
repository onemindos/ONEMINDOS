// SPDX-License-Identifier: Apache-2.0
import Svg, { Path } from 'react-native-svg';
import type { TabParams } from '../nav';

const paths: Record<keyof TabParams, string> = {
  Home: 'M3 11l9-8 9 8v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z M9 21v-7h6v7',
  Spaces: 'M4 5h16v6H4z M4 14h10v5H4z M17 14h3v5h-3z',
  Ask: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z M6 11a6 6 0 0 0 12 0 M12 17v4 M9 21h6',
  Map: 'M9 4 3 6v14l6-2 6 2 6-2V4l-6 2z M9 4v14 M15 6v14',
  Approvals: 'M9 5H5v16h14V5h-4M9 3h6v4H9z M8 13l3 3 5-6',
  Apps: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  Inbox: 'M3 13h5l1 3h6l1-3h5 M3 13l3-8h12l3 8v6H3z',
  Me: 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0z M4 21v-2a5 5 0 0 1 5-5h6a5 5 0 0 1 5 5v2',
};

export function TabIcon({ name, color }: { name: keyof TabParams; color: string }) {
  return (
    <Svg width={22} height={22} viewBox="0 0 24 24" accessible={false}>
      <Path d={paths[name]} stroke={color} strokeWidth={1.7} strokeLinecap="round" strokeLinejoin="round" fill="none" />
    </Svg>
  );
}
