// SPDX-License-Identifier: Apache-2.0
import Svg, { Ellipse, G, Polygon, Polyline, Rect, Text, TSpan } from 'react-native-svg';
import { P } from '../../ui/bits';
import { EmptyState } from '../../ui/atlas';

type Shape = {
  id: string; type: string; x: number; y: number; width: number; height: number; angle: number;
  strokeColor?: string; backgroundColor?: string; strokeWidth?: number; opacity?: number;
  fontSize?: number; text?: string; points?: [number, number][]; isDeleted?: boolean; endArrowhead?: string;
};
type Scene = { elements: Shape[]; background: string };
const TYPES = new Set(['rectangle', 'diamond', 'ellipse', 'arrow', 'line', 'freedraw', 'text', 'frame']);
const COLOR = /^(#(?:[0-9a-f]{3}|[0-9a-f]{4}|[0-9a-f]{6}|[0-9a-f]{8})|transparent)$/i;
const color = (value: unknown, fallback: string) => typeof value === 'string' && COLOR.test(value) ? value : fallback;
const number = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value) && Math.abs(value) <= 1e7;

export function boardPreview(body: string): Scene | undefined {
  try {
    const board = JSON.parse(body);
    if (board?.type !== 'excalidraw' || board.version !== 2 || !Array.isArray(board.elements)) return undefined;
    const elements = board.elements.filter((shape: Shape) => shape && !shape.isDeleted
      && typeof shape.id === 'string' && TYPES.has(shape.type)
      && [shape.x, shape.y, shape.width, shape.height, shape.angle].every(number)
      && shape.width >= 0 && shape.height >= 0);
    return { elements, background: color(board.appState?.viewBackgroundColor, '#ffffff') };
  } catch {
    return undefined;
  }
}

function pointsFor(shape: Shape): [number, number][] {
  return Array.isArray(shape.points) && (shape.type === 'line' || shape.type === 'arrow' || shape.type === 'freedraw')
    ? shape.points.filter((point) => Array.isArray(point) && point.length === 2 && point.every(number)) : [];
}

function Drawing({ shape, points }: { shape: Shape; points: [number, number][] }) {
  const { type, width, height } = shape;
  const stroke = color(shape.strokeColor, '#1b1b1f');
  const style = { stroke, strokeWidth: number(shape.strokeWidth) ? Math.max(1, shape.strokeWidth) : 1,
    fill: color(shape.backgroundColor, 'transparent') };
  if (type === 'ellipse') return <Ellipse cx={width / 2} cy={height / 2} rx={width / 2} ry={height / 2} {...style} />;
  if (type === 'diamond') return <Polygon points={`${width / 2},0 ${width},${height / 2} ${width / 2},${height} 0,${height / 2}`} {...style} />;
  if (type === 'text') {
    const size = number(shape.fontSize) && shape.fontSize > 0 ? shape.fontSize : 18;
    const lines = typeof shape.text === 'string' ? shape.text.split('\n') : [];
    return <Text fill={stroke} fontSize={size} y={size}>
      {lines.map((line, index) => <TSpan x={0} dy={index ? size * 1.2 : 0} key={index}>{line}</TSpan>)}
    </Text>;
  }
  if (type === 'line' || type === 'arrow' || type === 'freedraw') {
    const end = points.at(-1);
    const previous = points.at(-2);
    return <>
      <Polyline points={points.map((point) => point.join(',')).join(' ')} {...style} fill="none" />
      {type === 'arrow' && shape.endArrowhead && end && previous
        && <ArrowTip end={end} previous={previous} stroke={stroke} />}
    </>;
  }
  return <Rect width={width} height={height} {...style} strokeDasharray={type === 'frame' ? '6 4' : undefined} />;
}

function ArrowTip({ end, previous, stroke }: { end: [number, number]; previous: [number, number]; stroke: string }) {
  const [x, y] = end;
  const angle = Math.atan2(y - previous[1], x - previous[0]);
  const size = 9;
  const wing = (offset: number) => `${x - Math.cos(angle + offset) * size},${y - Math.sin(angle + offset) * size}`;
  return <Polyline points={`${wing(-0.5)} ${x},${y} ${wing(0.5)}`}
    stroke={stroke} strokeWidth={2} fill="none" />;
}

export function BoardPreview({ body }: { body: string }) {
  const scene = boardPreview(body);
  if (!scene) return <P>This board could not be read.</P>;
  if (!scene.elements.length) return <EmptyState title="This board is empty." hint="Add shapes and notes to it on your OneMind dashboard." />;
  let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
  const drawings = scene.elements.map((shape) => {
    const { x, y, width, height, angle } = shape;
    const points = pointsFor(shape);
    const xValues = points.length ? points.map(([x]) => x) : [0, width];
    const yValues = points.length ? points.map(([, y]) => y) : [0, height];
    const xMin = Math.min(...xValues), xMax = Math.max(...xValues);
    const yMin = Math.min(...yValues), yMax = Math.max(...yValues);
    const cx = (xMin + xMax) / 2, cy = (yMin + yMax) / 2;
    const spanX = (Math.abs(Math.cos(angle)) * (xMax - xMin) + Math.abs(Math.sin(angle)) * (yMax - yMin)) / 2;
    const spanY = (Math.abs(Math.sin(angle)) * (xMax - xMin) + Math.abs(Math.cos(angle)) * (yMax - yMin)) / 2;
    left = Math.min(left, x + cx - spanX);
    right = Math.max(right, x + cx + spanX);
    top = Math.min(top, y + cy - spanY);
    bottom = Math.max(bottom, y + cy + spanY);
    return { shape, points, transform: `translate(${x} ${y}) rotate(${angle * 180 / Math.PI} ${cx} ${cy})` };
  });
  const viewBox = `${left - 12} ${top - 12} ${right - left + 24} ${bottom - top + 24}`;
  return <>
    <Svg accessibilityLabel="Board drawing" width="100%" height={300} viewBox={viewBox} style={{ backgroundColor: scene.background }}>
      {drawings.map(({ shape, points, transform }) => <G key={shape.id} transform={transform}
        opacity={number(shape.opacity) ? Math.max(0, Math.min(1, shape.opacity / 100)) : 1}>
        <Drawing shape={shape} points={points} />
      </G>)}
    </Svg>
    <P muted small>Board preview. Open the dashboard to edit.</P>
  </>;
}
