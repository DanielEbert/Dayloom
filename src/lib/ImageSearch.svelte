<script lang="ts">
  import { onMount } from 'svelte';
  import { SvelteSet } from 'svelte/reactivity';
  import { Check, LoaderCircle, Search, X } from '@lucide/svelte';
  import Dialog from './Dialog.svelte';
  import { api, message, type WebImage } from './diary';

  let { added, add, remove, suggest, close }: {
    added: string[];
    add: (image: WebImage) => Promise<void>;
    remove: (image: WebImage) => void;
    /** Missing when the draft has nothing to base searches on. */
    suggest?: () => Promise<string[]>;
    close: () => void;
  } = $props();

  let query = $state('');
  let searched = $state('');
  let page = 1;
  let images = $state.raw<WebImage[] | null>(null);
  let queries = $state.raw<string[]>([]);
  let suggesting = $state(false);
  let searching = $state(false);
  let more = $state(false);
  let error = $state('');
  let hint = $state('');
  let latest = 0;
  const loading = new SvelteSet<string>();
  const failed = new SvelteSet<string>();

  onMount(async () => {
    if (!suggest) return;
    suggesting = true;
    try {
      queries = await suggest();
      // Don't replace a search that is already being typed or shown.
      if (queries.length && !query && !latest) search(queries[0]);
    } catch (e) {
      hint = message(e);
    } finally {
      suggesting = false;
    }
  });

  async function search(text: string, next = 1) {
    text = text.trim();
    if (!text) return;
    const request = ++latest;
    if (next === 1) {
      query = searched = text;
      images = null;
      failed.clear();
    }
    searching = true;
    error = '';
    const form = new FormData();
    form.set('q', text);
    form.set('page', String(next));
    try {
      const found = (await api<{ images: WebImage[] }>('/api/images/search', 'POST', form)).images;
      if (request !== latest) return;
      const known = new Set(images?.map(image => image.url));
      const fresh = found.filter(image => !known.has(image.url));
      images = [...images ?? [], ...fresh];
      page = next;
      more = fresh.length > 0;
    } catch (e) {
      if (request === latest) error = message(e);
    } finally {
      if (request === latest) searching = false;
    }
  }

  async function toggle(image: WebImage) {
    if (loading.has(image.url)) return;
    if (added.includes(image.url)) return remove(image);
    failed.delete(image.url);
    loading.add(image.url);
    try {
      await add(image);
    } catch {
      failed.add(image.url);
    } finally {
      loading.delete(image.url);
    }
  }
</script>

<Dialog label="Find images" {close} width="820px" focus="#image-query">
  <div class="search">
    <div class="top">
      <h2>Find images</h2>
      <button class="icon" type="button" aria-label="Close image search" onclick={close}><X size={21}/></button>
    </div>
    <form onsubmit={e => { e.preventDefault(); search(query); }}>
      <input id="image-query" type="search" aria-label="Search Google Images" placeholder="Search Google Images…"
        maxlength="200" autocomplete="off" bind:value={query}/>
      <button class="primary" type="submit" disabled={!query.trim() || searching}><Search size={16}/>Search</button>
    </form>
    {#if suggesting || queries.length}
      <div class="queries" role="group" aria-label="Suggested searches" aria-busy={suggesting}>
        {#if suggesting}<span role="status">Thinking of searches…</span>{/if}
        {#each queries as text (text)}
          <button type="button" aria-pressed={text === searched} onclick={() => search(text)}>{text}</button>
        {/each}
      </div>
    {/if}
    {#if hint}<p class="note">{hint}</p>{/if}
    {#if images?.length}
      <div class="results">
        {#each images as image (image.url)}
          <div class="result">
            <button type="button" class="pick" aria-pressed={added.includes(image.url)} aria-busy={loading.has(image.url)}
              aria-label="{image.title || 'Image'} from {image.site}" onclick={() => toggle(image)}>
              <img src={image.thumbnail} alt="" loading="lazy" referrerpolicy="no-referrer"/>
              {#if loading.has(image.url)}<span class="state"><LoaderCircle class="spin" size={18}/></span>
              {:else if added.includes(image.url)}<span class="state chosen"><Check size={18}/></span>{/if}
              {#if failed.has(image.url)}
                <span class="failed" role="alert">Couldn’t get this image. Try another.</span>
              {/if}
            </button>
            <a href={image.source} target="_blank" rel="noopener noreferrer" title={image.title}>{image.site}</a>
          </div>
        {/each}
      </div>
    {/if}
    {#if error}<p role="alert" class="error">{error}</p>{/if}
    <p class="note" role="status">
      {#if searching}Searching…{:else if images && !images.length}No images found. Try another search.{/if}
    </p>
    <footer>
      {#if images?.length && more}
        <button class="secondary" type="button" disabled={searching} onclick={() => search(searched, page + 1)}>More results</button>
      {/if}
      <span class="note">Images may be copyrighted.</span>
      <button class="primary" type="button" onclick={close}>Done</button>
    </footer>
  </div>
</Dialog>

<style>
  .search { padding: 31px 35px 0; }
  .top, form, footer { display: flex; align-items: center; gap: 10px; }
  .top { justify-content: space-between; margin-bottom: 20px; }
  .top .icon { background: var(--faint); }
  h2 { font-size: 34px; padding-top: 6px; }
  input { flex: 1; min-width: 0; height: 43px; padding: 0 14px; font-size: 15px;
    border: 1px solid var(--rule); border-radius: 12px; background: white; }
  input:focus-visible { outline: 2px solid #ec5a3266; }
  .queries { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 12px; font-size: 13px; color: var(--muted); }
  .queries button { font-size: 13px; padding: 4px 11px; border: 1px solid var(--rule); border-radius: 20px;
    overflow-wrap: anywhere; }
  .queries button:hover, .queries button[aria-pressed=true] { color: #a74222; background: #fff0e8; border-color: #efb49f; }
  .results { display: grid; grid-template-columns: repeat(auto-fill, minmax(165px, 1fr)); gap: 14px; margin-top: 18px; }
  .result { min-width: 0; }
  .pick { position: relative; display: block; width: 100%; height: 125px; border-radius: 11px; overflow: hidden;
    background: var(--faint); }
  .pick img { width: 100%; height: 100%; object-fit: cover; }
  .pick:hover img { opacity: .9; }
  .pick[aria-pressed=true] { box-shadow: 0 0 0 3px var(--accent); }
  .pick[aria-busy=true] img { opacity: .55; }
  .state { position: absolute; top: 7px; right: 7px; width: 28px; height: 28px; display: grid; place-items: center;
    border-radius: 50%; background: #24231fdf; color: white; }
  .chosen { background: var(--accent); }
  .state :global(.spin) { animation: spin 1s linear infinite; }
  .failed { position: absolute; inset: 0; display: grid; place-items: center; padding: 10px; font-size: 13px;
    background: #24231fd9; color: white; }
  .result a { display: block; margin-top: 5px; font-size: 12px; color: var(--muted); text-decoration: none;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .result a:hover { text-decoration: underline; }
  .note { font-size: 13px; color: var(--muted); }
  p { margin-top: 12px; }
  p:empty { display: none; }
  footer { position: sticky; bottom: 0; margin-top: 14px; padding: 14px 0 22px; background: #fffefa; }
  footer .note { margin-left: auto; }
  @keyframes spin { to { transform: rotate(1turn); } }
  @media (max-width: 700px) {
    .search { padding: 22px 18px 0; }
    .results { grid-template-columns: repeat(2, 1fr); gap: 11px; }
    .pick { height: 105px; }
    footer { padding-bottom: 16px; }
  }
</style>
