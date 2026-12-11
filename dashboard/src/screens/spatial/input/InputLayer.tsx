// SPDX-License-Identifier: Apache-2.0
/**
 * React side of the /spatial input layer (issue #816): puts the twin's root object in the three.js
 * scene, runs SpatialInput on the live session and shows what input did. The twin itself (#773)
 * goes inside the root; until then the root is empty and nothing extra is drawn.
 */
import { useEffect, useRef, useState } from 'react';
import { Group } from 'three';
import { useFrame, useThree } from '@react-three/fiber';
import { SpatialInput, placeHome, type InputSnapshot } from './SpatialInput';

/** Inside the Canvas: the twin root and the input layer for `session` (null when no session runs). */
export function InputLayer({ session, onChange }: { session: XRSession | null; onChange: (s: InputSnapshot) => void }) {
  const gl = useThree(s => s.gl);
  const scene = useThree(s => s.scene);
  const [twin] = useState(() => { const g = new Group(); g.name = 'twin'; placeHome(g); return g; });
  const input = useRef<SpatialInput | null>(null);
  useEffect(() => {
    if (!scene) return;
    scene.add(twin);
    return () => { scene.remove(twin); };
  }, [scene, twin]);
  useEffect(() => {
    if (!session) return;
    const layer = new SpatialInput(session, twin, () => gl.xr.getReferenceSpace(), onChange);
    input.current = layer;
    return () => { layer.dispose(); if (input.current === layer) input.current = null; };
  }, [session, twin, gl, onChange]);
  useFrame((_state, _delta, frame) => { if (frame) input.current?.frame(frame); });
  return null;
}

const fixed = (n: number, d: number) => n.toFixed(d);

/** The status line under the scene; the IWER suite reads its data attributes. */
export function InputStatus({ snapshot }: { snapshot: InputSnapshot | null }) {
  if (!snapshot) return <output className="om-spatial-input" data-testid="spatial-input" data-active="false">Input: starts with a session</output>;
  const { selects, grabs, ignored, holding, last, selected, pose } = snapshot;
  const degrees = Math.round(pose.yaw * 180 / Math.PI);
  return <output className="om-spatial-input" data-testid="spatial-input" data-active="true"
    data-selects={selects} data-grabs={grabs} data-ignored={ignored} data-holding={holding}
    data-last={last ?? ''} data-selected={selected ?? ''}
    data-x={fixed(pose.position.x, 3)} data-y={fixed(pose.position.y, 3)} data-z={fixed(pose.position.z, 3)}
    data-yaw={degrees} data-scale={fixed(pose.scale, 2)}>
    Input: {selects} selects{last ? ` (last ${last}${selected ? `, ${selected}` : ', nothing hit'})` : ''} · {grabs} grabs
    · {holding ? `holding with ${holding}` : 'not holding'} · twin at scale {fixed(pose.scale, 2)}, turned {degrees}°
    {ignored ? ` · ${ignored} system or gaze presses left to the browser` : ''}
  </output>;
}
