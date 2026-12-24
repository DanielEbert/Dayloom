import { zoomIdentity, type ZoomTransform } from 'd3-zoom';
import type { Entry, Place } from '../diary';

export type Mapped = Entry & { location: Place };
export type Pin = {
  x: number; y: number;
  entries: Mapped[];
};

// Same Miller projection as scripts/map_data.py.
export function project(lat: number) {
  return -Math.asinh(Math.tan(lat * Math.PI / 225)) * 225 / Math.PI;
}

export function worldScale(w: number, h: number) {
  return Math.min((w - 30) / 360, h / (project(-62) - project(82)));
}

export function frame(entries: Mapped[], w: number, h: number, maxScale = Math.max(80, Math.min(120, h * .13))) {
  const world = worldScale(w, h);
  if (!entries.length) return zoomIdentity.translate(w / 2, h / 2 + 12 * world).scale(world);
  const xs = entries.map(e => e.location.lng);
  const ys = entries.map(e => project(e.location.lat));
  const left = Math.min(...xs), right = Math.max(...xs);
  const top = Math.min(...ys), bottom = Math.max(...ys);
  const k = Math.max(world, Math.min(w * (w < 650 ? .56 : .49) / (right - left),
    h * .43 / (bottom - top), maxScale));
  return zoomIdentity.translate(w / 2, h / 2)
    .scale(k).translate(-(left + right) / 2, -(top + bottom) / 2);
}

// Keep markers at their actual coordinates. Only group places whose hit
// areas would overlap at the current zoom.
export function layout(entries: Mapped[], t: ZoomTransform, w: number, h: number) {
  const groups: Pin[] = [];
  const spacing = w < 650 ? 44 : 38;
  for (const entry of entries) {
    const x = t.applyX(entry.location.lng), y = t.applyY(project(entry.location.lat));
    if (x < -spacing || x > w + spacing || y < -spacing || y > h + spacing) continue;
    let group: Pin | undefined;
    let nearest = spacing;
    for (const candidate of groups) {
      const distance = Math.hypot(candidate.x - x, candidate.y - y);
      if (distance < nearest) {
        group = candidate;
        nearest = distance;
      }
    }
    if (group) group.entries.push(entry);
    else groups.push({ x, y, entries: [entry] });
  }
  return groups;
}

// Keep the preview on the map and leave adjacent markers reachable.
export function previewBox(pin: Pin, pins: Pin[], w: number, h: number) {
  const width = w < 600 ? 184 : 218;
  const height = Math.min(w < 600 ? 164 : 190, h - 20);
  const gap = pin.entries.length > 1 ? 30 : 24;
  const cx = Math.max(12, Math.min(w - width - 12, pin.x - width / 2));
  const cy = Math.max(12, Math.min(h - height - 12, pin.y - height / 2));
  const options = [
    { x: cx, y: pin.y - height - gap, side: 'top' },
    { x: cx, y: pin.y + gap, side: 'bottom' },
    { x: pin.x + gap, y: cy, side: 'right' },
    { x: pin.x - width - gap, y: cy, side: 'left' }
  ];
  const score = ({ x, y }: typeof options[number]) => {
    if (x < 6 || y < 6 || x + width > w - 6 || y + height > h - 6) return Infinity;
    const overlaps = pins.filter(p => p !== pin && p.x > x - 22 && p.x < x + width + 22
      && p.y > y - 22 && p.y < y + height + 22);
    const toolbar = y < 82 && x < 300;
    const zoom = x + width > w - 85 && y + height > h - 180;
    const bottom = y + height > h - 80 && (x < 190 || Math.abs(x + width / 2 - w / 2) < width / 2 + 125);
    return overlaps.length + (toolbar || zoom || bottom ? 3 : 0);
  };
  const best = options.map(option => ({ ...option, score: score(option) }))
    .reduce((a, b) => a.score <= b.score ? a : b);
  return { width, height, side: best.side, x: best.x, y: best.y };
}

export type PreviewBox = ReturnType<typeof previewBox>;
