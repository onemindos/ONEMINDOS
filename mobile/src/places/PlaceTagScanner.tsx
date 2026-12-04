// SPDX-License-Identifier: Apache-2.0
// Reads a place tag QR (the sticker at the door of the barn or greenhouse). It only hands the text on; parseTag decides
// whether it is one of ours. Nothing is recorded or sent.
import { useRef, type ReactNode } from 'react';
import { View } from 'react-native';
import { CameraView, useCameraPermissions, type BarcodeScanningResult } from '../device/camera';
import { Button, Notice, P, s as base } from '../ui/bits';
import { radiusControl } from '../ui/theme';

export function PlaceTagScanner({ onCode, onCancel }: { onCode: (text: string) => void; onCancel: () => void }) {
  const [permission, ask] = useCameraPermissions();
  const done = useRef(false);
  const seen = (r: BarcodeScanningResult) => {
    if (done.current || !r.data) return;
    done.current = true;
    onCode(r.data);
  };
  const cancel: ReactNode = <Button testID="place-scan-cancel" variant="secondary" label="Cancel" onPress={onCancel} />;
  if (!permission) return <View style={base.wrap}>{cancel}</View>;
  if (!permission.granted) {
    return <View style={{ gap: 8 }}>
      <Notice tone="warn" text={permission.canAskAgain
        ? 'OneMind needs the camera to read a place tag. Nothing is recorded or sent.'
        : 'Camera access is off for OneMind. Turn it on in the phone settings to scan a place tag.'} />
      <View style={base.wrap}>
        {permission.canAskAgain && <Button testID="place-scan-allow" label="Allow the camera" onPress={() => void ask()} />}
        {cancel}
      </View>
    </View>;
  }
  return <View style={{ gap: 8 }}>
    <CameraView testID="place-camera" style={{ width: '100%', aspectRatio: 1, borderRadius: radiusControl, overflow: 'hidden' }}
      facing="back" barcodeScannerSettings={{ barcodeTypes: ['qr'] }} onBarcodeScanned={seen} />
    <P muted small>Point the camera at the OneMind tag at the door of the place.</P>
    <View style={base.wrap}>{cancel}</View>
  </View>;
}
