// SPDX-License-Identifier: Apache-2.0
import { Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { APP_ICON_PATHS } from './appIconPaths';

const HEX = /^#[0-9a-fA-F]{6}$/;

/** An app's registry icon (Phosphor) on its registry colour; an icon the phone does not carry shows the app's initial. */
export function AppIcon({ name, icon, color, size = 56 }: { name: string; icon: string; color: string; size?: number }) {
  const path = Object.prototype.hasOwnProperty.call(APP_ICON_PATHS, icon) ? APP_ICON_PATHS[icon] : undefined;
  return (
    <View accessible={false} importantForAccessibility="no-hide-descendants" style={{
      width: size, height: size, borderRadius: size * 0.28, alignItems: 'center', justifyContent: 'center',
      backgroundColor: HEX.test(color) ? color : '#47536B',
    }}>
      {path
        ? <Svg width={size * 0.55} height={size * 0.55} viewBox="0 0 256 256"><Path d={path} fill="#FFFFFF" /></Svg>
        : <Text style={{ color: '#FFFFFF', fontSize: size * 0.4, fontWeight: '700' }}>{name.slice(0, 1).toUpperCase()}</Text>}
    </View>
  );
}
