// SPDX-License-Identifier: Apache-2.0
/**
 * The input layer of /spatial (issue #816): controller rays and hands select, grab, turn and scale
 * the twin. It listens to one immersive session and moves one three.js object (the twin's root).
 *
 * - Trigger or pinch, released without moving, SELECTS: the target ray picks the twin object it hits.
 * - Grip (squeeze) on a controller GRABS at once; a trigger or pinch held and dragged more than
 *   3 cm turns into a grab (hands have no grip). One grab moves the twin; two grabs scale it and
 *   turn it about the vertical axis (manipulate.ts).
 * - The system palm pinch stays with the browser, and gaze, screen and transient pointers are
 *   ignored (sources.ts).
 *
 * The hard line: input moves the view, it never starts an action. This file and everything it
 * imports have no network, SDK or approval code, and its only outputs are the twin's transform and
 * a status snapshot for the page. input.test.ts checks the imports; the IWER suite
 * (tests/e2e/spatial/input.spec.ts) fails if any scripted input sends a request that writes.
 */
import { Quaternion, Raycaster, Vector3, type Object3D } from 'three';
import { HOME_POSE, anchor, clonePose, manipulate, type Anchor, type TwinPose, type Vec3 } from './manipulate';
import { isSystemGesture, sourceKind, sourceLabel, type InputSourceLike } from './sources';

/** A held trigger or pinch that moves further than this (metres) is a grab, not a select. */
export const DRAG_TO_GRAB = 0.03;

export interface PoseLike {
  transform: { position: Vec3; orientation: { x: number; y: number; z: number; w: number } };
}
export interface InputSource extends InputSourceLike { targetRaySpace: object }
export interface FrameLike { getPose(space: object, base: object): PoseLike | null | undefined }
export interface SessionLike extends EventTarget { inputSources: Iterable<InputSource> }
type SourceEvent = Event & { inputSource: InputSource; frame: FrameLike };

export interface InputSnapshot {
  /** Selects handled (trigger or pinch released without dragging). */
  selects: number;
  /** Grabs started (one per hand or controller). */
  grabs: number;
  /** Presses this layer left alone: the system palm pinch, gaze, screen or transient pointers. */
  ignored: number;
  /** Hands or controllers grabbing the twin right now. */
  holding: number;
  /** The source of the last select, like "controller-right" or "hand-left". */
  last: string | null;
  /** What the last select hit: the twin object's `userData.twinId` or name, or null for nothing. */
  selected: string | null;
  pose: TwinPose;
}

/** `fresh`: just turned from a press into a grab, so the next anchor uses where the press began. */
interface Hold { via: 'select' | 'squeeze'; start: Vec3 | null; at: Vec3 | null; grabbing: boolean; system: boolean; fresh?: boolean }

const EVENTS = ['selectstart', 'select', 'selectend', 'squeezestart', 'squeezeend', 'inputsourceschange'] as const;
/** Status updates while the twin moves: at most this often (ms), so React does not re-render every frame. */
const REPORT_EVERY = 100;

export function readPose(twin: Object3D): TwinPose {
  return { position: { x: twin.position.x, y: twin.position.y, z: twin.position.z }, yaw: twin.rotation.y, scale: twin.scale.x };
}

export function applyPose(twin: Object3D, pose: TwinPose): void {
  twin.position.set(pose.position.x, pose.position.y, pose.position.z);
  twin.rotation.set(0, pose.yaw, 0);
  twin.scale.setScalar(pose.scale);
}

/** Puts the twin root at its starting place (HOME_POSE). */
export function placeHome(twin: Object3D): void { applyPose(twin, HOME_POSE); }

export class SpatialInput {
  private readonly holds = new Map<InputSource, Hold>();
  private grabbers: InputSource[] = [];
  private anchor: Anchor | null = null;
  private snap: InputSnapshot;
  private lastReport = -Infinity;
  private readonly raycaster = new Raycaster();
  private readonly listener = (e: Event) => this.onEvent(e as SourceEvent);

  constructor(
    private readonly session: SessionLike,
    private readonly twin: Object3D,
    private readonly space: () => object | null,
    private readonly report: (snapshot: InputSnapshot) => void,
  ) {
    this.snap = { selects: 0, grabs: 0, ignored: 0, holding: 0, last: null, selected: null, pose: readPose(twin) };
    for (const type of EVENTS) session.addEventListener(type, this.listener);
    this.emit();
  }

  dispose(): void {
    for (const type of EVENTS) this.session.removeEventListener(type, this.listener);
    this.holds.clear();
    this.grabbers = [];
    this.anchor = null;
  }

  snapshot(): InputSnapshot { return { ...this.snap, pose: clonePose(this.snap.pose) }; }

  /** Once per immersive frame: follow the held sources and move the twin. */
  frame(frame: FrameLike): void {
    const now = performance.now();
    for (const [source, hold] of this.holds) {
      if (!hold.system && isSystemGesture(source)) { hold.system = true; hold.grabbing = false; } // the palm turned up mid-pinch
      hold.at = this.position(frame, source);
      if (!hold.start) hold.start = hold.at;
      if (!hold.grabbing && !hold.system && hold.via === 'select' && hold.start && hold.at && distance(hold.start, hold.at) > DRAG_TO_GRAB) {
        hold.grabbing = true;
        hold.fresh = true; // the twin follows the pinch from where it began
        this.snap.grabs++;
      }
    }
    const changed = this.syncGrabbers(); // a change in who holds the twin is reported at once
    if (this.anchor) {
      const points = this.grabbers.map(s => this.holds.get(s)!.at);
      if (points.every((p): p is Vec3 => p !== null)) {
        const pose = manipulate(this.anchor, points);
        applyPose(this.twin, pose);
        this.snap.pose = pose;
      }
    }
    if (changed || (this.anchor && now - this.lastReport >= REPORT_EVERY)) this.emit(now);
  }

  private onEvent(e: SourceEvent): void {
    if (e.type === 'inputsourceschange') { this.dropMissing(); return; }
    const source = e.inputSource;
    if (!source) return;
    if (sourceKind(source) === 'ignored') {
      if (e.type === 'selectstart' || e.type === 'squeezestart') { this.snap.ignored++; this.emit(); }
      return;
    }
    switch (e.type) {
      case 'selectstart':
      case 'squeezestart': {
        const via = e.type === 'squeezestart' ? 'squeeze' : 'select';
        const held = this.holds.get(source);
        const system = isSystemGesture(source);
        if (system) this.snap.ignored++;
        const at = this.position(e.frame, source);
        if (held) { // trigger and grip together on one controller: the grip wins
          if (via === 'squeeze' && !held.system && !held.grabbing) { held.grabbing = true; held.via = via; this.snap.grabs++; }
        } else {
          const grabbing = via === 'squeeze' && !system;
          if (grabbing) this.snap.grabs++;
          this.holds.set(source, { via, start: at, at, grabbing, system });
        }
        break;
      }
      case 'select': {
        const held = this.holds.get(source);
        if (held?.system) break; // the browser's palm pinch: not ours
        if (held?.grabbing) break; // a drag, not a select
        if (isSystemGesture(source)) { this.snap.ignored++; break; }
        this.snap.selects++;
        this.snap.last = sourceLabel(source);
        this.snap.selected = this.pick(e.frame, source);
        break;
      }
      case 'selectend':
      case 'squeezeend': {
        const held = this.holds.get(source);
        if (held && held.via === (e.type === 'squeezeend' ? 'squeeze' : 'select')) this.holds.delete(source);
        break;
      }
    }
    this.syncGrabbers();
    this.emit();
  }

  /** Re-anchors when the set of grabbing sources changes, so the twin never jumps. Returns whether it changed. */
  private syncGrabbers(): boolean {
    const next = [...this.holds].filter(([, h]) => h.grabbing && !h.system && h.at).map(([s]) => s).slice(0, 2);
    const same = next.length === this.grabbers.length && next.every((s, i) => s === this.grabbers[i]);
    if (same) return false;
    this.grabbers = next;
    this.snap.holding = next.length;
    const points = next.map(s => { const h = this.holds.get(s)!; const p = h.fresh && h.start ? h.start : h.at!; h.fresh = false; return p; });
    this.anchor = next.length ? anchor(readPose(this.twin), points) : null;
    return true;
  }

  private dropMissing(): void {
    const present = new Set(this.session.inputSources);
    for (const source of [...this.holds.keys()]) if (!present.has(source)) this.holds.delete(source);
    this.syncGrabbers();
    this.emit();
  }

  private position(frame: FrameLike | undefined, source: InputSource): Vec3 | null {
    const base = this.space();
    if (!frame || !base) return null;
    // The target ray's origin, not the grip: it is where the controller or the pinch is, the same point
    // on every headset, and the twin follows its movement exactly.
    const pose = frame.getPose(source.targetRaySpace, base);
    return pose ? { ...pose.transform.position } : null;
  }

  /** The twin object the source's target ray hits first, or null. */
  private pick(frame: FrameLike | undefined, source: InputSource): string | null {
    const base = this.space();
    const pose = frame && base ? frame.getPose(source.targetRaySpace, base) : null;
    if (!pose) return null;
    const { position: p, orientation: q } = pose.transform;
    const direction = new Vector3(0, 0, -1).applyQuaternion(new Quaternion(q.x, q.y, q.z, q.w));
    this.raycaster.set(new Vector3(p.x, p.y, p.z), direction);
    this.twin.updateMatrixWorld(true);
    for (const hit of this.raycaster.intersectObject(this.twin, true)) {
      const id = hit.object.userData.twinId ?? hit.object.name;
      if (typeof id === 'string' && id) return id;
    }
    return null;
  }

  private emit(now = performance.now()): void {
    this.lastReport = now;
    this.report(this.snapshot());
  }
}

function distance(a: Vec3, b: Vec3): number { return Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z); }
