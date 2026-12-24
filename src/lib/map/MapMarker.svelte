<script lang="ts">
  import { ArrowUpRight, ChevronRight } from '@lucide/svelte';
  import { fullDate, photoUrl } from '../diary';
  import type { Pin, PreviewBox } from './layout';

  let { pin, box, w, h, preview = $bindable(), highlighted, choose }: {
    pin: Pin;
    box: PreviewBox | undefined;
    w: number;
    h: number;
    preview: number | undefined;
    highlighted: boolean;
    choose: (pin: Pin) => void;
  } = $props();

  const first = $derived(pin.entries[0]);
  const count = $derived(pin.entries.length);
  const group = $derived(count > 1);
  const open = $derived(preview === first.id);
  const photos = $derived(pin.entries.flatMap(e => e.photos.slice(0, 1)).slice(0, 3));
  const nearby = $derived(pin.entries.some(e => e.location.lat !== first.location.lat || e.location.lng !== first.location.lng));
  const countries = $derived(new Set(pin.entries.map(e => e.location.country).filter(Boolean)).size);
  const groupName = $derived(countries > 1 ? `${countries} countries` : first.location.name);

  function close() {
    if (open) preview = undefined;
  }
  function activate(event: MouseEvent) {
    const touch = event instanceof PointerEvent ? event.pointerType === 'touch' : matchMedia('(hover: none)').matches;
    if (touch && event.detail && !open) {
      preview = first.id;
      return;
    }
    close();
    choose(pin);
  }
</script>

<button class={['pin', { group, active: open || highlighted }]} style:left="{pin.x}px" style:top="{pin.y}px"
  tabindex={pin.x < 0 || pin.y < 0 || pin.x > w || pin.y > h ? -1 : 0}
  aria-label={group ? `Explore ${count} entries ${countries > 1 ? 'across' : 'near'} ${groupName}` : `Open ${first.heading} in ${first.location.name}`}
  onpointerenter={e => { if (e.pointerType === 'mouse' && !e.buttons) preview = first.id; }}
  onpointerleave={e => { if (e.pointerType === 'mouse') close(); }}
  onfocus={e => { if (e.currentTarget.matches(':focus-visible')) preview = first.id; }}
  onblur={close} onkeydown={e => { if (e.key === 'Escape') close(); }} onclick={activate}>
  <span class="dot">{#if group}{count}{/if}</span>
  {#if open && box}
    <span class="origin" aria-hidden="true">
      <span class={['preview', box.side]} style:left="{box.x - pin.x}px" style:top="{box.y - pin.y}px"
        style:width="{box.width}px" style:height="{box.height}px"
        style:--tip-x="{pin.x - box.x}px" style:--tip-y="{pin.y - box.y}px">
        <span class="pictures">
          {#each photos as photo}
            <img src={photoUrl(photo)} alt="" draggable="false"/>
          {:else}
            <svg viewBox="0 0 170 112"><use href="/trail.svg#peaks"/></svg>
          {/each}
        </span>
        <span class="caption">
          <span>
            <strong>{group ? groupName : first.heading}</strong>
            <small>{group ? `${count} entries${nearby && countries <= 1 ? ' nearby' : ''}` : fullDate(first).split(' · ')[0]}</small>
          </span>
          {#if group}<ChevronRight size={17}/>{:else}<ArrowUpRight size={17}/>{/if}
        </span>
      </span>
    </span>
  {/if}
</button>

<style>
  .pin {
    position: absolute; translate: -50% -50%; width: 38px; height: 38px;
    z-index: 1; border-radius: 50%; outline-offset: 0;
  }
  .dot {
    display: grid; place-items: center; width: 19px; height: 19px;
    color: #fff; background: var(--accent); border: 3px solid #fffef9; border-radius: 50%;
    font-weight: 720; font-size: 13px; line-height: 1; font-variant-numeric: tabular-nums;
    box-shadow: 0 0 0 1px #cf431ca6, 0 0 0 6px #f262302e, 0 2px 6px #6d371f4d;
    transition: box-shadow .22s, transform .2s cubic-bezier(.2,.8,.2,1.3);
  }
  .group .dot { width: auto; min-width: 32px; height: 32px; padding: 0 6px; border-radius: 20px; }
  .active { z-index: 2; }
  .active .dot {
    transform: scale(1.13);
    box-shadow: 0 0 0 1px #d6481f, 0 0 0 8px #f15b2b3d, 0 3px 8px #71371b54;
  }
  .origin { position: absolute; left: 50%; top: 50%; }
  .preview {
    position: absolute; display: flex; flex-direction: column; padding: 6px;
    background: #fffefa; border-radius: 16px; text-align: left;
    filter: drop-shadow(0 6px 13px #32271230) drop-shadow(0 1px 2px #38261036);
    animation: preview-in .19s cubic-bezier(.18,.75,.3,1.15);
  }
  .preview::before, .preview::after { content: ''; position: absolute; pointer-events: auto; }
  .preview::before { width: 15px; height: 15px; rotate: 45deg; background: inherit; border-radius: 3px; z-index: -1; }
  .preview::after { width: 28px; height: 28px; }
  .top, .bottom { --offset: clamp(18px, var(--tip-x), 100% - 18px); }
  .left, .right { --offset: clamp(18px, var(--tip-y), 100% - 18px); }
  .top { transform-origin: var(--offset) bottom; }
  .bottom { transform-origin: var(--offset) top; }
  .left { transform-origin: right var(--offset); }
  .right { transform-origin: left var(--offset); }
  :is(.top,.bottom)::before { left: calc(var(--offset) - 7.5px); }
  :is(.left,.right)::before { top: calc(var(--offset) - 7.5px); }
  :is(.top,.bottom)::after { left: calc(var(--offset) - 14px); }
  :is(.left,.right)::after { top: calc(var(--offset) - 14px); }
  .top::before { bottom: -6px; }
  .bottom::before { top: -6px; }
  .left::before { right: -6px; }
  .right::before { left: -6px; }
  .top::after { top: 100%; }
  .bottom::after { bottom: 100%; }
  .left::after { left: 100%; }
  .right::after { right: 100%; }
  .pictures {
    display: grid; flex: 1; min-height: 0; gap: 3px; grid-auto-columns: minmax(0, 1fr);
    grid-template-rows: repeat(2, minmax(0, 1fr)); grid-auto-flow: column;
    overflow: hidden; border-radius: 11px; background: #f5f2e7;
  }
  .pictures img, .pictures svg { width: 100%; height: 100%; object-fit: cover; fill: none; }
  .pictures :first-child { grid-row: span 2; grid-column: span 2; }
  .pictures :nth-child(2):last-child { grid-row: span 2; }
  .caption { display: flex; align-items: center; gap: 6px; padding: 11px 8px 5px; }
  .caption > span { flex: 1; min-width: 0; }
  .caption :global(svg) { color: var(--accent); }
  strong, small { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  strong { font: 550 22px/1.12 var(--serif); letter-spacing: -.025em; }
  small { font-size: 12px; color: var(--muted); line-height: 1.4; }
  @keyframes preview-in { from { opacity: 0; transform: scale(.91); } }
  @media (max-width: 650px) {
    .pin { width: 44px; height: 44px; }
    strong { font-size: 20px; }
  }
</style>
