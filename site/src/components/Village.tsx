// SPDX-License-Identifier: Apache-2.0
// Project the model once. SVG keeps the scene sharp on phones without a GPU
// render loop. Local coordinates are [east, elevation, south].
import { OrthographicCamera, Vector3 } from 'three';
import { memo } from 'react';

type Point = [number, number, number];
const camera = new OrthographicCamera(-1, 1, 1, -1, .1, 100);
camera.position.set(4, 4, 6);
camera.lookAt(0, 0, 0);
camera.updateMatrixWorld();
function project(...p: Point) {
  const { x, y } = new Vector3(...p).project(camera);
  return [x, -y].map(n => Math.round(n * 100) / 100).join(' ');
}
function face(fill: string, ...points: Point[]) {
  return <polygon fill={fill} points={points.map(p => project(...p)).join(' ')}/>;
}
function slab(w: number, d: number, y: number, h: number, palette: string[]) {
  const t = y + h;
  return <>
    {face(palette[0], [-w,t,d],[w,t,d],[w,y,d],[-w,y,d])}
    {face(palette[1], [w,t,d],[w,t,-d],[w,y,-d],[w,y,d])}
    {face(palette[2], [-w,t,-d],[w,t,-d],[w,t,d],[-w,t,d])}
  </>;
}

const Cabin = memo(function Cabin({ glass = false }: { glass?: boolean }) {
  const walls = glass ? ['#76b8ae','#367f81','#b5ede6'] : ['#ede1c8','#968d82','#fdeed5'];
  return <>
    {slab(34, 43, 0, 42, walls)}
    {face(walls[0], [-34,42,43],[34,42,43],[0,75,43])}
    {face('#313e4c', [-39,38,48],[0,77,48],[0,77,-48],[-39,38,-48])}
    {face(glass ? '#abeee7' : '#577380', [39,38,48],[0,77,48],[0,77,-48],[39,38,-48])}
    <path d={[-48,-36,-24,-12,0,12,24,36,48].map(z =>
      'M'+project(0,77,z)+'L'+project(39,38,z)).join('')} stroke="#243943" opacity=".55"/>
    {face('#263c48', [-9,0,43],[9,0,43],[9,29,43],[-9,29,43])}
    {[-28,16].map(x => <g key={x}>{face('#ffba56',[x,12,43],[x+12,12,43],[x+12,29,43],[x,29,43])}</g>)}
    {[-36,-16,4,24].map(z => <g key={z}>{face('#ffcf88',[34,10,z],[34,10,z+12],[34,30,z+12],[34,30,z])}</g>)}
  </>;
});

const Grove = memo(function Grove() {
  return <>{[[48,-48,1.2],[-58,-21,.8],[-56,9,1],[61,-19,.75],[57,43,.56]].map(([x,z,s]) =>
    <g key={x} transform={`translate(${project(x,0,z)}) scale(${s})`}>
      {slab(2,2,0,15,['#794f31','#4b4230','#865839'])}
      {[0,14].map(y => <g key={y}>
        {face('#338278',[-15,9+y,15],[15,9+y,15],[0,51+y,0])}
        {face('#134c4a',[15,9+y,15],[15,9+y,-15],[0,51+y,0])}
        {face('#54a392',[-15,9+y,15],[-15,9+y,-15],[0,51+y,0])}
      </g>)}
    </g>
  )}</>;
});

export function Village({ scale }: { scale: number }) {
  return (
    <svg className="village" viewBox="-330 -224 660 440" aria-hidden="true" data-scale={scale}>
      <defs>
        <pattern id="land-grid" width="24" height="24" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1.2" fill="currentColor" opacity=".4"/>
        </pattern>
      </defs>
      <rect x="-330" y="-224" width="660" height="440" fill="url(#land-grid)"/>
      <g className="land">
        {[[0,-210,2],[-210,0,2],[0,0,0],[210,0,2],[0,210,1]].map(([x,z,level]) => (
          <g key={x+','+z} className={scale >= level ? 'plot' : 'plot dormant'}>
            {level > 0 && <path d={'M0 0L'+project(x,0,z)} stroke="currentColor" strokeWidth="3" strokeDasharray="7 5"/>}
            <g transform={`translate(${project(x,0,z)})`}>
              {slab(78,78,-17,17,['#497370','#315457','#94c4aa'])}
              {slab(78,78,-6,6,['#699887','#4f8679','#9ecdb0'])}
              {face('#edd9ae',[-9,0,43],[9,0,43],[9,0,78],[-9,0,78])}
              <Grove/>
              <Cabin glass={level === 1}/>
              {level === 0 && <g transform={`translate(${project(-31,0,59)})`}>
                {slab(13,11,0,9,['#12232b','#213b46','#50626a'])}
                {slab(13,11,9,3,['#76fff4','#34e3d1','#ecfaf8'])}
                {slab(13,11,12,5,['#213b46','#14282c','#526772'])}
              </g>}
            </g>
          </g>
        ))}
      </g>
    </svg>
  );
}
