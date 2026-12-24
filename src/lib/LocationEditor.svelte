<script lang="ts">
  import { tick } from 'svelte';
  import { MapPin, X } from '@lucide/svelte';
  import { api, dismiss, placeLabel, type Place } from './diary';

  let { place = $bindable(), query = $bindable() }: {
    place: Place | null;
    query: string;
  } = $props();

  let input: HTMLInputElement;
  let options = $state<Place[]>([]);
  let active = $state(0);
  let status = $state('');
  let open = $state(false);

  $effect(() => {
    const text = query.trim();
    active = 0;
    options = [];
    status = '';
    if (text.length < 2) return;
    const coords = text.match(/^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/);
    if (coords) {
      const lat = Number(coords[1]), lng = Number(coords[2]);
      if (Math.abs(lat) <= 90 && Math.abs(lng) <= 180) {
        options = [{ name: `${lat}, ${lng}`, country: '', lat, lng }];
      } else status = 'Check the latitude and longitude.';
      return;
    }
    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const results = await api<Place[]>(`/api/places?q=${encodeURIComponent(text)}`);
        if (cancelled) return;
        options = results;
        if (!results.length) status = 'No matching cities. Try latitude, longitude.';
      } catch {
        if (!cancelled) status = 'Couldn’t load places. Try again.';
      }
    }, 140);
    return () => { cancelled = true; clearTimeout(timer); };
  });

  async function choose(value: Place | null) {
    place = value;
    query = '';
    open = false;
    if (!value) {
      await tick();
      input.focus();
    }
  }
  function navigate(e: KeyboardEvent) {
    if (e.isComposing) return;
    if (e.key === 'Enter' && query) {
      e.preventDefault();
      if (options[active]) choose(options[active]);
    } else if (e.key === 'Escape' && query) {
      e.preventDefault();
      query = '';
    } else if (options.length && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault();
      const step = e.key === 'ArrowDown' ? 1 : -1;
      active = (active + step + options.length) % options.length;
      document.getElementById(`place-${active}`)?.scrollIntoView({ block: 'nearest' });
    }
  }
</script>

<div class="location" {@attach node => open ? dismiss(node, () => open = false) : undefined}>
  <div class="field">
    <MapPin size={17} strokeWidth={1.8}/>
    {#if place}
      <button type="button" class="tag" aria-label="Remove location: {placeLabel(place)}"
        onclick={() => choose(null)}>{placeLabel(place)}<X size={13}/></button>
    {/if}
    <input bind:this={input} hidden={!!place} bind:value={query} maxlength="120" autocomplete="off"
      placeholder="Add a city or coordinates…" aria-label="Location" role="combobox"
      aria-autocomplete="list" aria-expanded={open && options.length > 0} aria-controls="places"
      aria-activedescendant={open && options.length ? `place-${active}` : undefined}
      onfocus={() => open = true} oninput={() => open = true} onkeydown={navigate}/>
  </div>
  {#if open && (options.length || status)}
    <div class="menu" id="places" role="listbox" aria-label="Locations">
      {#each options as option, i}
        <button type="button" role="option" aria-selected={active === i} id="place-{i}"
          tabindex="-1" onclick={() => choose(option)}>
          <MapPin size={15}/>{option.name}<span>{option.country}</span>
        </button>
      {/each}
      {#if status}<p role="status">{status}</p>{/if}
    </div>
  {/if}
</div>

<style>
  .location { position: relative; margin: 10px 0 2px; color: var(--muted); }
  .field { display: flex; align-items: center; gap: 7px; padding: 6px 12px; min-height: 44px;
    border: 1px solid var(--rule); border-radius: 12px; background: white; }
  .field:focus-within { outline: 2px solid #ec5a3266; }
  input { flex: 1; width: 0; height: 30px; color: var(--ink); outline: none; font-size: 14px; }
  .tag { background: #faede4; color: #a74222; text-align: left; }
  .menu { left: 0; top: auto; bottom: calc(100% + 6px); max-height: min(185px, 30dvh); overflow: auto; }
  .menu button { text-align: left; }
  .menu span, .menu p { color: var(--muted); font-weight: 400; font-size: 13px; }
  .menu p { padding: 10px; }
  .menu button[aria-selected=true] { background: var(--faint); }
</style>
