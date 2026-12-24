<script lang="ts">
  import '../app.css';
  import { onMount, tick } from 'svelte';
  import {
    ArrowUp, Check, ChevronDown, GalleryVertical, Images, List, Map as MapIcon, Plus, Route, Search, SlidersHorizontal, Tag, X
  } from '@lucide/svelte';
  import {
    api, dismiss, fullDate, message, periodOf, periods, photoUrl, placeLabel, type Entry, type Period
  } from '../lib/diary';
  import Dialog from '../lib/Dialog.svelte';
  import EntryCard from '../lib/EntryCard.svelte';
  import Trail from '../lib/Trail.svelte';
  import Reader from '../lib/Reader.svelte';
  import Editor from '../lib/Editor.svelte';
  import MapView from '../lib/map/MapView.svelte';

  type View = 'Timeline' | 'Gallery' | 'Map';
  type Overlay =
    | { kind: 'search' }
    | { kind: 'read'; entry: Entry; index: number; preview: boolean }
    | { kind: 'editor'; entry?: Entry; locate?: boolean }
    | { kind: 'remove'; entry: Entry };
  type Filter = 'All entries' | Period | 'With photos' | 'Text only';
  const filters: Filter[] = ['All entries', ...periods, 'With photos', 'Text only'];
  let entries = $state<Entry[]>([]);
  let view = $state<View>('Timeline');
  let compact = $state(false);
  let filter = $state<Filter>('All entries');
  let filterOpen = $state(false);
  let tagOpen = $state(false);
  let tagQuery = $state('');
  let tagFilter = $state('');
  const tags = $derived([...new Set(entries.flatMap(e => e.tags))].sort((a, b) => a.localeCompare(b)));
  const matchingTags = $derived(tags.filter(tag => tag.toLowerCase().includes(tagQuery.trim().toLowerCase())));
  let query = $state('');
  let overlay = $state<Overlay | null>(null);
  let loading = $state(true);
  let error = $state('');
  let deleteError = $state('');
  let deleting = $state(false);
  let notice = $state('');
  let current = $state('');
  let hoverTimer: ReturnType<typeof setTimeout>;
  let toastTimer: ReturnType<typeof setTimeout>;
  let lastScroll = 0;
  let blockedUntil = 0;

  const gallery = $derived(view === 'Gallery');
  const map = $derived(view === 'Map');
  let mapView = $state<MapView>();
  const groups = $derived.by(() => {
    const years = new Map<string, Entry[]>();
    for (const entry of entries) {
      if (tagFilter && !entry.tags.includes(tagFilter)) continue;
      if (gallery || filter === 'With photos') {
        if (!entry.photos.length) continue;
      } else if (filter === 'Text only') {
        if (entry.photos.length) continue;
      } else if (filter !== 'All entries' && filter !== periodOf(entry.date)) continue;
      const year = entry.date.slice(0, 4);
      if (!years.has(year)) years.set(year, []);
      years.get(year)!.push(entry);
    }
    return Array.from(years, ([year, items]) => ({
      year, items,
      count: gallery ? items.reduce((total, e) => total + e.photos.length, 0) : items.length
    }));
  });
  let results = $derived(entries.filter(e =>
    `${e.heading} ${e.body} ${fullDate(e)} ${e.date} ${e.tags.join(' ')} ${e.location ? placeLabel(e.location) : ''}`
      .toLowerCase().includes(query.trim().toLowerCase())
  ));

  onMount(() => {
    refresh();
    return () => { cancelPreview(); clearTimeout(toastTimer); };
  });

  async function refresh() {
    error = '';
    try {
      entries = await api<Entry[]>();
    } catch (e) {
      error = message(e);
    } finally {
      loading = false;
    }
    await tick();
    trackPosition();
  }
  function trackPosition() {
    lastScroll = performance.now();
    cancelPreview();
    const years = Array.from(document.querySelectorAll<HTMLElement>('[data-year]'));
    const atBottom = window.scrollY > 0 && Math.ceil(window.innerHeight + window.scrollY) >= document.documentElement.scrollHeight;
    const focus = Math.min(window.innerHeight * .36, compact && !gallery ? 240 : 360);
    const active = atBottom ? years.at(-1) : years.findLast(el => el.getBoundingClientRect().top <= focus) ?? years[0];
    current = active?.dataset.year ?? '';
  }
  function jump(id?: string) {
    const behavior = matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth';
    if (id) document.getElementById(id)?.scrollIntoView({ behavior });
    else window.scrollTo({ top: 0, behavior });
  }
  async function switchView(target: View, selection: Filter = 'All entries', tag = tagFilter) {
    view = target;
    filter = selection;
    tagFilter = tag;
    tagOpen = false;
    filterOpen = false;
    await tick();
    window.scrollTo(0, 0);
    trackPosition();
  }
  async function setCompact(value: boolean) {
    compact = value;
    await tick();
    trackPosition();
  }
  function cancelPreview() {
    clearTimeout(hoverTimer);
  }
  function schedulePreview(e: PointerEvent, entry: Entry) {
    cancelPreview();
    if (e.pointerType !== 'mouse' || !matchMedia('(hover: hover)').matches ||
      e.buttons || overlay || filterOpen || tagOpen || performance.now() < blockedUntil) return;
    hoverTimer = setTimeout(() => {
      if (!overlay && !filterOpen && !tagOpen && performance.now() - lastScroll > 500) read(entry, 0, true);
    }, 750);
  }
  function close() {
    overlay = null;
    blockedUntil = performance.now() + 550;
  }
  function read(entry: Entry, index = 0, preview = false) {
    overlay = { kind: 'read', entry, index, preview };
  }
  function edit(entry?: Entry, locate = false) {
    overlay = { kind: 'editor', entry, locate };
  }
  function confirmDelete(entry: Entry) {
    deleteError = '';
    overlay = { kind: 'remove', entry };
  }
  function search() {
    query = '';
    overlay = { kind: 'search' };
  }
  function shortcut(e: KeyboardEvent) {
    if (e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      if (!overlay) search();
      else if (overlay.kind === 'search') close();
    }
  }
  function toast(text: string) {
    notice = text;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => notice = '', 2500);
  }
  async function saved(id: number, isEdit: boolean) {
    close();
    await refresh();
    const visible = groups.some(g => g.items.some(e => e.id === id));
    if (map) {
      if (!visible) await switchView('Map', 'All entries', '');
      mapView?.reveal(id);
    } else {
      if (!isEdit || !visible) await switchView('Timeline', 'All entries', visible ? tagFilter : '');
      jump(gallery ? `album-${id}` : `entry-${id}`);
    }
    toast(isEdit ? 'Changes saved' : 'Entry added');
  }
  async function remove(entry: Entry) {
    deleting = true;
    try {
      await api(`/api/entries/${entry.id}`, 'DELETE');
      close();
      entries = entries.filter(e => e.id !== entry.id);
      if (!tags.includes(tagFilter)) tagFilter = '';
      await tick();
      trackPosition();
      toast('Entry deleted');
    } catch (e) {
      deleteError = message(e);
    } finally {
      deleting = false;
    }
  }
</script>

<svelte:head>
  <title>Dayloom · {view}</title>
  <meta name="robots" content="noindex,nofollow" />
</svelte:head>
<svelte:window onscroll={trackPosition} onresize={trackPosition} onkeydown={shortcut} />

<header>
  <div class="bar">
    <button class="brand" aria-label="Dayloom home" onclick={() => switchView('Timeline', 'All entries', '')}>
      <img src="/mark.svg" alt="" width="40" height="35" />
      <span>Dayloom</span>
    </button>
    <nav aria-label="Main views">
      <button aria-pressed={view === 'Timeline'} aria-label="Timeline" onclick={() => switchView('Timeline')}>
        <Route size={19} strokeWidth={1.85}/>
        Timeline
      </button>
      <button aria-pressed={gallery} aria-label="Gallery" onclick={() => switchView('Gallery')}>
        <Images size={19} strokeWidth={1.75}/>Gallery
      </button>
      <button aria-pressed={map} aria-label="Map" onclick={() => switchView('Map')}>
        <MapIcon size={19} strokeWidth={1.8}/>Map
      </button>
    </nav>
    <div class="right">
      <button class="icon" aria-label="Search entries" title="Search (⌘ K / Ctrl K)" onclick={search}>
        <Search size={22} strokeWidth={1.8} />
      </button>
      <button class="primary" aria-label="New entry" onclick={() => edit()}>
        <Plus size={19} /><span>New entry</span>
      </button>
    </div>
  </div>
</header>

{#snippet controls()}
  <div class="controls">
    {#if tags.length}
      <div class="filter tag-filter" {@attach node => tagOpen ? dismiss(node, () => tagOpen = false) : undefined}>
        <button class={['filter-btn', { filtered: tagFilter }]} aria-expanded={tagOpen}
          aria-label={tagFilter ? `Filter by tag: ${tagFilter}` : 'Filter by tag'}
          onclick={() => { tagQuery = ''; tagOpen = !tagOpen; }}>
          <Tag size={17} strokeWidth={1.8}/><span>{tagFilter || 'Tags'}</span><ChevronDown size={15}/>
        </button>
        {#if tagOpen}
          <div class="menu">
            <label><Search size={16}/>
              <input aria-label="Find a tag" placeholder="Find a tag…" bind:value={tagQuery}
                {@attach node => { node.focus(); }}
                onkeydown={e => {
                  if (e.key === 'Enter' && matchingTags.length) switchView(view, filter, matchingTags[0]);
                }}/>
            </label>
            <button aria-pressed={!tagFilter} onclick={() => switchView(view, filter, '')}>
              All tags{#if !tagFilter}<Check size={16}/>{/if}
            </button>
            {#each matchingTags as tag}
              <button aria-pressed={tagFilter === tag} onclick={() => switchView(view, filter, tag)}>
                {tag}{#if tagFilter === tag}<Check size={16}/>{/if}
              </button>
            {:else}
              <p>No matching tags</p>
            {/each}
          </div>
        {/if}
      </div>
    {/if}
    {#if !gallery}
    <div class="filter" {@attach node => filterOpen ? dismiss(node, () => filterOpen = false) : undefined}>
      <button class={['filter-btn', { filtered: filter !== 'All entries' }]} aria-expanded={filterOpen}
        onclick={() => filterOpen = !filterOpen} aria-label="Filter entries">
        <SlidersHorizontal size={17} strokeWidth={1.8}/>
        <span>{filter === 'All entries' ? 'Filter' : filter}</span>
        <ChevronDown size={15}/>
      </button>
      {#if filterOpen}
        <div class="menu">
          {#each filters as option, i}
            {#if i === 1 || i === 4}<hr/>{/if}
            <button aria-pressed={filter === option} onclick={() => switchView(view, option)}>
              {option}{#if filter === option}<Check size={16}/>{/if}
            </button>
          {/each}
        </div>
      {/if}
    </div>
    {#if !map}
    <div class="segment">
      <button aria-label="Card view" title="Card view" aria-pressed={!compact} onclick={() => setCompact(false)}>
        <GalleryVertical size={18} strokeWidth={1.8}/>
      </button>
      <button aria-label="Compact view" title="Compact view" aria-pressed={compact} onclick={() => setCompact(true)}>
        <List size={20} strokeWidth={1.8}/>
      </button>
    </div>
    {/if}
    {/if}
  </div>
{/snippet}

<main class={{ map }}>
  <h1 class="sr">{view}</h1>
  {#if loading}
    <div class="loading" aria-label="Loading entries"></div>
  {:else if error}
    <div class="empty">
      <h2>Couldn’t load your diary</h2>
      <p>{error}</p>
      <button class="secondary" onclick={refresh}>Try again</button>
    </div>
  {:else if map}
    <MapView bind:this={mapView} {groups} {controls} {read} {edit}
      filtered={!!tagFilter || filter !== 'All entries'} clear={() => switchView('Map', 'All entries', '')} />
  {:else if !groups.length}
    <div class="empty">
      <img width="58" src="/mark.svg" alt="" />
      <h2>{tagFilter ? `No matching ${gallery ? 'photos' : 'entries'} for “${tagFilter}”` : gallery ? 'No photos yet' : filter === 'All entries' ? 'Your first entry' : 'No matching entries'}</h2>
      {#if tagFilter || filter !== 'All entries'}
        <button class="secondary" onclick={() => switchView(view, 'All entries', '')}>Clear filter</button>
      {:else}
        <p>{gallery ? 'Photos added to your entries will appear here.' : 'Write a few words or add a photo to begin.'}</p>
        <button class="primary" onclick={() => edit()}><Plus size={18}/> New entry</button>
      {/if}
    </div>
  {:else}
    <div class={['content', { journey: !gallery, compact: !gallery && compact }]}>
      {#each groups as group, i (group.year)}
        <section id="year-{group.year}" data-year={group.year}>
          <div class="year">
            {#if !gallery}<Trail to="first" {compact} />{/if}
            <h2>{group.year}</h2>
            <span class="total">{group.count} {gallery
              ? group.count === 1 ? 'photo' : 'photos'
              : group.count === 1 ? 'entry' : 'entries'}</span>
            <div class="rule"></div>
            {#if i === 0 && (!gallery || tags.length)}{@render controls()}{/if}
          </div>
          {#if gallery}
            <div class="gallery">
              {#each group.items as entry (entry.id)}
                {#each entry.photos as photo, index (photo)}
                  <button class="tile" id={index === 0 ? `album-${entry.id}` : undefined}
                    aria-label="{entry.heading}, photo {index+1}" onclick={() => read(entry, index)}>
                    <img loading="lazy" src={photoUrl(photo)} alt="" />
                    <span><b>{entry.heading}</b>{fullDate(entry)}</span>
                  </button>
                {/each}
              {/each}
            </div>
          {:else}
            <div class="timeline">
              {#each group.items as entry, j (entry.id)}
                <EntryCard {entry} {compact}
                  scene={i * 2 + j} to={j + 1 < group.items.length ? 'next' : i + 1 < groups.length ? 'year' : 'end'}
                  open={index => read(entry, index)}
                  preview={e => schedulePreview(e, entry)} {cancelPreview}
                  edit={() => edit(entry)} remove={() => confirmDelete(entry)} />
              {/each}
            </div>
          {/if}
        </section>
      {/each}
    </div>
    <aside aria-label="Jump to year">
      <button class="today" onclick={() => jump()}><ArrowUp size={14} />Today</button>
      <div class="scale" style:--units={groups.length}>
        {#each groups as group, i}
          <button aria-current={current === group.year ? 'true' : undefined}
            onclick={() => jump(i ? `year-${group.year}` : undefined)}>
            {group.year}
            <span></span>
          </button>
          {#if i < groups.length - 1}<div class="ticks"></div>{/if}
        {/each}
      </div>
    </aside>
  {/if}
</main>

{#if overlay?.kind === 'read'}
  {const { entry, index, preview } = $derived(overlay)}
  <Reader {entry} {index} {preview} {close} edit={() => edit(entry)} remove={() => confirmDelete(entry)}/>
{:else if overlay?.kind === 'editor'}
  <Editor entry={overlay.entry} locate={overlay.locate} available={tags} {close} {saved} />
{:else if overlay?.kind === 'remove'}
  {const entry = $derived(overlay.entry)}
  <Dialog label="Delete entry" close={() => !deleting && close()}>
    <div class="confirm">
      <h2>Delete entry?</h2>
      <p>“{entry.heading}”{entry.photos.length ? ' and its photos' : ''} will be permanently deleted.</p>
      {#if deleteError}<p class="error">{deleteError}</p>{/if}
      <div>
        <button class="secondary" disabled={deleting} onclick={close}>Cancel</button>
        <button class="danger" disabled={deleting} onclick={() => remove(entry)}>Delete entry</button>
      </div>
    </div>
  </Dialog>
{:else if overlay?.kind === 'search'}
  <Dialog label="Search entries" width="640px" {close} focus="input">
    <div class="search">
      <div class="input">
        <Search size={22} />
        <input bind:value={query} aria-label="Search entries" placeholder="Search your diary…"
          onkeydown={e => { if (e.key === 'Enter' && results.length) read(results[0]); }}/>
        <button class="icon" aria-label="Close search" onclick={close}><X size={20}/></button>
      </div>
      <div class="results">
        <p>{query ? `${results.length} ${results.length === 1 ? 'result' : 'results'}` : 'Recent entries'}</p>
        {#each results as entry (entry.id)}
          <button onclick={() => read(entry)}>
            <span>{entry.heading}<small>{fullDate(entry)}</small></span>
            {#if entry.photos.length}<img src={photoUrl(entry.photos[0])} alt="" />{/if}
          </button>
        {:else}
          <p>Try a different word or date.</p>
        {/each}
      </div>
    </div>
  </Dialog>
{/if}

{#if notice}<div class="toast" role="status"><Check size={17}/>{notice}</div>{/if}

<style>
  header {
    background: var(--paper);
    border-bottom: 1px solid var(--rule);
    position: sticky;
    top: 0;
    z-index: 8;
  }
  .bar, nav, .right, .controls, .year { display: flex; align-items: center; }
  .bar {
    max-width: 1540px;
    padding: 0 clamp(34px, 5.2vw, 94px);
    margin: auto;
    height: calc(var(--header) - 1px);
    justify-content: space-between;
    position: relative;
  }
  .brand { gap: 10px; font: 580 32px/1 var(--serif); letter-spacing: -.05em; }
  .brand span { padding-top: 6px; }
  nav { position: absolute; left: 50%; transform: translateX(-50%); height: 100%; gap: 34px; }
  nav button {
    height: 100%;
    font-size: 15px;
    font-weight: 530;
    position: relative;
    color: var(--muted);
    gap: 9px;
    padding: 2px 3px 0;
  }
  nav button:hover, nav button[aria-pressed=true] { color: var(--ink); }
  nav button[aria-pressed=true] :global(svg) { color: var(--accent); }
  nav button[aria-pressed=true]::after {
    content: ''; position: absolute; inset: auto 0 -1px; background: var(--accent);
    height: 3px; border-radius: 2px;
  }
  .right { gap: 20px; }
  .right .primary { padding-left: 17px; }
  main {
    margin: auto;
    padding: 36px 0 120px;
    width: min(1240px, 91%);
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
  }
  main.map { width: 100%; padding: 0; margin: 0; height: calc(100dvh - var(--header)); min-height: 430px; }
  .map .controls { gap: 0; margin: 0; }
  .map .filter-btn { min-height: 44px; padding: 0 16px; }
  .map .filter { border-left: 1px solid var(--rule); }
  .map .filter .menu { left: 0; right: auto; }
  .content { width: calc(100% - clamp(110px, 10.1vw, 144px)); }
  .journey {
    /* Each trail segment runs from its own stop to the next stop or year flag. */
    --axis: clamp(210px, 19.5vw, 272px);
    --gutter: clamp(36px, 3.4vw, 50px);
    --stop: 54px;
    --spacing: 36px;
    --year-height: 68px;
    --flag: 50px;
    --year-space: 36px;
    --year-gap: 62px;
  }
  .compact {
    --axis: clamp(168px, 15vw, 210px);
    --stop: 46px;
    --spacing: 14px;
    --year-gap: 48px;
  }
  section + section { margin-top: var(--year-gap, 60px); }
  section, .tile { scroll-margin-top: calc(var(--header) + 35px); }
  .year { position: relative; gap: 19px; margin-bottom: var(--year-space, 29px); }
  .journey .year { height: var(--year-height); padding-left: calc(var(--axis) / 13 + 52px); }
  .year h2 { font-size: 60px; line-height: 1; padding-top: 7px; letter-spacing: -.05em; }
  .total { color: var(--muted); font-size: 14px; white-space: nowrap; }
  .rule { height: 1px; background: var(--rule); flex: 1; margin: 0 5px; }
  .controls { gap: 17px; }
  .filter { position: relative; z-index: 5; }
  .filter-btn { font-size: 14px; font-weight: 550; gap: 9px; min-height: 40px; }
  .filter-btn:hover, .filtered { color: #b9411e; }
  .filter .menu { min-width: 180px; }
  .filter .menu button { justify-content: space-between; }
  .tag-filter .filter-btn span { max-width: 120px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tag-filter .menu { width: min(230px, 85vw); max-height: 48dvh; overflow: auto; }
  .tag-filter label { display: flex; align-items: center; gap: 8px; padding: 10px; color: var(--muted);
    border-bottom: 1px solid var(--rule); margin-bottom: 4px; }
  .tag-filter input { min-width: 0; font-size: 14px; outline: none; color: var(--ink); }
  .tag-filter label:focus-within { border-color: var(--accent); }
  .tag-filter p { padding: 10px; color: var(--muted); font-size: 14px; }
  .tag-filter button, .empty h2 { overflow-wrap: anywhere; }
  .tag-filter button { text-align: left; }
  .tag-filter button[aria-pressed=true] { color: #b9411e; }
  .filter hr { border: none; border-top: 1px solid var(--rule); margin: 5px 7px; }
  .segment button { width: 40px; height: 33px; }
  .timeline { display: grid; gap: var(--spacing); grid-template-columns: minmax(0, 1fr); }
  aside {
    position: sticky;
    top: max(calc(var(--header) + 20px), 29vh);
    display: flex;
    align-items: flex-end;
    flex-direction: column;
    gap: 22px;
    color: var(--muted);
    font-size: 13px;
    font-weight: 550;
    max-height: 65vh; overflow-y: auto;
    scrollbar-width: thin;
    padding: 4px;
  }
  .today { gap: 4px; padding: 4px 0; }
  .today:hover, .scale button:hover { color: var(--ink); }
  .scale { display: flex; align-items: flex-end; flex-direction: column; }
  .scale button { gap: 12px; height: 22px; font-variant-numeric: tabular-nums; }
  .scale button span { height: 1.5px; width: 23px; background: #c5bfb3; }
  .scale button[aria-current] { color: #c2431d; font-weight: 700; }
  .scale button[aria-current] span { background: var(--accent); width: 32px; height: 2px; }
  .ticks {
    height: clamp(20px, 37vh / var(--units), 123px); width: 12px;
    background: repeating-linear-gradient(to bottom, #d6d2c9 0 1px, transparent 1px 11px);
  }
  .gallery { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
  .tile { aspect-ratio: 1.12; position: relative; overflow: hidden; border-radius: 15px; }
  .tile img { width: 100%; height: 100%; object-fit: cover; transition: transform .45s; }
  .tile:hover img { transform: scale(1.05); }
  .tile span {
    display: flex; flex-direction: column; align-items: flex-start;
    gap: 4px; font-size: 13px; padding: 48px 19px 17px; color: white; text-align: left;
    position: absolute; inset: auto 0 0; background: linear-gradient(transparent, #14110bcc);
    opacity: 0; transition: opacity .25s;
  }
  .tile b { font: 500 25px/1.1 var(--serif); letter-spacing: -.03em; overflow-wrap: anywhere; }
  .tile:hover span, .tile:focus-visible span { opacity: 1; }
  .loading, .empty { margin: 12vh auto; }
  .loading { width: 35px; aspect-ratio: 1; border-radius: 50%; border: 3px solid var(--rule);
    border-right-color: var(--accent); animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .empty { display: grid; gap: 18px; justify-items: center; text-align: center; }
  .empty h2 { font-size: 40px; }
  .empty p, .confirm p { color: var(--muted); }
  .confirm { padding: 34px; }
  .confirm h2 { font-size: 34px; }
  .confirm p { margin: 12px 0 26px; overflow-wrap: anywhere; }
  .confirm div { display: flex; justify-content: flex-end; gap: 12px; }
  .search { height: min(560px, 76dvh); display: flex; flex-direction: column; }
  .input { padding: 18px 22px; display: flex; align-items: center; gap: 12px; border-bottom: 1px solid var(--rule); }
  .input input { flex: 1; min-width: 0; outline: 0; font-size: 18px; }
  .results { overflow: auto; padding: 14px; }
  .results p { color: var(--muted); font-size: 14px; padding: 0 10px 12px; }
  .results button { padding: 10px 12px; width: 100%; justify-content: space-between; text-align: left; border-radius: 12px; }
  .results button:hover { background: var(--faint); }
  .results span { font-weight: 540; overflow-wrap: anywhere; }
  .results small { color: var(--muted); display: block; font-size: 13px; font-weight: 400; }
  .results img { width: 66px; height: 44px; object-fit: cover; border-radius: 7px; }
  .toast {
    display: flex; gap: 10px; align-items: center;
    position: fixed; bottom: 32px; left: 50%; translate: -50% 0;
    background: #292822; color: white; padding: 13px 21px; border-radius: 24px;
    font-size: 14px; animation: appear .2s; z-index: 10; white-space: nowrap;
  }
  @media (max-width: 1100px) {
    main { width: 93%; }
    .journey { --gutter: 32px; }
  }
  @media (max-width: 970px) {
    aside { display: none; }
    .content { width: 100%; }
    .bar { padding: 0 4%; }
    .right { gap: 12px; }
    nav { gap: 20px; }
  }
  @media (max-width: 850px) {
    .journey { --axis: 175px; --gutter: 27px; }
  }
  @media (max-width: 810px) {
    .right { gap: 4px; }
    .right .primary span { display: none; }
    .right .primary { padding: 0; width: 38px; min-height: 38px; }
  }
  @media (max-width: 700px) {
    .bar { padding: 0 16px; }
    .brand { font-size: 26px; gap: 7px; }
    .brand img { width: 31px; height: auto; }
    .right { gap: 3px; }
    nav { gap: 10px; left: auto; right: 112px; transform: none; }
    nav button { font-size: 13px; padding: 0 3px; }
    nav button :global(svg) { display: none; }
    main { width: auto; margin: 0 16px 0 12px; padding-top: 22px; }
    .journey {
      --axis: clamp(24px, 7vw, 50px);
      --gutter: 24px;
      --stop: 14px;
      --spacing: 25px;
      --year-height: 52px;
      --flag: 39px;
      --year-space: 23px;
      --year-gap: 35px;
    }
    .compact { --spacing: 17px; }
    .journey .year { padding-left: calc(var(--axis) + var(--gutter)); }
    .year { gap: 10px; margin-bottom: var(--year-space, 15px); }
    .year h2 { font-size: 45px; }
    .year .rule { display: none; }
    .total { font-size: 13px; overflow: hidden; text-overflow: ellipsis; }
    .controls { gap: 7px; margin-left: auto; }
    .segment { padding: 3px; }
    .segment button { width: 33px; height: 30px; }
    .filter-btn span, .filter-btn :global(svg:last-child) { display: none; }
    .filter-btn { width: 32px; }
    .map .filter-btn { width: 42px; padding: 0; min-height: 40px; }
    .map .filter .menu { left: -78px; }
    .journey .tag-filter .menu { right: -118px; }
    .gallery { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .tile { border-radius: 10px; }
    .tile span { display: none; }
    section + section { margin-top: var(--year-gap, 35px); }
  }
  @media (max-width: 465px) {
    nav { gap: 4px; right: 104px; }
    nav button { width: 33px; font-size: 0; gap: 0; }
    nav button :global(svg) { display: initial; }
  }
  @media (max-width: 345px) {
    .brand span { display: none; }
  }
  @media (max-width: 389px) {
    .year { gap: 8px; }
    .year h2 { font-size: 42px; }
    .total { font-size: 12px; }
  }
  @media (max-width: 369px) {
    .total { display: none; }
  }
  @media (max-width: 355px) {
    .bar { padding: 0 12px; }
    .brand { font-size: 23px; gap: 5px; }
    .brand img { width: 26px; }
  }
</style>
