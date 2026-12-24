<script lang="ts">
  import { ArrowUpRight, MapPin, Pencil, Trash2, X } from '@lucide/svelte';
  import Dialog from './Dialog.svelte';
  import PhotoStage from './PhotoStage.svelte';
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

  function dismiss() {
    if (zoomed) zoomed = false;
    else close();
  }
</script>

<Dialog label={entry.heading} width={zoomed ? '94vw' : '1050px'} close={dismiss} focus=".reader"
  {preview} onpin={() => preview = false}>
  <div class={['reader', { plain: !count }]} tabindex="-1">
    {#if count}
      <PhotoStage urls={entry.photos.map(photoUrl)} label={entry.heading} {zoomed}
        bind:index={() => index, i => { preview = false; index = i; }} toggle={() => zoomed = !zoomed}/>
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
  .exit { position: absolute; right: 20px; top: 20px; }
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
  @media (max-width: 700px) {
    .paper, .plain .paper { padding: 23px 20px 32px; }
    .plain .paper { padding-top: 75px; }
    .tools .secondary { font-size: 13px; min-height: 32px; padding: 0 11px; }
    time { font-size: 13px; }
    p { font-size: 16px; }
    .exit { right: 11px; top: 11px; }
    .strip img { width: 58px; height: 45px; }
  }
</style>
