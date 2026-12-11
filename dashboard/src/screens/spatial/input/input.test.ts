// SPDX-License-Identifier: Apache-2.0
// The /spatial input layer (issue #816) without a headset: a scripted session hands SpatialInput the
// same events and poses a Quest's controllers and hands would. The browser suite drives the real page
// under IWER in tests/e2e/spatial/input.spec.ts.
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BoxGeometry, Group, Mesh } from 'three';
import { HOME_POSE, MAX_SCALE, anchor, manipulate, type Vec3 } from './manipulate';
import { isSystemGesture, sourceKind } from './sources';
import { SpatialInput, placeHome, type InputSnapshot, type InputSource, type PoseLike } from './SpatialInput';

const v = (x: number, y: number, z: number): Vec3 => ({ x, y, z });
const close = (a: Vec3, b: Vec3) => { expect(a.x).toBeCloseTo(b.x, 6); expect(a.y).toBeCloseTo(b.y, 6); expect(a.z).toBeCloseTo(b.z, 6); };

describe('manipulate', () => {
  it('one grab moves the twin with the hand', () => {
    const pose = manipulate(anchor(HOME_POSE, [v(0.2, 0, -0.4)]), [v(0.5, 0.1, -0.6)]);
    close(pose.position, v(0.3, -0.3, -1.0));
    expect(pose).toMatchObject({ yaw: 0, scale: 1 });
  });

  it('two grabs moved apart scale about the point between the hands, within the limits', () => {
    const a = anchor(HOME_POSE, [v(-0.25, -0.4, -0.8), v(0.25, -0.4, -0.8)]);
    const pose = manipulate(a, [v(-0.5, -0.4, -0.8), v(0.5, -0.4, -0.8)]);
    expect(pose.scale).toBeCloseTo(2);
    close(pose.position, HOME_POSE.position); // the twin's centre was between the hands and stays there
    expect(manipulate(a, [v(-500, -0.4, -0.8), v(500, -0.4, -0.8)]).scale).toBe(MAX_SCALE);
  });

  it('two grabs turned around each other turn the twin about the vertical axis only', () => {
    const a = anchor({ ...HOME_POSE, position: v(1, 0, 0) }, [v(-0.25, 0, 0), v(0.25, 0, 0)]);
    const pose = manipulate(a, [v(0, 0, 0.25), v(0, 0, -0.25)]); // a quarter turn to the left, seen from above
    expect(pose.yaw).toBeCloseTo(Math.PI / 2);
    expect(pose.scale).toBeCloseTo(1);
    close(pose.position, v(0, 0, -1)); // turned about the midpoint
  });

  it('keeps the anchor pose when the number of hands changed', () => {
    expect(manipulate(anchor(HOME_POSE, [v(0, 0, 0)]), [v(1, 0, 0), v(2, 0, 0)])).toEqual(HOME_POSE);
  });
});

describe('sources are told apart by what they report, never by user agent', () => {
  const pad = (pressed: number[]) => ({ buttons: Array.from({ length: 10 }, (_, i) => ({ pressed: pressed.includes(i) })) });
  it('names controllers, hands and the sources it ignores', () => {
    expect(sourceKind({ targetRayMode: 'tracked-pointer', handedness: 'right', profiles: ['meta-quest-touch-pro'], gamepad: pad([]) })).toBe('controller');
    expect(sourceKind({ targetRayMode: 'tracked-pointer', handedness: 'left', profiles: ['oculus-hand'], hand: {} })).toBe('hand');
    expect(sourceKind({ targetRayMode: 'tracked-pointer', handedness: 'left', profiles: ['generic-hand'] })).toBe('hand');
    for (const targetRayMode of ['gaze', 'screen', 'transient-pointer']) {
      expect(sourceKind({ targetRayMode, handedness: 'none', profiles: [] })).toBe('ignored');
    }
  });
  it('the palm-up menu pinch on a hand is the system gesture; button 4 on a controller is not', () => {
    expect(isSystemGesture({ targetRayMode: 'tracked-pointer', handedness: 'left', profiles: ['oculus-hand'], hand: {}, gamepad: pad([0, 4]) })).toBe(true);
    expect(isSystemGesture({ targetRayMode: 'tracked-pointer', handedness: 'left', profiles: ['oculus-hand'], hand: {}, gamepad: pad([0]) })).toBe(false);
    expect(isSystemGesture({ targetRayMode: 'tracked-pointer', handedness: 'left', profiles: ['meta-quest-touch-pro'], gamepad: pad([4]) })).toBe(false);
  });
});

/** A session and frame that report the poses a test sets, like IWER does for a page. */
function rig() {
  const poses = new Map<object, PoseLike>();
  const make = (kind: 'controller' | 'hand' | 'gaze', handedness: string): InputSource & { pad: { buttons: { pressed: boolean }[] } } => {
    const pad = { buttons: Array.from({ length: 10 }, () => ({ pressed: false })) };
    return {
      targetRayMode: kind === 'gaze' ? 'gaze' : 'tracked-pointer', handedness,
      profiles: kind === 'hand' ? ['oculus-hand', 'generic-hand'] : kind === 'controller' ? ['meta-quest-touch-pro'] : [],
      hand: kind === 'hand' ? {} : undefined, gamepad: pad, pad,
      targetRaySpace: { ray: handedness },
    };
  };
  const sources = { right: make('controller', 'right'), left: make('controller', 'left'), handL: make('hand', 'left'), handR: make('hand', 'right'), gaze: make('gaze', 'none') };
  const session = Object.assign(new EventTarget(), { inputSources: Object.values(sources) as InputSource[] });
  const frame = { getPose: (space: object) => poses.get(space) ?? null };
  const place = (s: InputSource, p: Vec3, q = { x: 0, y: 0, z: 0, w: 1 }) => {
    poses.set(s.targetRaySpace, { transform: { position: p, orientation: q } });
  };
  const fire = (type: string, s: InputSource) => session.dispatchEvent(Object.assign(new Event(type), { inputSource: s, frame }));
  let t = 0;
  vi.spyOn(performance, 'now').mockImplementation(() => (t += 200)); // every frame is past the report interval
  const twin = new Group();
  placeHome(twin);
  const seen: InputSnapshot[] = [];
  const input = new SpatialInput(session, twin, () => ({ local: true }), s => seen.push(s));
  const tick = (n = 1) => { for (let i = 0; i < n; i++) input.frame(frame); };
  const last = () => seen[seen.length - 1]!;
  return { sources, session, place, fire, tick, twin, input, last };
}

/** Every way a page could reach the network or an action; none may be called by input. */
let network: ReturnType<typeof vi.fn>[];
beforeEach(() => {
  const fetch = vi.fn(), send = vi.fn(), beacon = vi.fn();
  vi.stubGlobal('fetch', fetch);
  vi.stubGlobal('XMLHttpRequest', vi.fn(() => ({ open: send, send })));
  vi.stubGlobal('WebSocket', vi.fn(() => ({ send })));
  Object.defineProperty(navigator, 'sendBeacon', { value: beacon, configurable: true });
  network = [fetch, send, beacon, globalThis.XMLHttpRequest as unknown as ReturnType<typeof vi.fn>, globalThis.WebSocket as unknown as ReturnType<typeof vi.fn>];
});
afterEach(() => {
  for (const spy of network) expect(spy, 'an input path reached the network').not.toHaveBeenCalled();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('SpatialInput', () => {
  it('a trigger pulled and released without moving selects what the ray hits', () => {
    const r = rig();
    const box = new Mesh(new BoxGeometry(0.2, 0.2, 0.2));
    box.userData.twinId = 'asset:pump-1';
    r.twin.add(box);
    r.place(r.sources.right, v(0, -0.4, 0)); // straight ahead at the twin's height: the ray hits the box at z -0.8
    r.fire('selectstart', r.sources.right);
    r.tick(3);
    r.fire('select', r.sources.right);
    r.fire('selectend', r.sources.right);
    expect(r.last()).toMatchObject({ selects: 1, grabs: 0, last: 'controller-right', selected: 'asset:pump-1', holding: 0 });
    expect(r.last().pose).toEqual(HOME_POSE); // a select never moves the twin

    r.place(r.sources.right, v(0, 2, 0)); // aimed above the twin
    r.fire('selectstart', r.sources.right); r.fire('select', r.sources.right); r.fire('selectend', r.sources.right);
    expect(r.last()).toMatchObject({ selects: 2, selected: null });
  });

  it('the grip grabs and moves the twin; two grips scale and turn it', () => {
    const r = rig();
    const { right, left } = r.sources;
    r.place(right, v(0.2, 0, -0.4));
    r.fire('squeezestart', right);
    r.tick();
    r.place(right, v(0.4, 0.1, -0.4));
    r.tick();
    expect(r.last()).toMatchObject({ grabs: 1, holding: 1 });
    r.fire('squeezeend', right);
    close(r.last().pose.position, v(0.2, -0.3, -0.8));
    expect(r.last().holding).toBe(0);

    r.place(left, v(-0.25, -0.3, -0.8)); r.place(right, v(0.25, -0.3, -0.8));
    r.fire('squeezestart', left); r.fire('squeezestart', right);
    r.tick();
    r.place(left, v(-0.75, -0.3, -0.8)); r.place(right, v(0.75, -0.3, -0.8));
    r.tick();
    expect(r.last().pose.scale).toBeCloseTo(3);
    r.place(left, v(0, -0.3, -0.05)); r.place(right, v(0, -0.3, -1.55)); // a quarter turn left, same span
    r.tick();
    expect(r.last().pose.yaw).toBeCloseTo(Math.PI / 2);
    expect(r.last().pose.scale).toBeCloseTo(3);
    expect(r.twin.scale.x).toBeCloseTo(3);
    expect(r.twin.rotation.y).toBeCloseTo(Math.PI / 2);
    expect(r.twin.rotation.x).toBe(0);
    r.fire('squeezeend', left); r.fire('squeezeend', right);
    expect(r.last()).toMatchObject({ grabs: 3, holding: 0, selects: 0 });
  });

  it('a pinch dragged past 3 cm grabs instead of selecting; two pinches scale', () => {
    const r = rig();
    const { handL, handR } = r.sources;
    r.place(handL, v(-0.1, 0, -0.4));
    r.fire('selectstart', handL);
    r.tick();
    r.place(handL, v(-0.1, 0, -0.42)); r.tick(); // 2 cm: still a select
    expect(r.last().holding).toBe(0);
    r.place(handL, v(-0.1, 0, -0.5)); r.tick();
    expect(r.last()).toMatchObject({ grabs: 1, holding: 1 });
    r.fire('select', handL); r.fire('selectend', handL);
    expect(r.last()).toMatchObject({ selects: 0, holding: 0 });
    close(r.last().pose.position, v(0, -0.4, -0.9)); // follows the pinch from where it began

    r.place(handL, v(-0.1, 0, -0.5)); r.place(handR, v(0.1, 0, -0.5));
    r.fire('selectstart', handL); r.fire('selectstart', handR); r.tick();
    r.place(handL, v(-0.2, 0, -0.5)); r.place(handR, v(0.2, 0, -0.5)); r.tick();
    expect(r.last()).toMatchObject({ holding: 2 });
    expect(r.last().pose.scale).toBeCloseTo(2);
    r.fire('selectend', handL); r.fire('selectend', handR);
    r.place(handL, v(-0.1, 0, -0.5));
    r.fire('selectstart', handL); r.fire('select', handL); r.fire('selectend', handL); // a tap
    expect(r.last()).toMatchObject({ selects: 1, last: 'hand-left' });
  });

  it('leaves the palm-up system pinch and gaze to the browser', () => {
    const r = rig();
    const { handL, gaze } = r.sources;
    r.place(handL, v(0, 0, -0.4));
    handL.pad.buttons[4]!.pressed = true;
    r.fire('selectstart', handL);
    r.place(handL, v(0, 0, -0.7)); r.tick(3); // even dragged, it never grabs
    r.fire('select', handL); r.fire('selectend', handL);
    handL.pad.buttons[4]!.pressed = false;
    r.place(gaze, v(0, 0, 0));
    r.fire('selectstart', gaze); r.fire('select', gaze); r.fire('selectend', gaze);
    expect(r.last()).toMatchObject({ selects: 0, grabs: 0, ignored: 2, holding: 0, pose: HOME_POSE });
  });

  it('a source that disappears mid-grab lets go, and dispose stops listening', () => {
    const r = rig();
    r.place(r.sources.right, v(0, 0, 0));
    r.fire('squeezestart', r.sources.right); r.tick();
    expect(r.last().holding).toBe(1);
    r.session.inputSources = [];
    r.session.dispatchEvent(new Event('inputsourceschange'));
    expect(r.last().holding).toBe(0);
    const count = r.last().grabs;
    r.input.dispose();
    r.fire('squeezestart', r.sources.left);
    expect(r.input.snapshot().grabs).toBe(count);
  });
});

it('the input layer imports nothing that can reach the network, an action or an approval', () => {
  const sources = import.meta.glob<string>(['./*.ts', './*.tsx', '!./*.test.*'], { query: '?raw', import: 'default', eager: true });
  const files = Object.keys(sources).sort();
  expect(files).toEqual(['./InputLayer.tsx', './SpatialInput.ts', './manipulate.ts', './sources.ts']);
  for (const file of files) {
    const code = sources[file]!;
    const imports = [...code.matchAll(/from '([^']+)'/g)].map(m => m[1]);
    for (const from of imports) expect(['react', 'three', '@react-three/fiber'].includes(from!) || from!.startsWith('./'), `${file} imports ${from}`).toBe(true);
    expect(code, `${file} must not look at the user agent`).not.toMatch(/userAgent/);
    expect(code, `${file} must not reach the network`).not.toMatch(/\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket|EventSource/);
  }
});
