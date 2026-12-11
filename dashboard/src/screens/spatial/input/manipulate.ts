// SPDX-License-Identifier: Apache-2.0
/**
 * Grab math for the twin (issue #816), with no three.js and no WebXR so it is easy to test.
 *
 * One grab (a squeezed controller, or a pinch or trigger held and dragged) moves the twin with the
 * hand. Two grabs work like a map on a phone: moving the hands apart scales the twin, turning them
 * around each other turns it about the vertical axis, and the twin turns and scales about the point
 * between the hands, so what is under the hands stays under the hands. The twin never tilts: it is a
 * table-top model, and a tilted table makes people feel sick.
 *
 * Coordinates are metres in the session's 'local' reference space (origin at the viewer's starting
 * head position, +y up, -z ahead). Yaw is radians about +y, the way three.js `rotation.y` turns.
 */
export interface Vec3 { x: number; y: number; z: number }
export interface TwinPose { position: Vec3; yaw: number; scale: number }

/** Smallest and largest twin scale: small enough to see a whole site, big enough to stand in a room. */
export const MIN_SCALE = 0.05;
export const MAX_SCALE = 20;
/** Where the twin starts: on a table about 40 cm below a seated person's eyes, 80 cm ahead. */
export const HOME_POSE: TwinPose = { position: { x: 0, y: -0.4, z: -0.8 }, yaw: 0, scale: 1 };
/** Hands closer than this (1 cm) give no usable distance or angle, so two grabs only move the twin. */
const MIN_SPAN = 0.01;

/** The twin's pose and the grab points when the current set of grabs began. */
export interface Anchor { pose: TwinPose; points: Vec3[] }

export function anchor(pose: TwinPose, points: Vec3[]): Anchor {
  return { pose: clonePose(pose), points: points.map(p => ({ ...p })) };
}

export function clonePose(p: TwinPose): TwinPose {
  return { position: { ...p.position }, yaw: p.yaw, scale: p.scale };
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const sub = (a: Vec3, b: Vec3): Vec3 => ({ x: a.x - b.x, y: a.y - b.y, z: a.z - b.z });
const add = (a: Vec3, b: Vec3): Vec3 => ({ x: a.x + b.x, y: a.y + b.y, z: a.z + b.z });
const mid = (a: Vec3, b: Vec3): Vec3 => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, z: (a.z + b.z) / 2 });
/** Angle of the horizontal part of v, measured so a turn of θ about +y adds θ (three.js convention). */
const heading = (v: Vec3) => Math.atan2(-v.z, v.x);
const span = (v: Vec3) => Math.hypot(v.x, v.y, v.z);
const flatSpan = (v: Vec3) => Math.hypot(v.x, v.z);

/** Turns v by `yaw` about +y. */
export function rotateY(v: Vec3, yaw: number): Vec3 {
  const c = Math.cos(yaw), s = Math.sin(yaw);
  return { x: v.x * c + v.z * s, y: v.y, z: -v.x * s + v.z * c };
}

/** Wraps an angle into (-π, π]. */
export function wrapAngle(a: number): number {
  const t = (a + Math.PI) % (2 * Math.PI);
  return (t <= 0 ? t + 2 * Math.PI : t) - Math.PI;
}

/**
 * The twin's pose for the grab points now, given where they were at the anchor. With a different
 * number of points than the anchor (a hand joined or let go) it returns the anchor pose unchanged:
 * the caller anchors again so the twin never jumps.
 */
export function manipulate(a: Anchor, points: Vec3[]): TwinPose {
  if (points.length === 0 || points.length !== a.points.length) return clonePose(a.pose);
  if (points.length === 1) {
    return { ...clonePose(a.pose), position: add(a.pose.position, sub(points[0]!, a.points[0]!)) };
  }
  const [a0, b0] = a.points as [Vec3, Vec3];
  const [a1, b1] = points as [Vec3, Vec3];
  const m0 = mid(a0, b0), m1 = mid(a1, b1);
  const v0 = sub(b0, a0), v1 = sub(b1, a1);
  const scale = span(v0) < MIN_SPAN ? a.pose.scale : clamp(a.pose.scale * span(v1) / span(v0), MIN_SCALE, MAX_SCALE);
  const turn = flatSpan(v0) < MIN_SPAN || flatSpan(v1) < MIN_SPAN ? 0 : wrapAngle(heading(v1) - heading(v0));
  const ratio = scale / a.pose.scale;
  const offset = rotateY(sub(a.pose.position, m0), turn);
  return {
    position: add(m1, { x: offset.x * ratio, y: offset.y * ratio, z: offset.z * ratio }),
    yaw: wrapAngle(a.pose.yaw + turn),
    scale,
  };
}
