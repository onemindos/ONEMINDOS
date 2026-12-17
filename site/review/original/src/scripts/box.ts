// SPDX-License-Identifier: Apache-2.0
import { PRODUCT_NAME } from '../brand.mjs';

// An exploded explanation of software responsibilities, not a hardware blueprint.
import {
  AmbientLight, CanvasTexture, DirectionalLight, ExtrudeGeometry, Group,
  Mesh, MeshBasicMaterial, MeshStandardMaterial, OrthographicCamera, PlaneGeometry,
  PointLight, Scene, Shape, SRGBColorSpace, WebGLRenderer,
} from 'three';

function texture(draw: (ctx: CanvasRenderingContext2D) => void) {
  const surface = document.createElement('canvas');
  surface.width = surface.height = 1024;
  draw(surface.getContext('2d')!);
  const map = new CanvasTexture(surface);
  map.colorSpace = SRGBColorSpace;
  map.anisotropy = 4;
  return map;
}

function plate(size: number, height: number, radius: number, color: string) {
  const r = radius, d = size / 2 - .012, s = d - r;
  const shape = new Shape();
  shape.moveTo(-s,-d);
  shape.lineTo(s,-d); shape.quadraticCurveTo(d,-d,d,-s);
  shape.lineTo(d,s); shape.quadraticCurveTo(d,d,s,d);
  shape.lineTo(-s,d); shape.quadraticCurveTo(-d,d,-d,s);
  shape.lineTo(-d,-s); shape.quadraticCurveTo(-d,-d,-s,-d);
  const geo = new ExtrudeGeometry(shape, { depth: height - .024, bevelThickness: .012, bevelSize: .012, bevelSegments: 3, curveSegments: 8 });
  geo.rotateX(-Math.PI / 2);
  geo.center();
  return new Mesh(geo, new MeshStandardMaterial({ color, roughness: .45, metalness: .25 }));
}

function decal(map: CanvasTexture, width: number, height = width) {
  const m = new Mesh(new PlaneGeometry(width, height), new MeshBasicMaterial({ map, transparent: true, depthWrite: false }));
  m.rotation.x = -Math.PI / 2;
  return m;
}

function board(index: number) {
  return texture(c => {
    c.translate(512,512);
    for (let quadrant = 0; quadrant < 4; quadrant++) {
      c.rotate(Math.PI / 2);
      for (let i = -16; i <= 16; i++) {
        const x = i * 9, y = -186 - Math.abs(i) * 5;
        c.strokeStyle = i % 4 === 0 ? '#fff4ed' : ['#65c8cc','#b0d3e9','#d9e7ed','#b3bdbd'][index];
        c.lineWidth = i % 4 === 0 ? 5 : 2;
        c.beginPath(); c.moveTo(x,-135); c.lineTo(x,y); c.lineTo(x*2,y-Math.abs(x)); c.lineTo(x*2,-435); c.stroke();
        c.fillStyle = c.strokeStyle;
        c.fillRect(x*2-4,-440,8,15);
      }
      // Packages, contacts and mounting screws.
      for (let i=0;i<4;i++) {
        const x=305+i%2*74, y=-350+Math.floor(i/2)*107;
        c.fillStyle='#141a20'; c.fillRect(x,y,61,85);
        c.strokeStyle='#8a9199'; c.lineWidth=2; c.strokeRect(x,y,61,85);
        c.fillStyle='#e6ebf0';
        for(let j=0;j<7;j++) c.fillRect(x-5,y+7+j*11,9,4);
      }
      c.beginPath(); c.arc(423,-423,17,0,7); c.fill();
      c.fillStyle='#161e24'; c.fillRect(411,-426,24,6);
    }
    c.fillStyle='#1c252a'; c.fillRect(-144,-144,288,288);
    c.strokeStyle='#c5cdd6'; c.lineWidth=6; c.strokeRect(-144,-144,288,288);
    c.fillStyle='#4f606a'; c.fillRect(-110,-110,220,220);
    c.fillStyle='#151a1d';
    for(let i=0;i<15;i++) c.fillRect(-100+i*14,-100,7,200);
  });
}

export async function mountBox(canvas: HTMLCanvasElement, mark: string, reduced: MediaQueryList) {
  const context = canvas.getContext('webgl2', { alpha: true, antialias: true, powerPreference: 'low-power' });
  if (!context) return;
  const renderer = new WebGLRenderer({ canvas, context, alpha: true, antialias: true });
  const scene = new Scene(), body = new Group();
  scene.add(body, new AmbientLight(0xf3f7ff,1.45));
  const camera = new OrthographicCamera(-3.1,3.1,2.62,-2.62,.1,60);
  camera.position.set(0,6.8,13); camera.lookAt(0,0,0);
  const key = new DirectionalLight(0xffffff,3.1), edge = new DirectionalLight(0xdbeaff,4);
  key.position.set(-5,8,6); edge.position.set(6,2,-5);
  const glow = new PointLight(0x9bd5f1,3,4);
  glow.position.set(0,.2,2);
  scene.add(key,edge); body.add(glow);
  const logo = new Image(512,512);
  logo.src = mark;
  await logo.decode();
  const ink = texture(c => c.drawImage(logo,0,0,1024,1024));
  const vents = texture(c => {
    for(let i=0;i<38;i++) {
      c.fillStyle='#999da3'; c.fillRect(i*27,30,15,980);
      c.fillStyle='#080c10'; c.fillRect(i*27,0,15,932);
    }
  });
  const decks = ['#24565d','#25445b','#384854','#20272e'].map((color,i) => {
    const deck = new Group();
    body.add(deck);
    const base = plate(3.4,.125,.2,color);
    const rim = plate(3.42,.035,.2,'#b6c8d0');
    rim.position.y = -.045;
    const traces = decal(board(i),3.2);
    traces.position.y = .064;
    deck.add(base,rim,traces);
    return {deck, base, rim};
  });
  const cover = new Group();
  const cap = plate(3.58,.31,.24,'#343b41');
  const seam = plate(3.59,.04,.24,'#ced3d6');
  seam.position.y = .138;
  const face = plate(3.55,.05,.23,'#272b2f');
  face.position.y = .18;
  const polish = decal(texture(c=>{
    const g=c.createLinearGradient(0,0,850,960);
    g.addColorStop(0,'#dceaf345'); g.addColorStop(.45,'#eaf5ff05');
    g.addColorStop(.65,'#04081050'); g.addColorStop(1,'#06090d88');
    c.fillStyle=g; c.beginPath(); c.roundRect(0,0,1024,1024,74); c.fill();
    c.strokeStyle='#c0d7ec4a'; c.lineWidth=2;
    c.beginPath(); c.roundRect(15,15,994,994,64); c.stroke();
    for (let y=0;y<1000;y+=3) {
      c.fillStyle=y%2?'#ffffff07':'#00000008'; c.fillRect(32,y+16,960,1);
    }
  }),3.54);
  polish.position.y=.206;
  cover.add(polish);
  const badge = decal(ink,1.58);
  badge.position.y = .209;
  cover.add(cap,seam,face,badge);
  const floor = new Group();
  floor.add(plate(3.58,.35,.24,'#23292e'));
  const trim = plate(3.58,.035,.24,'#bcc0c5');
  trim.position.y=.15;
  floor.add(trim);
  const brand = decal(texture(c=>{
    c.fillStyle='#ffffff'; c.font='600 205px sans-serif';
    c.scale(1,4.6); c.fillText(PRODUCT_NAME,10,190,1000);
  }),1.06,.17);
  brand.position.set(-.87,-.01,1.792); brand.rotation.x=0; floor.add(brand);
  const led = plate(.23,.048,.02,'#c0fafa');
  led.material.emissive.setHex(0xa0f4fa); led.scale.z=.12;
  led.position.set(1.16,0,1.79); floor.add(led);
  for (let side=0;side<4;side++) {
    const grille = decal(vents,2.85,.17);
    grille.rotation.x=0; grille.rotation.y=side*Math.PI/2;
    grille.position.set(0,-.008,1.792).applyQuaternion(grille.quaternion);
    cover.add(grille);
    if (side !== 0) floor.add(grille.clone());
  }
  body.add(cover,floor);
  const light = texture(c=>{
    const g=c.createLinearGradient(0,0,0,1024);
    g.addColorStop(0,'#9af5ff00'); g.addColorStop(.5,'#9ae7ff71'); g.addColorStop(1,'#9af5ff00');
    c.fillStyle=g; c.fillRect(0,0,1024,1024);
    c.fillStyle='#c3e9ff'; c.fillRect(64,485,896,32);
  });
  const aura = new Group();
  for(let i=0;i<4;i++){
    const flare=decal(light,3.16,.86);
    flare.rotation.set(0,i*Math.PI/2,0);
    flare.position.set(0,0,1.79).applyQuaternion(flare.quaternion);
    aura.add(flare);
  }
  body.add(aura);
  const shadow = decal(texture(c=>{
    const g=c.createRadialGradient(512,512,100,512,512,512);
    g.addColorStop(0,'#06090dd9');g.addColorStop(1,'#06090d00');
    c.fillStyle=g;c.fillRect(0,0,1024,1024);
  }),6);
  body.add(shadow);

  // Below the fold the layers rise as the object comes into view. A manual
  // choice takes precedence, even when the reader scrolls back up.
  let reveal = !!canvas.closest('[data-lazy]') && !reduced.matches;
  const reel = canvas.closest<HTMLElement>('.reel');
  let rotation = -.65, angle = rotation, spread = reveal ? 0 : 1, target = 1, active = 1;
  let progress = 0, frame = 0, visible = false, drag: number | undefined;
  let last = 0;
  // No perpetual render loop. Draw only while moving, resizing or scrolling.
  function invalidate() {
    if (visible && !frame && !document.hidden) frame = requestAnimationFrame(draw);
  }
  function draw(time: number) {
    frame = 0;
    if (!visible) return;
    const ease = reduced.matches ? 1 : 1 - Math.exp(-Math.min(60,time-last)/91);
    last=time;
    angle += (rotation-angle)*ease;
    spread += (target-spread)*ease;
    body.rotation.y=angle+progress*(reel ? 2.6 : .65);
    body.rotation.x=progress*.09;
    body.scale.setScalar(1.02 - spread*.135);
    const gap=.145+spread*.36;
    const lift=gap*1.5+.245+spread*.27;
    cover.position.y=lift; floor.position.y=-lift;
    shadow.position.y=-lift-.21;
    decks.forEach(({deck,base,rim},i)=>{
      deck.position.y=(1.5-i)*gap+(i < active ? .18 : -.05)*spread;
      base.material.emissive.setHex(i===active ? 0x18495f : 0x000000);
      rim.material.emissive.setHex(i===active ? 0x9bddf9 : 0x000000);
      deck.scale.setScalar(1+(i===active ? .045*spread : 0));
    });
    glow.position.y=decks[active].deck.position.y;
    aura.position.y=glow.position.y;
    aura.visible=spread>.55;
    glow.intensity=spread*3.5;
    renderer.render(scene,camera);
    canvas.dataset.ready='true';
    if (Math.abs(angle-rotation)+Math.abs(target-spread)>.001) invalidate();
  }
  function scroll() {
    const top = canvas.getBoundingClientRect().top;
    const height = Math.max(canvas.clientHeight,1);
    progress = reduced.matches ? 0 : Math.min(1,Math.max(0,-top / height));
    if (reel && !reduced.matches) {
      progress = Number(reel.style.getPropertyValue('--p') || .68) - .69;
      if (reveal) {
        const p = progress + .69;
        // The housing arrives closed. Lift the decks into view for inspection.
        spread = target = Math.min(1, Math.max(0,(p-.29)*2.65));
      }
    } else if (reveal) target = reduced.matches ? 1 : Math.min(1,Math.max(0,(innerHeight-top) / (.84*height)));
    invalidate();
  }
  new ResizeObserver(()=>{
    const width=Math.min(1280, canvas.clientWidth*Math.min(devicePixelRatio,2));
    renderer.setSize(width,width*5.24/6.2,false);
    scroll();
  }).observe(canvas);
  new IntersectionObserver(([entry])=>{ visible=entry.isIntersecting; if (visible) scroll(); }).observe(canvas);
  if (reel) new MutationObserver(()=>{ if(visible) scroll(); }).observe(reel,{attributes:true,attributeFilter:['style']});
  else window.addEventListener('scroll',()=>{ if(visible) scroll(); },{passive:true});
  reduced.addEventListener('change',scroll);
  document.addEventListener('visibilitychange',invalidate);
  canvas.addEventListener('webglcontextlost',()=>{delete canvas.dataset.ready;visible=false;});
  canvas.onpointerdown = e=>{ drag=e.clientX; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = e=>{
    if (drag===undefined) return;
    rotation+=(e.clientX-drag)*.012; drag=e.clientX; invalidate();
  };
  canvas.onlostpointercapture = ()=>{drag=undefined;};
  return {
    open(value:boolean){reveal=false;target=Number(value);invalidate();},
    rotate(by:number){rotation+=by;invalidate();},
    select(layer:number){active=layer;invalidate();},
  };
}
