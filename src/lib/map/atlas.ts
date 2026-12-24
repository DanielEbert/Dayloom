import type { ZoomTransform } from 'd3-zoom';
import { project, type Pin, type PreviewBox } from './layout';

type Shape = [left: number, top: number, right: number, bottom: number, path: string];
type Label = [name: string, lng: number, lat: number, rank: number];
type World = {
  land: Shape[]; lakes: Shape[]; borders: Shape[]; rivers: Shape[];
  countries: Label[]; towns: Label[];
  ranges: [number, number, number][];
};
export type Atlas = { world: World; relief: HTMLImageElement; peaks: HTMLImageElement; grove: HTMLImageElement };

let cached: Atlas | undefined;
export async function loadAtlas() {
  if (cached) return cached;
  const relief = new Image(), peaks = new Image(), grove = new Image();
  relief.src = '/atlas/relief.webp';
  peaks.src = '/atlas/peaks.svg';
  grove.src = '/atlas/grove.svg';
  const response = await fetch('/atlas/world.json.gz');
  if (!response.ok) throw new Error('Map unavailable');
  // Some static servers set Content-Encoding for .gz files, others do not.
  const bytes = await response.arrayBuffer();
  const json = new Uint8Array(bytes)[0] === 31
    ? new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')))
    : new Response(bytes);
  const [world] = await Promise.all([json.json() as Promise<World>, relief.decode(), peaks.decode(), grove.decode()]);
  cached = { world, relief, peaks, grove };
  return cached;
}

const paths = new WeakMap<Shape, Path2D>();
const tiles = new Map<string, HTMLImageElement>();

export function paint(canvas: HTMLCanvasElement, { world, relief, peaks, grove }: Atlas, t: ZoomTransform,
  w: number, h: number, pins: Pin[], box: PreviewBox | undefined, redraw: () => void) {
  const ctx = canvas.getContext('2d')!;
  const ratio = Math.min(devicePixelRatio, 2);
  if (canvas.width !== Math.round(w * ratio)) canvas.width = Math.round(w * ratio);
  if (canvas.height !== Math.round(h * ratio)) canvas.height = Math.round(h * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.fillStyle = '#bcdedc';
  ctx.fillRect(0, 0, w, h);
  const left = t.invertX(0), right = t.invertX(w), top = t.invertY(0), bottom = t.invertY(h);
  const k = t.k, level = Math.log2(k * 360 / 256);
  function visible(shapes: Shape[]) {
    const result = new Path2D();
    for (const shape of shapes) {
      const [x0, y0, x1, y1, d] = shape;
      if (x1 < left || x0 > right || y1 < top || y0 > bottom) continue;
      if (Math.max(x1 - x0, y1 - y0) * k < .9) continue;
      if (!paths.has(shape)) paths.set(shape, new Path2D(d));
      result.addPath(paths.get(shape)!);
    }
    return result;
  }
  const px = 1000 / k;
  ctx.save();
  ctx.translate(t.x, t.y);
  ctx.scale(1 / px, 1 / px);
  ctx.lineJoin = ctx.lineCap = 'round';
  const land = visible(world.land);
  ctx.strokeStyle = '#d1e8df';
  ctx.lineWidth = 6 * px;
  ctx.stroke(land);
  ctx.save();
  ctx.clip(land);
  const pole = project(-90) * 1000;
  ctx.drawImage(relief, -180000, -pole, 360000, 2 * pole);
  // Only decode high-resolution relief where it is visible.
  const visibleTiles = new Set<string>();
  const tileHeight = pole / 2;
  if (k > 24) {
    for (let x = 0; x < 8; x++) {
      const tx = (x - 4) * 45;
      if (tx + 45 < left || tx > right) continue;
      for (let y = 0; y < 4; y++) {
        const ty = (y - 2) * tileHeight;
        if (ty + tileHeight < top * 1000 || ty > bottom * 1000) continue;
        const key = `${x}-${y}`;
        visibleTiles.add(key);
        let tile = tiles.get(key);
        if (!tile) {
          tile = new Image();
          tile.src = `/atlas/${key}.webp`;
          tiles.set(key, tile);
        }
        if (tile.complete && tile.naturalWidth) ctx.drawImage(tile, tx * 1000, ty, 45000, tileHeight);
        else tile.onload = () => { tile.onload = null; redraw(); };
      }
    }
  }
  for (const key of tiles.keys()) if (!visibleTiles.has(key)) tiles.delete(key);
  ctx.restore();
  ctx.strokeStyle = '#8cb2ab';
  ctx.lineWidth = .85 * px;
  ctx.stroke(land);
  if (level > 4) {
    ctx.strokeStyle = '#86b8bbaa';
    ctx.lineWidth = Math.min(2, (level - 4) * .55) * px;
    ctx.stroke(visible(world.rivers));
  }
  const borders = visible(world.borders);
  ctx.lineWidth = 2.8 * px;
  ctx.strokeStyle = '#fffdf396';
  ctx.stroke(borders);
  ctx.strokeStyle = '#998e78c2';
  ctx.lineWidth = 1.1 * px;
  ctx.setLineDash([3.2 * px, 3.2 * px]);
  ctx.stroke(borders);
  ctx.fillStyle = '#9acace';
  ctx.fill(visible(world.lakes));
  ctx.restore();

  // Give visited places priority over the general atlas labels.
  const occupied = pins.map(p => [p.x, p.y, 19, 19]);
  if (box) occupied.push([box.x + box.width / 2, box.y + box.height / 2, box.width / 2 + 9, box.height / 2 + 6]);
  occupied.push([140, 40, 155, 39], [w - 60, 65, 50, 57], [w - 44, h - 92, 40, 94], [93, h - 43, 102, 36]);
  occupied.push([w / 2, h - 43, w < 590 ? 80 : 135, 37]);
  const overlaps = (x: number, y: number, width: number, height: number) =>
    occupied.some(([a, b, rx, ry]) => Math.abs(x - a) < rx + width && Math.abs(y - b) < ry + height);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.lineJoin = 'round';
  ctx.letterSpacing = '0px';
  ctx.font = `680 ${w < 650 ? 13 : 15}px "DM Sans Variable", sans-serif`;
  ctx.strokeStyle = '#fffdf1e8';
  ctx.lineWidth = 4;
  ctx.fillStyle = '#43372b';
  for (const { x, y, entries } of pins) {
    const place = entries[0].location;
    if (x < 0 || x > w || y < 0 || y > h || !place.country || (entries.length > 1 && level < 4.5)) continue;
    const text = place.name;
    const half = ctx.measureText(text).width / 2;
    const gap = entries.length === 1 ? 17 : 24;
    const anchors = [[x + gap + half, y], [x - gap - half, y], [x, y - gap - 7], [x, y + gap + 7]];
    const anchor = anchors.find(([cx, cy]) => cx - half > 4 && cx + half < w - 4
      && cy > 12 && cy < h - 12 && !overlaps(cx, cy, half - 3, 5));
    if (!anchor) continue;
    const [cx, cy] = anchor;
    occupied.push([cx, cy, half + 10, 13]);
    ctx.strokeText(text, cx, cy);
    ctx.fillText(text, cx, cy);
  }
  ctx.font = 'italic 16px Georgia, serif';
  ctx.fillStyle = '#527e83';
  ctx.letterSpacing = '2px';
  if (level < 4.5) {
    for (const [ocean, lng, lat] of oceans) {
      const x = t.applyX(lng), y = t.applyY(project(lat));
      const width = ctx.measureText(ocean).width / 2;
      if (!overlaps(x, y, width, 15) && k * 22 > width && x - width > 0 && x + width < w) {
        ctx.fillText(ocean, x, y);
        occupied.push([x, y, width, 14]);
      }
    }
  }
  for (const country of [true, false]) {
    const labels = country ? world.countries : world.towns;
    const font = country ? Math.min(17, 10 + level) : 13;
    ctx.font = country ? `500 ${font}px "Newsreader Variable", Georgia, serif`
      : `500 ${font}px "DM Sans Variable", sans-serif`;
    ctx.letterSpacing = country ? '2.5px' : '0px';
    ctx.strokeStyle = '#faf8eaba';
    ctx.lineWidth = 3;
    for (const [name, lng, lat, rank] of labels) {
      if (rank > level - (country ? .45 : .65)) break;
      if (country ? level > 8 : level < 4.5) break;
      const x = t.applyX(lng), y = t.applyY(project(lat));
      if (x > w || x < 0 || y > h || y < 0) continue;
      const text = country ? name.toUpperCase() : name;
      const half = ctx.measureText(text).width / 2;
      const candidates = country && rank < 4
        ? [[x, y], [x + half, y - 22], [x, y - 27], [x + half, y + 10]]
        : [[country ? x : x + half + 7, y]];
      const anchor = candidates.find(([xx, yy]) => xx - half > 4 && xx + half < w - 4
        && yy > 10 && yy < h - 10 && !overlaps(xx, yy, half + 7, 10));
      if (!anchor) continue;
      const [cx, cy] = anchor;
      occupied.push([cx, cy, half + 13, country ? 17 : 12]);
      ctx.fillStyle = country ? '#716c55' : '#656452';
      ctx.strokeText(text, cx, cy + 1);
      ctx.fillText(text, cx, cy + 1);
      if (!country) {
        ctx.beginPath();
        ctx.arc(x, y, 2.3, 0, 2 * Math.PI);
        ctx.stroke();
        ctx.fill();
      }
    }
  }
  if (level < 4 || level > 8) return;
  ctx.save();
  ctx.globalAlpha = .77;
  for (const [lng, lat, rank] of world.ranges) {
    const x = t.applyX(lng), y = t.applyY(project(lat));
    if (rank > level || x < 0 || x > w || y < 0 || y > h) continue;
    const mountain = rank < 5;
    const width = mountain ? 78 : 37, height = mountain ? 40 : 26;
    if (overlaps(x, y, width / 2, height / 2)) continue;
    ctx.drawImage(mountain ? peaks : grove, x - width / 2, y - height / 2, width, height);
    occupied.push([x, y, 80, 56]);
  }
  ctx.restore();
}

const oceans: [string, number, number][] = [
  ['Pacific Ocean', -137, -9], ['Atlantic Ocean', -30, 18], ['Indian Ocean', 76, -24],
  ['Pacific Ocean', 154, 11], ['Atlantic Ocean', -15, -29]
];
