// SPDX-License-Identifier: Apache-2.0
// The camera view that reads the box's join QR (issue 716). It only reads text: what the text means, and
// whether it is safe, is decided by pair.ts (readJoin, trustBox). The first QR seen is handed over once.
import { CameraView, useCameraPermissions, type BarcodeScanningResult } from '../device/camera';
import { useRef } from 'react';
import { View } from 'react-native';
import { Button, Notice, P, s as base } from '../ui/bits';
import { radiusControl } from '../ui/theme';

export function JoinScanner({ onCode, onManual }: { onCode: (text: string) => void; onManual: () => void }) {
  const [permission, ask] = useCameraPermissions();
  const done = useRef(false);

  const seen = (r: BarcodeScanningResult) => {
    if (done.current || !r.data) return;
    done.current = true;
    onCode(r.data);
  };

  const manual = <Button variant="secondary" label="Enter pairing text" onPress={onManual} />;
  if (!permission) return <View style={base.wrap}>{manual}</View>;
  if (!permission.granted)
    return (
      <View style={{ gap: 8 }}>
        <Notice
          tone="warn"
          text={
            permission.canAskAgain
              ? 'Allow camera access to scan the pairing QR on your box.'
              : 'Camera access is off. You can still pair using the text your box shows.'
          }
        />
        <View style={base.wrap}>
          {permission.canAskAgain && <Button testID="scan-allow" label="Allow the camera" onPress={() => void ask()} />}
          {manual}
        </View>
      </View>
    );
  return (
    <View style={{ gap: 8 }}>
      <CameraView
        testID="join-camera"
        style={{ width: '100%', aspectRatio: 1, borderRadius: radiusControl, overflow: 'hidden' }}
        facing="back"
        barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
        onBarcodeScanned={seen}
      />
      <P muted small>Point the camera at the pairing QR on your box.</P>
      <View style={base.wrap}>{manual}</View>
    </View>
  );
}
