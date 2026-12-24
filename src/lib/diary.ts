export type Place = { name: string; country: string; lat: number; lng: number };

export function placeLabel(place: Place) {
  return [place.name, place.country].filter(Boolean).join(', ');
}

export type Entry = {
  id: number;
  date: string;
  time: string;
  heading: string;
  body: string;
  tags: string[];
  photos: number[];
  ai_photos: number[];
  /** Pages that web images were found on, by photo ID. */
  sources: Record<number, string>;
  location: Place | null;
};

export type WebImage = { url: string; thumbnail: string; source: string; site: string; title: string };

export const siteName = (url: string) => new URL(url).hostname.replace(/^www\./, '');

export type Period = 'Day' | 'Month' | 'Year';
export const periods: Period[] = ['Day', 'Month', 'Year'];
export const periodOf = (iso: string): Period =>
  iso.length === 4 ? 'Year' : iso.length === 7 ? 'Month' : 'Day';

export const photoUrl = (id: number) => `/api/photos/${id}`;

export function today() {
  const date = new Date();
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

// Keep dates in local calendar time even for time zones west of UTC.
function dateLabel(iso: string, format: Intl.DateTimeFormatOptions) {
  const full = iso + '-01'.repeat(3 - iso.split('-').length);
  return new Date(`${full}T12:00:00`).toLocaleDateString('en-US', format);
}

export function shortDate(iso: string) {
  switch (periodOf(iso)) {
    case 'Year': return iso;
    case 'Month': return dateLabel(iso, { month: 'short' });
    case 'Day': return dateLabel(iso, { day: 'numeric', month: 'short' });
  }
}

export function subDate(iso: string) {
  return periodOf(iso) === 'Day'
    ? dateLabel(iso, { weekday: 'long' })
    : `All ${periodOf(iso).toLowerCase()}`;
}

export function fullDate({ date, time }: Entry) {
  const period = periodOf(date);
  return dateLabel(date, {
    year: 'numeric',
    month: period !== 'Year' ? 'long' : undefined,
    day: period === 'Day' ? 'numeric' : undefined
  }) + (time ? ` · ${time}` : '');
}

export function excerpt({ heading, body }: Entry) {
  const text = body.replace(/https?:\/\/\S+/g, '').trim();
  return text.startsWith(heading + '. ') ? text.slice(heading.length + 2) : text;
}

export async function api<T>(url = '/api/entries', method = 'GET', body?: FormData): Promise<T> {
  const res = await fetch(url, { method, body, headers: { 'X-Dayloom': '1' } });
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(data?.error ?? 'Couldn’t reach the diary. Please try again.');
  }
  if (res.headers.get('content-type')?.startsWith('image/')) return res.blob() as T;
  return res.status === 204 ? undefined as T : res.json();
}

export function message(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.';
}

// Dismiss a menu on an outside click, a focus change or Escape.
export function dismiss(node: HTMLElement, close: () => void) {
  function outside(e: Event) {
    if (e.target instanceof Node && !node.contains(e.target)) close();
  }
  function escape(e: KeyboardEvent) {
    if (e.key === 'Escape') close();
  }
  document.addEventListener('pointerdown', outside);
  document.addEventListener('focusin', outside);
  document.addEventListener('keydown', escape);
  return () => {
    document.removeEventListener('pointerdown', outside);
    document.removeEventListener('focusin', outside);
    document.removeEventListener('keydown', escape);
  };
}
