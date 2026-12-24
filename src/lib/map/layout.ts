import { zoomIdentity, type ZoomTransform } from 'd3-zoom';
import type { Entry, Place } from '../diary';

export type Mapped = Entry & { location: Place };
export type Pin = {
  x: number; y: number;
  dx: number; dy: number;
  entries: Mapped[];
};

// Same Miller projection as scripts/map_data.py.
export function project(lat: number) {
  return -Math.asinh(Math.tan(lat * Math.PI / 225)) * 225 / Math.PI;
}

export function worldScale(w: number, h: number) {
  return Math.min((w - 30) / 360, h / (project(-62) - project(82)));
}

export function frame(entries: Mapped[], w: number, h: number) {
  const world = worldScale(w, h);
  if (!entries.length) return zoomIdentity.translate(w / 2, h / 2 + 12 * world).scale(world);
  const xs = entries.map(e => e.location.lng);
  const ys = entries.map(e => project(e.location.lat));
  const left = Math.min(...xs), right = Math.max(...xs);
  const top = Math.min(...ys), bottom = Math.max(...ys);
  const k = Math.max(world, Math.min(w * (w < 650 ? .56 : .49) / (right - left),
    h * .43 / (bottom - top), Math.max(80, Math.min(120, h * .13))));
  return zoomIdentity.translate(w / 2, h / 2 + Math.min(h * .09, 50))
    .scale(k).translate(-(left + right) / 2, -(top + bottom) / 2);
}

// Anchor each stack at its newest entry. Try positions around the anchor to
// keep neighboring photos separate before combining any more into a stack.
export function layout(entries: Mapped[], t: ZoomTransform, size: number, w: number, h: number) {
  const groups: Pin[] = [];
  for (const entry of entries) {
    const x = t.applyX(entry.location.lng), y = t.applyY(project(entry.location.lat));
    if (x < -size || x > w + size || y < -size || y > h + size) continue;
    const group = groups.find(p => Math.hypot(p.x - x, p.y - y) < size * .42);
    if (group) group.entries.push(entry);
    else groups.push({ x, y, dx: 0, dy: 0, entries: [entry] });
  }
  const pins: Pin[] = [];
  const offsets = [[0, -.77], [1, -.52], [-1, -.52], [0, .77], [1, .64], [-1, .64]];
  for (const pin of groups.sort((a, b) => a.y - b.y)) {
    const available = offsets.filter(([ox, oy]) => {
      const x = pin.x + ox * size, y = pin.y + oy * size;
      return !pins.some(p => Math.abs(x - p.x - p.dx) < size * 1.16 && Math.abs(y - p.y - p.dy) < size * 1.14)
        && !groups.some(p => Math.abs(x - p.x) < size * .6 && Math.abs(y - p.y) < size * .61);
    });
    const margin = size * .58;
    const offset = available.find(([ox, oy]) => {
      const x = pin.x + ox * size, y = pin.y + oy * size;
      return x > margin && x < w - margin && y > margin && y < h - margin &&
        !(x < 290 + margin && y < 72 + margin) && !(x > w - 80 - margin && y > h - 172 - margin);
    }) ?? available[0];
    if (offset || !pins.length) {
      pin.dx = (offset?.[0] ?? 0) * size;
      pin.dy = (offset?.[1] ?? -.77) * size;
      pins.push(pin);
    } else {
      const distance = (p: Pin) => Math.hypot(p.x - pin.x, p.y - pin.y);
      const nearest = pins.reduce((a, b) => distance(a) < distance(b) ? a : b);
      nearest.entries.push(...pin.entries);
    }
  }
  return pins;
}
