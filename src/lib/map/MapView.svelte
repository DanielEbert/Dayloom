<script lang="ts">
  import { onMount, tick, untrack, type Snippet } from 'svelte';
  import { select } from 'd3-selection';
  import 'd3-transition';
  import { zoom, zoomIdentity, type ZoomTransform } from 'd3-zoom';
  import {
    CalendarDays, Check, ChevronDown, ChevronLeft, ChevronRight, Earth, Expand, Info,
    MapPin, MapPinPlus, Minus, NotebookPen, Plus, X
  } from '@lucide/svelte';
  import { dismiss, fullDate, photoUrl, placeLabel, type Entry } from '../diary';
  import Dialog from '../Dialog.svelte';
  import { loadAtlas, paint, type Atlas } from './atlas';
  import { frame, layout, project, worldScale, type Mapped, type Pin } from './layout';

  let { groups, controls, read, edit, filtered, clear }: {
    groups: { year: string; items: Entry[] }[];
    controls: Snippet;
    read: (entry: Entry) => void;
    edit: (entry?: Entry, locate?: boolean) => void;
    filtered: boolean;
    clear: () => void;
  } = $props();

  let canvas: HTMLCanvasElement;
  let strip = $state<HTMLDivElement>();
  let atlas = $state.raw<Atlas>();
  let failed = $state(false);
  let w = $state(0), h = $state(0);
  let year = $state('');
  let yearsOpen = $state(false);
  let infoOpen = $state(false);
  let unplacedOpen = $state(false);
  let hovered = $state<number>();
  let selection = $state<number[]>([]);
  let moreLeft = $state(false), moreRight = $state(false);
  let transform = $state.raw(zoomIdentity);
  const activeYear = $derived(groups.some(g => g.year === year) ? year : '');
  const entries = $derived(groups.filter(g => !activeYear || g.year === activeYear).flatMap(g => g.items));
  const mapped = $derived(entries.filter((e): e is Mapped => !!e.location));
  const missing = $derived(entries.filter(e => !e.location));
  const selected = $derived(mapped.filter(e => selection.includes(e.id)));
  const cards = $derived(selected.length ? selected : mapped);
  const countries = $derived(new Set(cards.map(e => e.location.country).filter(Boolean)).size);
  const size = $derived(w < 650 || h < 360 ? 72 : Math.min(108, Math.max(86, h * .17), w * .115));
  const pins = $derived(layout(mapped, transform, size, w, h));
  const world = $derived(transform.k <= worldScale(w, h) + .01);
  const behavior = zoom<HTMLCanvasElement, unknown>().clickDistance(4)
    .on('zoom', e => transform = e.transform);

  async function load() {
    failed = false;
    try { atlas = await loadAtlas(); }
    catch { failed = true; }
  }
  onMount(() => {
    load();
    const surface = select(canvas).call(behavior);
    return () => { surface.interrupt().on('.zoom', null); };
  });
  $effect(() => {
    if (!w || !h) return;
    const initial = frame(mapped, w, h);
    behavior.scaleExtent([worldScale(w, h), 1800])
      .translateExtent([[-180, project(90)], [180, project(-90)]]);
    untrack(() => {
      selection = [];
      move(initial, false);
      resetStrip();
    });
  });
  let tileRevision = $state(0);
  $effect(() => {
    // Repaint as the detailed terrain for this viewport loads.
    void tileRevision;
    if (canvas && atlas && w && h) paint(canvas, atlas, transform, w, h, pins, size, () => tileRevision++);
  });
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
  function move(t: ZoomTransform, animate = true) {
    const surface = select(canvas).interrupt();
    if (!animate || reduced()) surface.call(behavior.transform, t);
    else surface.transition().duration(480).call(behavior.transform, t);
  }
  function scale(amount: number) {
    const surface = select(canvas).interrupt();
    if (reduced()) surface.call(behavior.scaleBy, amount);
    else surface.transition().duration(260).call(behavior.scaleBy, amount);
  }
  function keydown(event: KeyboardEvent) {
    const step = 70 / transform.k;
    const keys: Record<string, [number, number]> = {
      ArrowLeft: [step, 0], ArrowRight: [-step, 0], ArrowUp: [0, step], ArrowDown: [0, -step]
    };
    if (keys[event.key]) select(canvas).call(behavior.translateBy, ...keys[event.key]);
    else if (['=', '+', '-'].includes(event.key)) scale(event.key === '-' ? .5 : 2);
    else return;
    event.preventDefault();
  }
  function reset(all = false) {
    selection = [];
    hovered = undefined;
    move(frame(all ? [] : mapped, w, h));
    resetStrip();
  }
  function choose(pin: Pin) {
    if (pin.entries.length === 1) {
      read(pin.entries[0]);
      return;
    }
    hovered = undefined;
    selection = pin.entries.map(e => e.id);
    const focus = frame(pin.entries, w, h);
    if (focus.k >= transform.k * 3.5) move(focus);
    else {
      const k = Math.min(1800, transform.k * 3.5);
      move(zoomIdentity.translate(w / 2, h / 2 + size / 3).scale(k)
        .translate(-transform.invertX(pin.x), -transform.invertY(pin.y)));
    }
    resetStrip();
  }
  function scrollState() {
    if (!strip) return;
    moreLeft = strip.scrollLeft > 2;
    moreRight = strip.scrollLeft + strip.clientWidth < strip.scrollWidth - 2;
  }
  async function resetStrip() {
    await tick();
    strip?.scrollTo({ left: 0 });
    scrollState();
  }
  function scroll(direction: number) {
    if (!strip) return;
    const distance = strip.children[1]
      ? strip.children[1].getBoundingClientRect().left - strip.children[0].getBoundingClientRect().left
      : strip.clientWidth;
    strip.scrollBy({ left: direction * distance, behavior: reduced() ? 'instant' : 'smooth' });
  }
  export async function reveal(id: number) {
    year = '';
    selection = [];
    await tick();
    document.getElementById(`mapped-${id}`)?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }

</script>

<div class="map-view">
  <div class="map" bind:clientWidth={w} bind:clientHeight={h} style:--size="{size}px">
    <canvas bind:this={canvas} tabindex="0" aria-label="World map. Pan with arrow keys and zoom with plus and minus."
      onkeydown={keydown}></canvas>
    {#if failed}
      <button class="status secondary" onclick={load}>Map unavailable · Retry</button>
    {:else if !atlas}
      <span class="status" role="status">Loading map…</span>
    {:else}
      <svg class="lines" aria-hidden="true">
        {#each pins as pin}
          <line x1={pin.x} y1={pin.y} x2={pin.x + pin.dx} y2={pin.y + pin.dy} stroke="#da5229" stroke-width="2"/>
        {/each}
      </svg>
      {#each pins as pin (pin.entries[0].id)}
        {const first = $derived(pin.entries[0])}
        {const cover = $derived(pin.entries.find(e => e.photos.length))}
        {const count = $derived(pin.entries.length)}
        {const active = $derived(pin.entries.some(e => e.id === hovered))}
        <div class={['pin', { active }]} style:left="{pin.x}px" style:top="{pin.y}px">
          <button class="dot" tabindex="-1" aria-hidden="true" onclick={() => choose(pin)}></button>
          <button class="snapshot" style:left="{pin.dx}px" style:top="{pin.dy}px"
            style:--angle="{first.location.name.length % 2 ? 4 : -5}deg"
            tabindex={pin.x < 0 || pin.y < 0 || pin.x > w || pin.y > h ? -1 : 0}
            aria-label={count === 1 ? `Open ${first.heading} in ${first.location.name}` : `Explore ${count} entries near ${first.location.name}`}
            onpointerenter={() => hovered = first.id} onpointerleave={() => hovered = undefined}
            onfocus={() => hovered = first.id} onblur={() => hovered = undefined}
            onclick={() => choose(pin)}>
            {#if cover}
              <img src={photoUrl(cover.photos[0])} alt="" draggable="false"/>
            {:else}
              <svg viewBox="0 0 170 112"><use href="/trail.svg#peaks"/></svg>
            {/if}
            <span>{first.location.name}</span>
            {#if count > 1}<b>{count}</b>{/if}
          </button>
        </div>
      {/each}
    {/if}
    <div class="toolbar float">
      <div class="years" {@attach node => yearsOpen ? dismiss(node, () => yearsOpen = false) : undefined}>
        <button class="year-btn" aria-expanded={yearsOpen} onclick={() => yearsOpen = !yearsOpen}>
          <CalendarDays size={17} strokeWidth={1.8}/>{activeYear || 'All years'}<ChevronDown size={15}/>
        </button>
        {#if yearsOpen}
          <div class="menu">
            {#each ['', ...groups.map(g => g.year)] as option}
              <button aria-pressed={option === activeYear} onclick={() => { year = option; yearsOpen = false; }}>
                {option || 'All years'}{#if option === activeYear}<Check size={16}/>{/if}
              </button>
            {/each}
          </div>
        {/if}
      </div>
      {@render controls()}
    </div>

    <svg class="compass" viewBox="-45 -55 90 104" aria-hidden="true">
      <text y="-39" text-anchor="middle" fill="currentColor">N</text>
      <g fill="none" stroke="currentColor">
        <circle r="26" stroke-width=".8"/>
        <circle r="29" stroke-dasharray="1 4.06" stroke-width="2"/>
        <path d="M-21 -21 21 21 M21 -21 -21 21" stroke-width=".8"/>
        <path d="M0 -34 6 -6 34 0 6 6 0 34 -6 6 -34 0 -6 -6Z" fill="#fcf6e5"/>
        <path d="M0 0 34 0 6 6ZM0 0 0 34 -6 6ZM0 0 -34 0 -6 -6Z" fill="currentColor"/>
        <path d="M0 0 0 -34 6 -6Z" stroke="#cf532e" fill="#e7552c"/>
        <circle r="3" fill="#fffae9"/>
      </g>
    </svg>
    <div class="bottom">
      {#if mapped.length}
        <button class="float world" onclick={() => reset(!world)}>
          {#if world}<Expand size={17}/>Fit entries{:else}<Earth size={18} strokeWidth={1.8}/>World view{/if}
        </button>
      {/if}
      <div class="info" {@attach node => infoOpen ? dismiss(node, () => infoOpen = false) : undefined}>
        <button class="about" aria-label="About this map" aria-expanded={infoOpen} onclick={() => infoOpen = !infoOpen}>
          <Info size={16}/>
        </button>
        {#if infoOpen}
          <div class="menu">
            <p>Only entries with a saved location appear here. Add a city or coordinates in the editor.</p>
            Map: <a href="https://www.naturalearthdata.com/" target="_blank" rel="noreferrer">Natural Earth</a>.
            Cities adapted from <a href="https://www.geonames.org/" target="_blank" rel="noreferrer">GeoNames</a>
            (<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a>).
          </div>
        {/if}
      </div>
    </div>
    <div class="zoom">
      {#if mapped.length}
        <button class="tool float" title="Fit entries" aria-label="Fit entries on map" onclick={() => reset()}>
          <Expand size={18}/>
        </button>
      {/if}
      <div class="float">
        <button class="tool" aria-label="Zoom in" disabled={transform.k >= 1800} onclick={() => scale(2)}><Plus size={20}/></button>
        <button class="tool" aria-label="Zoom out" disabled={world} onclick={() => scale(.5)}><Minus size={20}/></button>
      </div>
    </div>
  </div>

  <section class="shelf" aria-label="Map entries">
    <div class="heading">
      {#if selected.length}
        <button class="back" onclick={() => reset()}><ChevronLeft size={17}/>All places</button>
      {:else}
        <h2>On the map</h2>
      {/if}
      <span class="count">{cards.length} {cards.length === 1 ? 'entry' : 'entries'}{#if countries}
        <span> · {countries} {countries === 1 ? 'country' : 'countries'}</span>{/if}</span>
      {#if missing.length}
        <button class="unplaced" onclick={() => unplacedOpen = true} aria-label="{missing.length} without location">
          <MapPinPlus size={17} strokeWidth={1.8}/>{missing.length} <span>without location</span>
        </button>
      {/if}
      {#if cards.length > 1 && (moreLeft || moreRight)}
        <div class="arrows">
          <button class="icon" aria-label="Previous entries" disabled={!moreLeft} onclick={() => scroll(-1)}><ChevronLeft size={17}/></button>
          <button class="icon" aria-label="Next entries" disabled={!moreRight} onclick={() => scroll(1)}><ChevronRight size={17}/></button>
        </div>
      {/if}
    </div>
    {#if cards.length}
      <div class="strip" bind:this={strip} onscroll={scrollState}>
        {#each cards as entry (entry.id)}
          <button id="mapped-{entry.id}" class={['card', { current: hovered === entry.id }]}
            onclick={() => read(entry)}
            onpointerenter={() => hovered = entry.id} onpointerleave={() => hovered = undefined}
            onfocus={() => hovered = entry.id} onblur={() => hovered = undefined}>
            {#if entry.photos.length}
              <img src={photoUrl(entry.photos[0])} loading="lazy" alt="" draggable="false"/>
            {:else}
              <svg class="scene" viewBox="0 0 170 112"><use href="/trail.svg#lake"/></svg>
            {/if}
            <span class="details">
              <time datetime={entry.date}>{fullDate(entry).split(' · ')[0]}</time>
              <strong>{entry.heading}</strong>
              <span class="place"><MapPin size={14} strokeWidth={1.9}/><span>{placeLabel(entry.location)}</span></span>
            </span>
          </button>
        {/each}
      </div>
    {:else}
      <div class="empty">
        {#if !entries.length && filtered}
          No matching entries.<button class="secondary" onclick={clear}>Clear filters</button>
        {:else if missing.length}
          Add locations to see your entries here.
          <button class="secondary" onclick={() => unplacedOpen = true}><MapPinPlus size={16}/>Add location</button>
        {:else}
          Add a location to your first entry.
          <button class="primary" onclick={() => edit()}><Plus size={16}/>New entry</button>
        {/if}
      </div>
    {/if}
  </section>
</div>

{#if unplacedOpen}
  <Dialog label="Entries without a location" width="520px" close={() => unplacedOpen = false}>
    <div class="unplaced-list">
      <div><h2>Without a location</h2><button class="icon" aria-label="Close" onclick={() => unplacedOpen = false}><X size={20}/></button></div>
      <p>Choose an entry to add a location.</p>
      {#each missing as entry (entry.id)}
        <button onclick={() => { unplacedOpen = false; edit(entry, true); }}>
          {#if entry.photos.length}<img src={photoUrl(entry.photos[0])} alt=""/>{:else}<NotebookPen size={19}/>{/if}
          <span>{entry.heading}<small>{fullDate(entry)}</small></span><MapPinPlus size={17}/>
        </button>
      {/each}
    </div>
  </Dialog>
{/if}

<style>
  .map-view {
    --edge: clamp(24px, 3.2vw, 65px);
    --gap: clamp(16px, 2vw, 36px);
    width: 100%; height: 100%; display: flex; flex-direction: column;
  }
  .map {
    flex: 1; position: relative; overflow: clip; isolation: isolate;
    background: #e8ebdd; user-select: none;
  }
  canvas, .lines { display: block; position: absolute; inset: 0; width: 100%; height: 100%; }
  canvas { touch-action: none; cursor: grab; outline-offset: -3px; }
  canvas:active { cursor: grabbing; }
  .lines { pointer-events: none; fill: none; stroke-linecap: round; }
  .status {
    position: absolute; left: 50%; top: 50%; translate: -50% -50%;
    font-weight: 500; font-size: 15px; color: var(--muted);
  }
  .pin { position: absolute; pointer-events: none; z-index: 1; }
  .dot {
    pointer-events: auto;
    width: 16px; height: 16px; position: absolute; translate: -50% -50%;
    border-radius: 50%; background: var(--accent); border: 3px solid white;
    box-shadow: 0 0 0 1.5px #db5e35, 0 2px 6px #55230d59;
  }
  .snapshot {
    width: var(--size); height: var(--size); position: absolute; translate: -50% -50%;
    transform: rotate(var(--angle)); flex-direction: column; gap: 0;
    background: #fffefa; border-radius: 10px; padding: 5px 5px 0; pointer-events: auto;
    box-shadow: 0 5px 12px #39311e30, 0 1px 3px #39311e42, inset 0 0 0 1px #4535180a;
    transition: transform .22s cubic-bezier(.15,.7,.25,1.3), box-shadow .22s;
  }
  .snapshot img, .snapshot svg {
    pointer-events: none; border-radius: 6px; width: 100%; height: 73%;
    object-fit: cover; background: #f5f2e7; fill: none;
  }
  .snapshot span {
    width: 100%; flex: 1; align-content: center; font-size: clamp(11px, calc(var(--size) * .14), 14px);
    font-weight: 640; letter-spacing: -.025em; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .snapshot b {
    position: absolute; top: -9px; right: -9px; transform: rotate(calc(-1 * var(--angle)));
    background: var(--accent); color: white; font-size: 12px; line-height: 22px;
    min-width: 26px; padding: 0 4px; border-radius: 25px; border: 2px solid white;
    box-shadow: 0 1px 4px #73341b38;
  }
  .pin.active { z-index: 2; }
  .pin.active .snapshot {
    transform: rotate(0) scale(1.13) translateY(-4px);
    box-shadow: 0 7px 17px #44341d38, 0 1px 3px #39311e42, 0 0 0 2px var(--accent);
  }
  .pin.active .dot { box-shadow: 0 0 0 2px var(--accent), 0 0 0 9px #ed623236; }
  .toolbar, .bottom, .zoom {
    position: absolute; z-index: 3; display: flex; align-items: center; gap: 10px;
  }
  .toolbar { top: var(--gap); left: var(--gap); z-index: 4; gap: 0; }
  .float {
    background: #fffefa; border: 1px solid #574c351c; border-radius: 14px;
    box-shadow: 0 2px 5px #38271112, 0 4px 16px #3827110b;
  }
  .years { position: relative; }
  .years .menu { left: 0; right: auto; max-height: 36vh; overflow: auto; }
  .years .menu button { justify-content: space-between; }
  .year-btn, .world { padding: 0 16px; font-size: 14px; font-weight: 550; min-height: 44px; }
  .year-btn:hover, .world:hover, .unplaced:hover, .back:hover { color: #b9411e; }
  .tool { display: flex; width: 44px; height: 44px; border-radius: 13px; }
  .tool:enabled:hover { background: white; color: var(--accent); }
  .compass {
    width: 84px; position: absolute; right: var(--gap); top: var(--gap); color: #544d3d;
    pointer-events: none; font: 600 14px var(--serif); filter: drop-shadow(0 1px 1.5px #fffdef);
  }
  .zoom { bottom: var(--gap); right: var(--gap); flex-direction: column; }
  .zoom .float > button { position: relative; }
  .zoom .float > button + button::before {
    content: ''; height: 1px; background: var(--rule); position: absolute; left: 9px; right: 9px; top: 0;
  }
  .bottom { bottom: var(--gap); left: var(--gap); }
  .world { min-height: 41px; font-size: 13px; }
  .info { position: relative; }
  .about { color: #565845; width: 26px; height: 26px; background: #fffefa9e; border-radius: 50%; }
  .info .menu { top: auto; bottom: calc(100% + 15px); left: 0; font-size: 13px; width: 245px; padding: 16px; }
  .info p { margin-bottom: 10px; }
  .shelf { padding: 18px 0 20px; box-shadow: 0 -3px 20px #2c23100b; z-index: 1; border-top: 1px solid #38321e20; }
  .heading, .arrows, .place, .strip, .empty { display: flex; align-items: center; }
  .heading { margin: 0 var(--edge) 13px; gap: 15px; min-height: 38px; }
  h2 { font-size: 30px; padding-top: 5px; }
  .count { color: var(--muted); font-size: 14px; margin-right: auto; }
  .arrows { gap: 8px; }
  .arrows .icon { width: 33px; height: 33px; background: #fffefa; border: 1px solid var(--rule); }
  .arrows .icon:hover:enabled { background: var(--faint); }
  .unplaced, .back { font-size: 14px; font-weight: 530; }
  .unplaced { color: var(--muted); gap: 4px; }
  .unplaced :global(svg) { margin-right: 4px; }
  .unplaced:has(+ .arrows) { padding-right: 20px; border-right: 1px solid var(--rule); }
  .strip {
    --columns: 4;
    gap: 14px; padding: 4px 0 6px; margin: 0 var(--edge); overflow-x: auto; scrollbar-width: none;
    scroll-snap-type: x mandatory;
  }
  .card {
    background: #fffefa; text-align: left; padding: 9px; border: 1px solid var(--rule); gap: 15px;
    flex: none; width: calc((100% + 14px) / var(--columns) - 14px);
    border-radius: 16px; scroll-snap-align: start; box-shadow: 0 2px 4px #22160405;
  }
  .card.current, .card:hover { border-color: #e77a53; box-shadow: 0 2px 6px #87401a0d; }
  .card:focus-visible { outline-offset: -3px; }
  .card img, .scene, .unplaced-list img { height: 84px; width: 91px; object-fit: cover; border-radius: 10px; }
  .scene { background: #f6f3eb; fill: none; }
  .details { min-width: 0; flex: 1; padding-right: 5px; }
  .details strong, time, .place span { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
  .details strong { font: 520 23px/1.26 var(--serif); letter-spacing: -.03em; padding-top: 4px; }
  time, .place { color: var(--muted); font-size: 13px; }
  .place { gap: 4px; }
  .place :global(svg) { color: var(--accent); }
  .empty { justify-content: center; gap: 15px; padding: 12px; color: var(--muted); }
  .unplaced-list { padding: 22px; }
  .unplaced-list > div { display: flex; align-items: center; justify-content: space-between; }
  .unplaced-list p { color: var(--muted); font-size: 14px; margin: 4px 0 16px; }
  .unplaced-list > button { padding: 10px; gap: 16px; width: 100%; text-align: left; border-radius: 12px; }
  .unplaced-list > button:hover { background: var(--faint); }
  .unplaced-list span { margin-right: auto; font-weight: 540; overflow-wrap: anywhere; }
  .unplaced-list small { display: block; color: var(--muted); font-weight: 400; }
  .unplaced-list img { width: 48px; height: 44px; border-radius: 7px; }
  .unplaced-list :global(svg) { color: var(--muted); }
  @media (min-width: 1680px) {
    .strip { --columns: 5; }
  }
  @media (max-width: 1270px) {
    .strip { --columns: 3; }
  }
  @media (max-width: 950px) {
    .strip { --columns: 2; }
  }
  @media (max-width: 850px) {
    .count span { display: none; }
  }
  @media (max-width: 700px), (max-height: 690px) {
    .map-view { --gap: 14px; --edge: 16px; }
    .shelf { padding: 12px 0; }
    .heading { gap: 10px; margin-bottom: 6px; min-height: 32px; }
    .heading h2 { font-size: 24px; }
    .count, .unplaced { font-size: 13px; }
    .unplaced:has(+ .arrows) { padding-right: 10px; }
    .strip { gap: 10px; padding-inline: var(--edge); scroll-padding-inline: var(--edge); margin: 0; }
    .card { width: min(292px, 84vw); gap: 12px; padding: 7px; }
    .card img, .scene { width: 77px; height: 72px; }
    .details strong { font-size: 21px; }
    time, .place { font-size: 12px; }
    .year-btn, .world { padding: 0 12px; font-size: 13px; min-height: 40px; }
    .tool { width: 40px; height: 40px; }
    .compass { width: 56px; top: 16px; right: 12px; }
    .info .menu { left: -100px; }
    .empty { font-size: 14px; }
  }
  @media (max-width: 590px) {
    .unplaced span { display: none; }
    .arrows { gap: 5px; }
    .arrows .icon { width: 30px; height: 30px; }
    .snapshot { padding: 4px 4px 0; border-radius: 8px; }
    .dot { width: 12px; height: 12px; border-width: 2px; }
  }
  @media (max-width: 370px) {
    .compass { display: none; }
    .arrows { display: none; }
  }
  @media (max-height: 530px) {
    .compass, .heading h2, .count { display: none; }
    .shelf { padding: 3px 0; }
    .heading { float: right; height: 94px; flex-direction: column; justify-content: center; }
    .unplaced span { display: none; }
  }
</style>
