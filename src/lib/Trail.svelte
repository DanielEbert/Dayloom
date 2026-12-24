<script lang="ts">
  let { to, scene = 0, long = false, compact = false }: {
    to: 'first' | 'next' | 'year' | 'end';
    scene?: number;
    long?: boolean;
    compact?: boolean;
  } = $props();

  const views = ['peaks', 'lake', 'cabin'] as const;
  const view = $derived(views[scene % views.length]);
  // The flag is at x=20; every date is at x=260. Only the curves stretch.
  const route = $derived.by(() => {
    if (to === 'first') return 'M20 0 C20 60 260 -3 260 108';
    if (to === 'year' || to === 'end') {
      return long
        ? 'M260 0 C260 113 99 86 110 197 S20 252 20 360'
        : 'M260 0 C260 188 20 49 20 277 V360';
    }
    if (!long) {
      const bend = compact ? [218, 234, 212] : [144, 187, 162];
      const x = bend[scene % bend.length];
      return `M260 0 C260 128 ${x} 94 ${x} 180 S260 232 260 360`;
    }
    if (view === 'lake') return 'M260 0 C260 96 53 53 53 177 S260 253 260 360';
    return 'M260 0 C260 92 195 99 102 130 C16 159 14 226 92 250 C156 270 260 247 260 360';
  });
</script>

<div class={['trail', to, { long, compact }]} aria-hidden="true">
  <svg class="route" viewBox="0 0 260 {to === 'first' ? 108 : 360}" preserveAspectRatio="none">
    <path d={route} class="ground"/>
    <path d={route} class="steps"/>
  </svg>
  {#if to === 'first'}
    <svg class="flag" viewBox="0 0 52 54"><use href="/trail.svg#flag"/></svg>
  {:else if long}
    {#if view === 'lake' && to === 'next'}
      <svg class="lake" viewBox="0 0 170 112"><use href="/trail.svg#lake"/></svg>
      <svg class="landmark left" viewBox="0 0 96 88"><use href="/trail.svg#sign"/></svg>
    {:else}
      <svg class="hills" viewBox="0 0 170 112"><use href="/trail.svg#{view === 'lake' ? 'peaks' : view}"/></svg>
      <svg class="landmark" viewBox="0 0 96 88"><use href="/trail.svg#trees"/></svg>
    {/if}
    <svg class="grass" viewBox="0 0 41 22"><use href="/trail.svg#grass"/></svg>
  {:else if !compact && to === 'next'}
    {#if scene % 4 === 0}
      <svg class="small" viewBox="0 0 96 88"><use href="/trail.svg#trees"/></svg>
    {:else if scene % 4 === 2}
      <svg class="small" viewBox="0 0 96 88"><use href="/trail.svg#sign"/></svg>
    {/if}
  {/if}
</div>

<style>
  .trail {
    position: absolute;
    top: var(--stop);
    left: 0;
    width: var(--axis);
    height: calc(100% + var(--spacing));
    pointer-events: none;
  }
  .first {
    top: var(--flag);
    height: calc(var(--year-height) - var(--flag) + var(--year-space) + var(--stop));
  }
  .year { height: calc(100% - var(--stop) + var(--year-gap) + var(--flag)); }
  .end { height: max(160px, 100% - var(--stop) + var(--spacing)); }
  .end .route { mask-image: linear-gradient(black 25%, transparent 98%); }
  svg { position: absolute; overflow: visible; fill: none; stroke-linecap: round; stroke-linejoin: round; }
  .route { inset: 0; width: 100%; height: 100%; }
  path { vector-effect: non-scaling-stroke; }
  .ground { stroke: #f9e6d3; stroke-width: 16px; }
  .steps { stroke: #dc7641; stroke-width: 2.8px; stroke-dasharray: 6 9; }
  .compact .ground, .next:not(.long) .ground { stroke-width: 11px; }
  .compact .steps, .next:not(.long) .steps { stroke-width: 2.4px; stroke-dasharray: 5 8; }
  .flag { width: 52px; left: calc(100% / 13 - 15px); bottom: calc(100% - 6px); }
  .hills { width: 58%; height: 27%; top: 7%; left: -3%; }
  .lake { width: 62%; height: 34%; top: 31%; right: 1%; }
  .landmark { width: 34%; height: 22%; top: 41%; right: 3%; }
  .left { left: 0; top: 4%; }
  .grass { width: 14%; height: 7%; top: 76%; left: 21%; }
  .year .grass, .end .grass { left: 60%; }
  .small { width: 39%; height: 40%; left: 6%; top: 30%; }
  @media (max-width: 700px) {
    .small, .hills, .lake, .grass { display: none; }
    .landmark {
      left: auto;
      right: -20px;
      top: 40%;
      width: calc(66% + 13px);
      height: 25%;
    }
    .year .landmark, .end .landmark { width: calc(45% + 13px); top: 50%; }
    .flag { width: 37px; left: calc(100% / 13 - 11px); bottom: calc(100% - 4px); }
    .trail .route .ground { stroke-width: 10px; }
    .trail .route .steps { stroke-width: 2.2px; stroke-dasharray: 4 7; }
  }
</style>
