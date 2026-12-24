<script lang="ts">
  import { ChevronLeft, ChevronRight, Maximize2 } from '@lucide/svelte';
  import { siteName } from './diary';

  let { urls, ai, sources, index = $bindable(), label, zoomed = false, toggle }: {
    urls: string[];
    ai: boolean[];
    sources: (string | undefined)[];
    index: number;
    label: string;
    zoomed?: boolean;
    toggle: () => void;
  } = $props();
  const source = $derived(sources[index]);
  const count = $derived(urls.length);
  let startX = 0;
  let startY = 0;

  function step(delta: number) {
    index = (index + delta + count) % count;
  }
  function keydown(e: KeyboardEvent) {
    if (count < 2) return;
    if (e.key === 'ArrowLeft') step(-1);
    if (e.key === 'ArrowRight') step(1);
  }
</script>

<svelte:window onkeydown={keydown} />

<div class={['stage', { zoomed }]} role="group" aria-label="Photos"
  ontouchstart={(e) => { startX = e.touches[0].clientX; startY = e.touches[0].clientY; }}
  ontouchend={(e) => {
    const dx = startX - e.changedTouches[0].clientX;
    const dy = startY - e.changedTouches[0].clientY;
    if (Math.abs(dx) > Math.max(50, Math.abs(dy))) step(Math.sign(dx));
  }}
>
  {#key index}
    <button class="picture" type="button" aria-label={zoomed ? 'Back to entry' : 'View full photo'} onclick={toggle}>
      <img src={urls[index]} alt="{label}, {ai[index] ? 'AI illustration' : 'photo'} {index + 1}" />
      {#if !zoomed}<span class="icon glass"><Maximize2 size={17} /></span>{/if}
    </button>
  {/key}
  {#if ai[index]}<span class="ai-label">AI illustration</span>
  {:else if source}<a class="ai-label" href={source} target="_blank" rel="noopener noreferrer">Web · {siteName(source)}</a>{/if}
  {#if count > 1}
    <button class="prev icon glass" type="button" aria-label="Previous photo" onclick={() => step(-1)}><ChevronLeft /></button>
    <button class="next icon glass" type="button" aria-label="Next photo" onclick={() => step(1)}><ChevronRight /></button>
    <span class="position glass" aria-live="polite">{index + 1} / {count}</span>
  {/if}
</div>

<style>
  .stage { position: relative; height: clamp(240px, 49dvh, 590px); background: #1c1b19; }
  .picture, .picture img { width: 100%; height: 100%; object-fit: cover; }
  .picture { cursor: zoom-in; animation: reveal .3s; }
  .picture:focus-visible { outline-offset: -4px; }
  .picture span, .prev, .next, .position { position: absolute; }
  .picture span { display: grid; place-items: center; right: 20px; bottom: 20px; }
  .ai-label { position: absolute; left: 20px; bottom: 20px; padding: 4px 12px; border-radius: 20px; font-size: 12px; }
  span.ai-label { pointer-events: none; }
  a.ai-label { max-width: 60%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; text-decoration: none; }
  a.ai-label:hover { text-decoration: underline; }
  .prev, .next { top: calc(50% - 21px); width: 42px; height: 42px; }
  .prev, .position { left: 20px; }
  .next { right: 20px; }
  .position { top: 20px; border-radius: 35px; padding: 6px 14px; font-size: 13px; font-weight: 550; }
  @keyframes reveal { from { opacity: .7; } }
  @media (max-width: 700px) {
    .stage { height: 37dvh; }
    .position, .prev { left: 11px; }
    .position { top: 11px; }
    .ai-label { left: 11px; bottom: 11px; }
    .next, .picture span { right: 11px; }
    .picture span { bottom: 11px; }
  }
  :global(dialog):has(.zoomed) { overflow: hidden; }
  .stage.zoomed { height: 90dvh; }
  .zoomed .picture { display: block; cursor: zoom-out; }
  .zoomed img { object-fit: contain; }
</style>
