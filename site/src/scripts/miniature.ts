// SPDX-License-Identifier: Apache-2.0
// Orthographic field models. The WebP posters use the same composition at rest.
import * as T from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { fieldColors } from '../data/field-colors.mjs';

function build(name: keyof typeof fieldColors | 'learn') {
  const accent = fieldColors[name === 'learn' ? 'home-education' : name];
  const groups = new Map<number, { obj: T.Object3D; geo: T.BufferGeometry }[]>();
  const s = new T.Scene();

  const cam = new T.OrthographicCamera(-8.05, 8.05, 6.22, -6.22, 0.1, 80);
  cam.position.set(10, 12, 14);
  cam.lookAt(0, 0.85, 0);
  const key = new T.DirectionalLight(0xfffaf6, 2.2);
  key.position.set(2, 10, 4);
  key.castShadow = true;
  Object.assign(key.shadow.camera, { left: -9, right: 9, top: 9, bottom: -9, near: 0.2, far: 32 });
  key.shadow.normalBias = 0.015;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.radius = 6;
  const back = new T.DirectionalLight(0xc4e2ff, 1.6);
  back.position.set(-6, 2, -6);
  s.add(key, back, new T.HemisphereLight(0xdbeafa, 0xa4b5bc, 1.8));
  const tone = accent.light,
    ink = 0x2e393e,
    steel = 0x657e84,
    white = 0xf6f4ee,
    teal = 0x26777a;
  function shape(geo: T.BufferGeometry, x: number, y: number, z: number, color: T.ColorRepresentation) {
    const obj = new T.Object3D();
    obj.position.set(x, y, z);
    const key = new T.Color(color).getHex();
    const parts = groups.get(key) ?? [];
    parts.push({ obj, geo });
    groups.set(key, parts);
    return obj;
  }
  const box = (x: number, y: number, z: number, w: number, h: number, d: number, c: T.ColorRepresentation) =>
    shape(new T.BoxGeometry(w, h, d), x, y, z, c);
  const disk = (
    x: number,
    y: number,
    z: number,
    a: number,
    b: number,
    h: number,
    c: T.ColorRepresentation,
    n = 40,
  ) => shape(new T.CylinderGeometry(a, b, h, n), x, y, z, c);
  const tor = (x: number, y: number, z: number, a: number, b: number, c: T.ColorRepresentation) =>
    shape(new T.TorusGeometry(a, b, 10, 64), x, y, z, c);
  function tree(x: number, z: number, f = 1) {
    disk(x, f * 0.4, z, 0.09, 0.11, 0.8 * f, steel);
    for (let j = 0; j < 3; j++)
      disk(x, f * (0.78 + j * 0.34), z, 0, (0.55 - j * 0.085) * f, f * 0.95, [0x225859, 0x286769, 0x3a8783][j], 9);
  }
  function hut(x: number, z: number, a = 1, glass = false) {
    box(x, 0.8 * a, z, 2.2 * a, 1.6 * a, 2.8 * a, glass ? 0x9ad7de : white);
    for (let i of [-1, 1]) {
      const roof = box(x + i * 0.56 * a, 2 * a, z, 1.65 * a, 0.13 * a, 3.25 * a, glass ? accent.dark : tone);
      roof.rotation.z = -i * 0.72;
      for (let j = -1.5; j <= 1.5; j += 0.3)
        box(
          x + i * 0.56 * a,
          2.07 * a,
          z + j * a,
          1.61 * a,
          0.04 * a,
          0.034 * a,
          glass ? white : accent.dark,
        ).rotation.z = -i * 0.72;
    }
    const g = shape(
      new T.CylinderGeometry(1.28 * a, 1.28 * a, 2.79 * a, 3),
      x,
      1.2 * a,
      z,
      glass ? 0xb7e0e0 : white,
    );
    g.rotation.x = Math.PI / 2;
    g.rotation.y = Math.PI;
    box(x, 0.52 * a, z + 1.41 * a, 0.56 * a, 1.04 * a, 0.04 * a, ink);
    for (let i of [-1, 1]) box(x + 0.73 * i * a, 0.87 * a, z + 1.41 * a, 0.36 * a, 0.52 * a, 0.06 * a, teal);
    for (let j = -1.2; j <= 1.21; j += 0.48)
      box(
        x + 1.1 * a,
        (glass ? 0.8 : 0.95) * a,
        z + j * a,
        0.035 * a,
        (glass ? 1.6 : 0.62) * a,
        glass ? 0.05 * a : 0.32 * a,
        glass ? white : ink,
      );
  }
  function pin(x: number, z: number) {
    disk(x, 1.15, z, 0.04, 0.04, 2.2, ink);
    tor(x, 2.7, z, 0.51, 0.21, tone).rotation.y = 0.62;
    disk(x, 2.2, z, 0.35, 0, 0.72, tone);
    disk(x, 2.7, z, 0.29, 0.29, 0.14, white).rotation.set(Math.PI / 2, 0.62, 0);
    for (let j = 1; j <= 3; j++) tor(x, 0.045, z, 0.42 * j, 0.034, tone).rotation.x = Math.PI / 2;
  }
  function hub(x: number, z: number) {
    box(x, 0.15, z, 1.15, 0.3, 1, ink);
    box(x, 0.36, z, 1.16, 0.12, 1.01, tone);
    box(x, 0.5, z, 1.14, 0.19, 1, steel);
    for (let i = 0; i < 9; i++) box(x - 0.46 + i * 0.112, 0.5, z + 0.509, 0.065, 0.12, 0.02, ink);
  }
  function notebook(x: number, y: number, z: number, w: number, d: number, c: T.ColorRepresentation) {
    box(x, y, z, w, 0.49, d, white);
    for (let i of [-1, 1]) box(x, y + i * 0.285, z, w + 0.15, 0.095, d + 0.12, c);
    box(x - w / 2, y, z, 0.16, 0.58, d + 0.1, c);
    box(x, y + 0.345, z - 0.9, w * 0.65, 0.02, 0.08, white);
    box(x, y + 0.345, z - 0.64, w * 0.32, 0.02, 0.08, white);
    box(x + w * 0.25, y, z + d / 2, 0.27, 0.05, 0.6, tone);
  }
  box(0, -0.56, 0, 10, 0.24, 8.5, ink);
  box(0, -0.37, 0, 9.96, 0.14, 8.46, tone);
  box(0, -0.17, 0, 10, 0.34, 8.5, new T.Color(0xd4dbd9).lerp(new T.Color(accent.dark), 0.25));
  if (['defense', 'agriculture', 'homesteading'].includes(name)) {
    for (let i = 0; i < 4; i++) {
      box(
        -2 - i * 0.4,
        i * 0.24 + 0.12,
        -2.85 - i * 0.2,
        6 - i * 0.8,
        0.25,
        2.8 - i * 0.4,
        [0xb1c5c4, 0x93adab, 0x839d98, 0x7a928f][i],
      );
    }
    for (let [x, z, f] of [
      [-4, -3, 2.1],
      [-3, -3, 2.4],
      [-4, -1.5, 1.6],
      [-4.5, 0.2, 1.2],
      [4.1, -3.4, 1.4],
      [3.3, -3, 1.1],
      [4.1, -2, 1.2],
      [-4.1, 3.35, 0.86],
    ])
      tree(x, z, f);
    box(0, 0.02, 2.3, 10, 0.03, 0.58, white);
    box(0.4, 0.02, 0, 0.65, 0.04, 8.5, white);
    for (let i = 0; i < 24; i++) box(-4.8 + i * 0.413, 0.046, 2.28, 0.2, 0.016, 0.034, steel);
    if (name === 'defense') {
      box(-1.1, 0.031, 0, 0.83, 0.035, 8.5, teal);
      box(-1.1, 0.11, 2.3, 1.5, 0.12, 0.74, steel);
      hut(2, -1, 0.8);
      hut(-3, 0.65, 0.65);
      pin(2.5, 1);
      pin(-2.3, 3.16);
      hub(4, 3.3);
    } else {
      hut(-2, 0.25, 1.04, name === 'agriculture');
      hut(2.3, -1.32, 0.79, name === 'homesteading');
      if (name === 'homesteading') {
        box(-2.8, 2.38, -0.52, 0.42, 1.13, 0.48, steel);
        tree(-3.89, 1.37, 1.1);
      }
      for (let j = 0; j < 3; j++)
        for (let i = 0; i < 11; i++) {
          let x = 0.98 + i * 0.36,
            z = 0.42 + j * 0.54;
          box(x, 0.08, z, 0.35, 0.14, 0.45, steel);
          disk(x, 0.31, z, 0.13, 0.17, 0.4, i % 3 === 0 ? accent.light : 0x708858, 7);
        }
      for (let i = 0; i < 12; i++) box(-3 + i * 0.55, 0.29, 3.82, 0.07, 0.6, 0.07, white);
      for (let i of [0.21, 0.48]) box(0.03, i, 3.82, 6.11, 0.075, 0.055, white);
      hub(-1.07, 3.13);
      if (name === 'agriculture') pin(-3.37, 1.32);
    }
  } else {
    if (name === 'entrepreneurship') {
      for (let j = 0; j < 2; j++)
        for (let i = 0; i < 3; i++) {
          let x = -3.1 + 1.95 * i;
          box(x, j * 1.7 + 0.85, -1.7, 1.91, 1.65, 3.6, i === 1 ? tone : steel);
          box(x, j * 1.7 + 0.84, 0.13, 1.74, 1.49, 0.08, accent.dark);
          box(x, j * 1.7 + 1.07, 0.21, 0.98, 0.48, 0.04, ink);
          box(x, j * 1.7 + 1.07, 0.247, 0.85, 0.36, 0.04, white);
          box(x, j * 1.7 + 0.53, 0.23, 0.66, 0.1, 0.18, ink);
        }
      for (let i = 0; i < 6; i++)
        box(2 + i * 0.36, 1.25, -1.8, 0.33, 2.49, 2.6, [ink, tone, teal, steel, ink, tone][i]).rotation.z = -0.1;
      hub(3.56, 2.9);
      notebook(-1.62, 0.36, 2.34, 3.65, 2.69, tone);
    } else if (name === 'home-education') {
      for (let i = 0; i < 4; i++) notebook(-2.45, 0.36 + i * 0.7, 0.5, 3.2, 5, [ink, tone, steel, teal][i]);
      box(1.25, 2.74, -2.38, 5.9, 3.65, 0.3, ink);
      box(1.25, 2.74, -2.18, 5.6, 3.36, 0.11, teal);
      for (let i = 0; i < 4; i++) box(0.21, 3.68 - i * 0.48, -2.11, 2.5 - (i % 2) * 0.7, 0.1, 0.08, white);
      tor(2.8, 2.8, -2.08, 0.9, 0.08, accent.dark);
      box(2.6, 2.7, -2.01, 0.5, 0.12, 0.1, white).rotation.z = -0.8;
      box(3, 2.83, -2.01, 0.9, 0.12, 0.1, white).rotation.z = 0.86;
      box(1.25, 0.63, -2.38, 0.57, 1.4, 0.34, steel);
      box(1.25, 0.1, -2.38, 2.1, 0.2, 1.15, ink);
      hub(3.8, 0.8);
      notebook(1.81, 0.36, 2.25, 3.97, 2.93, tone);
    } else {
      for (let i = 0; i < (name === 'learn' ? 5 : 2); i++)
        notebook(-1.7 + (i % 2) * 0.4, 0.36 + i * 0.7, 0, 4.62, 6.1, [teal, tone, steel, ink, tone][i]);
      const ax = 2.38;
      disk(ax, 1.91, -1.6, 1.83, 1.83, 0.9, ink).rotation.x = Math.PI / 2;
      disk(ax, 1.91, -1.1, 1.68, 1.68, 0.16, white).rotation.x = Math.PI / 2;
      for (let i = 0; i < 12; i++)
        box(
          ax + Math.sin(i * 0.524) * 1.42,
          1.91 + 1.42 * Math.cos(i * 0.524),
          -0.99,
          0.07,
          0.26,
          0.1,
          ink,
        ).rotation.z = -i * 0.524;
      box(ax - 0.37, 2.23, -0.93, 0.11, 1, 0.085, ink).rotation.z = 0.84;
      box(ax + 0.48, 2.29, -0.87, 0.09, 1.24, 0.11, tone).rotation.z = -0.91;
      disk(ax, 1.91, -0.79, 0.12, 0.12, 0.1, tone).rotation.x = Math.PI / 2;
      box(ax, 0.16, -1.61, 2.6, 0.31, 0.85, ink);
      hub(ax + 1, 2.65);
      disk(1.23, 0.15, 1, 0.12, 0.12, 4.75, steel).rotation.x = Math.PI / 2;
      disk(1.23, 0.15, 3.6, 0, 0.12, 0.42, ink).rotation.x = Math.PI / 2;
    }
  }

  // Bake each colour group once so the greenhouse and its surrounding trees
  // don't cost a draw call per leaf, roof panel or fence post as the camera pans.
  for (const [color, parts] of groups) {
    const geometry = mergeGeometries(
      parts.map(({ obj, geo }) => {
        obj.updateMatrix();
        return geo.applyMatrix4(obj.matrix);
      }),
    );
    const mesh = new T.Mesh(geometry, new T.MeshStandardMaterial({ color, roughness: 0.65 }));
    mesh.castShadow = mesh.receiveShadow = true;
    s.add(mesh);
  }
  return { scene: s, camera: cam };
}

export function mountMiniature(canvas: HTMLCanvasElement, enabled: MediaQueryList) {
  const name = canvas.dataset.scene as keyof typeof fieldColors | 'learn';
  const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true });
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.shadowMap.needsUpdate = true;
  const { scene, camera } = build(name);
  let visible = false,
    frame = 0,
    pan = 0,
    yaw = 0,
    last = 0;
  const render = (time: number) => {
    frame = 0;
    if (!visible || !enabled.matches || document.hidden || renderer.getContext().isContextLost()) return;
    const rect = canvas.getBoundingClientRect();
    // Same perspective at rest. Scrolling reveals the other side of the object.
    const scroll = (innerHeight / 2 - rect.top - rect.height / 2) / (innerHeight + rect.height);
    yaw += (pan - yaw) * (1 - Math.exp(-Math.min(60, time - last) / 80));
    last = time;
    const angle = Math.atan2(10, 14) + scroll * 0.87 + yaw;
    camera.position.set(
      Math.hypot(10, 14) * Math.sin(angle),
      12 + scroll * 5,
      Math.hypot(10, 14) * Math.cos(angle),
    );
    camera.lookAt(0, 0.85, 0);
    renderer.render(scene, camera);
    canvas.dataset.ready = 'true';
    if (Math.abs(yaw - pan) > 0.001) requestDraw();
  };
  function requestDraw() {
    if (visible && enabled.matches && !frame) frame = requestAnimationFrame(render);
  }
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    requestDraw();
  }).observe(canvas);
  new ResizeObserver(() => {
    const width = Math.min(canvas.clientWidth * devicePixelRatio, 1240);
    renderer.setSize(width, (width * 17) / 22, false);
    requestDraw();
  }).observe(canvas);
  canvas.addEventListener('pointermove', (e) => {
    if (e.pointerType === 'mouse') {
      pan = (e.offsetX / canvas.clientWidth - 0.5) * 0.65;
      requestDraw();
    }
  });
  canvas.addEventListener('pointerleave', () => {
    pan = 0;
    requestDraw();
  });
  canvas.addEventListener('webglcontextlost', () => {
    delete canvas.dataset.ready;
  });
  canvas.addEventListener('webglcontextrestored', () => {
    renderer.shadowMap.needsUpdate = true;
    requestDraw();
  });
  window.addEventListener('scroll', requestDraw, { passive: true });
  document.addEventListener('visibilitychange', requestDraw);
  enabled.addEventListener('change', requestDraw);
}
