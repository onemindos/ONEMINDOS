// SPDX-License-Identifier: Apache-2.0
// The Contour wallpaper as a real landscape: a height field drawn as map contour lines in 3D
// (three.js, MIT). It is decoration behind the home hero, loaded after the page is usable, and
// never runs for visitors who ask for reduced motion or reduced data (see Terrain.astro).
// The colours are the Contour wallpaper's own, per look.
import { Color, Mesh, PerspectiveCamera, PlaneGeometry, Scene, ShaderMaterial, WebGLRenderer } from 'three';

export type TerrainColors = Record<string, { base: string; line: string; hot: string }>;

const NOISE = /* glsl */ `
  uniform vec2 uOffset;
  float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
  float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p), u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
  }
  float height(vec2 p) {
    p = p * 0.085 + uOffset;
    float a = 0.5, s = 0.0;
    for (int i = 0; i < 4; i++) { s += a * noise(p); p = p * 2.03 + 7.1; a *= 0.5; }
    return s;
  }
`;
const VERTEX = /* glsl */ `
  ${NOISE}
  uniform float uAmp;
  varying vec2 vGround;
  varying float vDist;
  void main() {
    vGround = position.xz;
    vec4 mv = modelViewMatrix * vec4(position.x, height(position.xz) * uAmp, position.z, 1.0);
    vDist = length(mv.xyz);
    gl_Position = projectionMatrix * mv;
  }
`;
const FRAGMENT = /* glsl */ `
  ${NOISE}
  uniform vec3 uBase, uLine, uHot;
  uniform float uLines, uNear, uFar;
  varying vec2 vGround;
  varying float vDist;
  void main() {
    float h = height(vGround);
    float f = h * uLines;
    float w = fwidth(f);
    float line = 1.0 - smoothstep(0.7, 1.7, abs(fract(f - 0.5) - 0.5) / max(w, 0.0001));
    line *= 1.0 - smoothstep(0.3, 0.7, w); // no shimmer where lines are closer than a pixel
    float hot = 1.0 - step(0.5, abs(mod(floor(f + 0.5), 6.0) - 3.0));
    float near = 1.0 - smoothstep(uNear, uFar, vDist);
    vec3 col = mix(uBase, uLine, 0.22 * h * near);
    col = mix(col, mix(uLine, uHot, hot), line * near);
    gl_FragColor = vec4(col, 1.0);
    #include <colorspace_fragment>
  }
`;

export function startTerrain(canvas: HTMLCanvasElement, colors: TerrainColors): void {
  const host = canvas.parentElement;
  if (!host) return;
  let renderer: WebGLRenderer;
  try {
    renderer = new WebGLRenderer({ canvas, antialias: true, powerPreference: 'low-power' });
  } catch {
    return; // no WebGL: the flat wallpaper stays
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
  const scene = new Scene();
  const camera = new PerspectiveCamera(38, 1, 0.1, 120);
  const uniforms = {
    uOffset: { value: [0, 0] as [number, number] },
    uAmp: { value: 7.5 },
    uLines: { value: 26 },
    uNear: { value: 16 },
    uFar: { value: 58 },
    uBase: { value: new Color() },
    uLine: { value: new Color() },
    uHot: { value: new Color() },
  };
  const ground = new PlaneGeometry(120, 90, 220, 160).rotateX(-Math.PI / 2);
  scene.add(new Mesh(ground, new ShaderMaterial({ uniforms, vertexShader: VERTEX, fragmentShader: FRAGMENT })));

  const root = document.documentElement;
  let active = false;
  let inView = true;
  let frame = 0;
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const pointer = { x: 0, y: 0, tx: 0, ty: 0 };

  function size() {
    const { clientWidth: w, clientHeight: h } = host!;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    schedule();
  }
  function draw() {
    frame = 0;
    const pan = Math.min(1,scrollY / Math.max(1, host!.clientHeight));
    uniforms.uOffset.value[1] = -.12 * pan;
    pointer.x += (pointer.tx - pointer.x) * 0.04;
    pointer.y += (pointer.ty - pointer.y) * 0.04;
    camera.position.set(6 + pointer.x * 2.2, 13.5 - pointer.y * 1.2, 26);
    camera.lookAt(9 + pointer.x * 0.8, 1.5, -6);
    renderer.render(scene, camera);
    if (!canvas.dataset.ready) canvas.dataset.ready = 'true';
    if (Math.abs(pointer.x-pointer.tx)+Math.abs(pointer.y-pointer.ty) > .005) schedule();
  }
  function schedule() {
    if (!reduced.matches && !frame && active && inView && !document.hidden) frame = requestAnimationFrame(draw);
  }
  function look() {
    const c = colors[root.dataset.look ?? ''];
    active = Boolean(c);
    if (!c) {
      delete canvas.dataset.ready; // another look: its own wallpaper shows instead
      return;
    }
    uniforms.uBase.value.set(c.base);
    uniforms.uLine.value.set(c.line);
    uniforms.uHot.value.set(c.hot);
    renderer.setClearColor(c.base);
    schedule();
  }

  new ResizeObserver(size).observe(host);
  new IntersectionObserver(([entry]) => {
    inView = Boolean(entry?.isIntersecting);
    schedule();
  }).observe(host);
  new MutationObserver(look).observe(root, { attributes: true, attributeFilter: ['data-look'] });
  document.addEventListener('visibilitychange', () => {
    schedule();
  });
  reduced.addEventListener('change', () => {
    if (reduced.matches) delete canvas.dataset.ready;
    else schedule();
  });
  window.addEventListener('scroll', schedule, { passive: true });
  host.addEventListener('pointermove', (event) => {
    const box = host.getBoundingClientRect();
    pointer.tx = (event.clientX - box.left) / box.width - 0.5;
    pointer.ty = (event.clientY - box.top) / box.height - 0.5;
    schedule();
  });
  size();
  look();
}
