<script lang="ts">
  import { ArrowUpRight, ChevronLeft, ChevronRight, MapPin, Maximize2, Pencil, Trash2, X } from '@lucide/svelte';
  import Dialog from './Dialog.svelte';
  import { fullDate, photoUrl, placeLabel, type Entry } from './diary';

  let { entry, index = 0, preview = false, close, edit, remove }: {
    entry: Entry;
    index?: number;
    preview?: boolean;
    close: () => void;
    edit: () => void;
    remove: () => void;
  } = $props();
  let zoomed = $state(false);
  let count = $derived(entry.photos.length);
  let startX = 0;
  let startY = 0;

  function step(delta: number) {
    preview = false;
    index = (index + delta + count) % count;
  }
  function keydown(e: KeyboardEvent) {
    if (count < 2) return;
    if (e.key === 'ArrowLeft') step(-1);
    if (e.key === 'ArrowRight') step(1);
  }
  function dismiss() {
    if (zoomed) zoomed = false;
    else close();
  }
</script>

<svelte:window onkeydown={keydown} />

<Dialog label={entry.heading} width={zoomed ? '94vw' : '1050px'} close={dismiss} focus=".reader"
  {preview} onpin={() => preview = false}>
  <div class={['reader', { zoomed, plain: !count }]} tabindex="-1">
    {#if count}
      <div class="stage" role="group" aria-label="Photos"
        ontouchstart={(e) => { startX = e.touches[0].clientX; startY = e.touches[0].clientY; }}
        ontouchend={(e) => {
          const dx = startX - e.changedTouches[0].clientX;
          const dy = startY - e.changedTouches[0].clientY;
          if (Math.abs(dx) > Math.max(50, Math.abs(dy))) step(Math.sign(dx));
        }}
      >
        {#key index}
          <button class="picture" aria-label={zoomed ? 'Back to entry' : 'View full photo'}
            onclick={() => zoomed = !zoomed}>
            <img src={photoUrl(entry.photos[index])} alt="{entry.heading}, photo {index + 1}" />
            {#if !zoomed}<span class="icon glass"><Maximize2 size={17} /></span>{/if}
          </button>
        {/key}
        {#if count > 1}
          <button class="prev icon glass" aria-label="Previous photo" onclick={() => step(-1)}><ChevronLeft /></button>
          <button class="next icon glass" aria-label="Next photo" onclick={() => step(1)}><ChevronRight /></button>
          <span class="position glass" aria-live="polite">{index + 1} / {count}</span>
        {/if}
      </div>
    {/if}
    <button class={['exit icon', { glass: count > 0 }]} aria-label={zoomed ? 'Close photo' : 'Close entry'}
      onclick={dismiss}><X size={21}/></button>
    {#if !zoomed}
      <div class="paper">
        <div class="tools">
          <time datetime={entry.date}>{fullDate(entry)}</time>
          <button class="secondary" onclick={edit}><Pencil size={15}/> Edit</button>
          <button class="icon" aria-label="Delete entry" onclick={remove}><Trash2 size={18}/></button>
        </div>
        <h2>{entry.heading}</h2>
        {#if entry.location}
          <div class="location">
            <MapPin size={15}/>{placeLabel(entry.location)}
          </div>
        {/if}
        {#if entry.tags.length}
          <div class="tags-list">
            {#each entry.tags as tag}<span class="tag">{tag}</span>{/each}
          </div>
        {/if}
        <p>{#each entry.body.split(/(https?:\/\/\S+)/g) as part, i}{#if i % 2}<a href={part} target="_blank" rel="noopener noreferrer">{part.startsWith('https://maps.app.goo.gl/') ? 'Google Maps' : part}<ArrowUpRight size={16}/></a>{:else}{part}{/if}{/each}</p>
        {#if count > 1}
          <div class="strip">
            {#each entry.photos as id, i}
              <button aria-pressed={i === index} aria-label="Show photo {i + 1}" onclick={() => index = i}>
                <img src={photoUrl(id)} alt="" />
              </button>
            {/each}
          </div>
        {/if}
      </div>
    {/if}
  </div>
</Dialog>

<style>
  .reader { position: relative; outline: 0; }
  .stage { position: relative; height: clamp(240px, 49dvh, 590px); background: #1c1b19; }
  .picture, .picture img { width: 100%; height: 100%; object-fit: cover; }
  .picture { cursor: zoom-in; animation: reveal .3s; }
  .picture:focus-visible { outline-offset: -4px; }
  .picture span, .exit, .prev, .next, .position { position: absolute; }
  .picture span { display: grid; place-items: center; right: 20px; bottom: 20px; }
  :global(dialog):has(> .zoomed) { overflow: hidden; }
  .zoomed .stage { height: 90dvh; }
  .zoomed .picture { display: block; cursor: zoom-out; }
  .zoomed img { object-fit: contain; }
  .exit { right: 20px; top: 20px; }
  .prev, .next { top: calc(50% - 21px); width: 42px; height: 42px; }
  .prev, .position { left: 20px; }
  .next { right: 20px; }
  .position { top: 20px; border-radius: 35px; padding: 6px 14px; font-size: 13px; font-weight: 550; }
  .paper { padding: 27px 48px 39px; }
  .plain .paper { min-height: 63dvh; padding: 11% 12%; }
  .plain .exit { background: var(--faint); }
  .tools { display: flex; align-items: center; gap: 7px; margin-bottom: 12px; }
  .tools .secondary { min-height: 36px; padding: 0 15px; }
  .tools .icon { color: var(--muted); }
  .tools .icon:hover { color: #b73920; }
  time { margin-right: auto; font-size: 15px; font-weight: 550; color: #a74222; }
  h2 { font-size: clamp(38px, 4vw, 56px); overflow-wrap: anywhere; }
  .location { display: flex; align-items: center; gap: 6px; color: var(--muted); font-size: 14px;
    margin: 7px 0 10px; overflow-wrap: anywhere; }
  .location :global(svg) { color: var(--accent); }
  p { color: #4b4842; font-size: 17px; line-height: 1.65; margin-top: 12px; white-space: pre-wrap; overflow-wrap: anywhere; }
  .plain p { font: 400 24px/1.6 var(--serif); margin-top: 25px; }
  a { color: #b54420; text-underline-offset: 3px; }
  a :global(svg) { vertical-align: middle; }
  .strip { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 23px; }
  .strip button { border-radius: 8px; }
  .strip button[aria-pressed=true] { outline: 2px solid var(--accent); outline-offset: 2px; }
  .strip img { object-fit: cover; width: 73px; height: 51px; border-radius: 8px; }
  @keyframes reveal { from { opacity: .7; } }
  @media (max-width: 700px) {
    .paper, .plain .paper { padding: 23px 20px 32px; }
    .plain .paper { padding-top: 75px; }
    .stage { height: 37dvh; }
    .tools .secondary { font-size: 13px; min-height: 32px; padding: 0 11px; }
    time { font-size: 13px; }
    p { font-size: 16px; }
    .position, .prev { left: 11px; }
    .position, .exit { top: 11px; }
    .exit, .next, .picture span { right: 11px; }
    .picture span { bottom: 11px; }
    .strip img { width: 58px; height: 45px; }
  }
</style>
