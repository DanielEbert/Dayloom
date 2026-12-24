<script lang="ts">
  import { Ellipsis, Images, Pencil, Trash2 } from '@lucide/svelte';
  import { dismiss, excerpt, fullDate, periodOf, photoUrl, shortDate, subDate, type Entry } from './diary';
  import Trail from './Trail.svelte';

  let { entry, compact, scene, to, open, edit, remove }: {
    entry: Entry;
    compact: boolean;
    scene: number;
    to: 'next' | 'year' | 'end';
    open: (index?: number) => void;
    edit: () => void;
    remove: () => void;
  } = $props();

  let menu = $state(false);
  let photos = $derived(entry.photos);
  let cover = $derived(photos.length > 0 && !compact);
  let snippet = $derived(excerpt(entry));
</script>

<article id="entry-{entry.id}" class={{ compact, cover }}>
  <Trail {to} {scene} long={cover} {compact} />
  <button class={['stop', periodOf(entry.date)]} onclick={() => open()}
    aria-label="Open {entry.heading}, {fullDate(entry)}">
    <time datetime={entry.date}>
      <span>{shortDate(entry.date)}</span>
      <small>{subDate(entry.date)}{entry.time && ` · ${entry.time}`}</small>
    </time>
    <span class="marker" aria-hidden="true"></span>
  </button>
  <div class="card">
    <button
      class="read"
      aria-label="Read {entry.heading}, {fullDate(entry)}"
      onclick={() => open()}
    >
      {#if photos.length}
        <span class="picture">
          <img class="main-image" loading="lazy" src={photoUrl(photos[0])} alt="" />
          <span class="badges">
            {#if cover}<span class="count glass"><Images size={15} strokeWidth={1.8} />{photos.length}</span>{/if}
            {#if entry.ai_photos.includes(photos[0])}<span class="ai-label" title="AI-generated illustration">AI</span>{/if}
          </span>
        </span>
      {/if}
      <span class={['copy', { album: cover && photos.length > 1 }]}>
        <span class="title">{entry.heading}</span>
        {#if snippet}<span class="excerpt">{snippet}</span>{/if}
        {#if entry.tags.length}
          <span class="tags-list">
            {#each entry.tags as tag}<span class={['tag', { glass: cover }]}>{tag}</span>{/each}
          </span>
        {/if}
      </span>
    </button>
    {#if cover && photos.length > 1}
      <button class="prints" aria-label="View more photos from {entry.heading}" onclick={() => open(1)}>
        {#each photos.slice(1, 4) as id}
          <img loading="lazy" src={photoUrl(id)} alt="" />
        {/each}
      </button>
    {/if}
    <div class="actions" {@attach node => menu ? dismiss(node, () => menu = false) : undefined}>
      <button class={['icon', { glass: cover }]} aria-label="Actions for {entry.heading}"
        aria-expanded={menu} onclick={() => menu = !menu}>
        <Ellipsis size={21} />
      </button>
      {#if menu}
        <div class="menu">
          <button onclick={() => { menu = false; edit(); }}><Pencil size={16}/> Edit entry</button>
          <button class="red" onclick={() => { menu = false; remove(); }}><Trash2 size={16}/> Delete</button>
        </div>
      {/if}
    </div>
  </div>
</article>

<style>
  article {
    padding-left: calc(var(--axis) + var(--gutter));
    position: relative;
    scroll-margin-top: calc(var(--header) + 32px);
  }
  .stop {
    --color: var(--accent);
    position: absolute;
    top: var(--stop);
    right: calc(100% - var(--axis) - 20px);
    translate: 0 -50%;
    padding: 4px 52px 4px 0;
    border-radius: 8px;
    min-height: 44px;
  }
  .Month { --color: #55816b; }
  .Year { --color: #c18a32; }
  .marker {
    position: absolute;
    color: var(--color);
    right: 20px;
    translate: 50% 0;
    width: 19px;
    height: 19px;
    background: currentColor;
    border: 4px solid var(--paper);
    box-shadow: 0 0 0 2px currentColor, 0 0 0 6px var(--paper);
    border-radius: 50%;
    transition: transform .24s;
  }
  article:has(button:hover, button:focus-visible) .marker { transform: scale(1.13); }
  .stop:is(:hover, :focus-visible) { color: color-mix(in srgb, var(--color) 72%, var(--ink)); }
  .stop, .read { scroll-margin-top: calc(var(--header) + 24px); }
  time { display: flex; align-items: flex-end; flex-direction: column; }
  time span {
    font: 520 32px/1.1 var(--serif);
    letter-spacing: -.035em;
    white-space: nowrap;
  }
  time small { color: var(--muted); font-size: 14px; white-space: nowrap; }
  .card { position: relative; }
  .read {
    width: 100%;
    background-color: #fff;
    text-align: left;
    border-radius: 20px;
    padding: 29px 64px 29px 32px;
    position: relative;
    justify-content: flex-start;
    min-height: 135px;
    overflow: hidden;
    box-shadow: 0 1px 3px #31260708, inset 0 0 0 1px var(--rule);
  }
  .read:hover {
    box-shadow: 0 6px 24px #3429090a, inset 0 0 0 1px #d6d1c7;
  }
  .copy { display: flex; flex-direction: column; position: relative; gap: 7px; min-width: 0; }
  .title {
    font: 500 31px/1.1 var(--serif);
    letter-spacing: -.035em;
    text-wrap: pretty;
    overflow-wrap: anywhere;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .excerpt {
    font-size: 16px;
    line-height: 1.52;
    color: #615e58;
    display: -webkit-box;
    -webkit-line-clamp: 3;
    line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
    overflow-wrap: anywhere;
  }
  .actions { position: absolute; right: 16px; top: 16px; color: var(--muted); }
  .cover .read {
    min-height: clamp(285px, 24.5vw, 345px);
    background: #655f53;
    align-items: flex-end;
    padding: 75px 36px 31px;
    color: white;
    isolation: isolate;
    box-shadow: 0 2px 6px #37260a0d;
  }
  .cover .read::before, .cover .main-image {
    position: absolute;
    inset: 0;
    height: 100%;
    width: 100%;
    z-index: -2;
    object-fit: cover;
    object-position: center;
    transition: transform 1.1s cubic-bezier(.17,.61,.25,1);
  }
  .cover .read::before {
    content: '';
    z-index: -1;
    background: linear-gradient(0deg, #0d0e0fc7, #11121561 33%, transparent 65%),
      linear-gradient(32deg, #080a0b50, transparent 47%);
  }
  .cover .read:hover .main-image { transform: scale(1.032); }
  .cover .read:hover { box-shadow: 0 6px 20px #37260a1a; }
  .cover .copy { text-shadow: 0 1px 6px #0e0a022e; gap: 5px; }
  .cover .album { width: calc(100% - 142px); }
  .cover .title { font-size: clamp(39px, 3.2vw, 48px); font-weight: 480; }
  .cover .excerpt { color: #fff; -webkit-line-clamp: 2; line-clamp: 2; max-width: 610px; }
  .cover .picture { display: contents; }
  .compact .picture { position: relative; flex: none; }
  .badges { position: absolute; top: 4px; left: 4px; display: flex; align-items: center; gap: 6px; }
  .cover .badges { top: 19px; left: 21px; }
  .cover .ai-label { font-size: 13px; padding: 4px 11px; border-radius: 24px; }
  .count {
    display: flex;
    align-items: center;
    font-size: 13px;
    font-weight: 550;
    padding: 5px 11px;
    gap: 7px;
    line-height: 1.4;
    border-radius: 24px;
  }
  .prints {
    position: absolute;
    bottom: 24px;
    right: 27px;
    gap: 0;
    padding: 8px;
  }
  .prints img {
    width: 58px;
    height: 66px;
    object-fit: cover;
    border-radius: 8px;
    border: 2.5px solid white;
    background: var(--faint);
    box-shadow: 0 3px 8px #0004, 0 1px 2px #0002;
    transition: transform .3s;
  }
  .prints img + img { margin-left: -22px; }
  .prints img:first-child { transform: rotate(-10deg); }
  .prints img:nth-last-child(2):not(:first-child) { transform: translateY(-4px); }
  .prints img:last-child { transform: rotate(9deg); }
  .prints img:only-child { transform: rotate(7deg); }
  .prints:hover img:first-child { transform: translate(-9px, -6px) rotate(-13deg); }
  .prints:hover img:last-child { transform: translate(6px, -7px) rotate(13deg); }
  .prints:hover img:nth-last-child(2):not(:first-child) { transform: translateY(-12px); }
  .compact .read { min-height: 92px; padding: 16px 65px 16px 21px; gap: 18px; border-radius: 15px; }
  .compact .main-image { width: 85px; height: 64px; object-fit: cover; border-radius: 9px; }
  .compact .title { font-size: 24px; }
  .compact .copy { gap: 2px; }
  .compact .excerpt { font-size: 14px; -webkit-line-clamp: 1; line-clamp: 1; }
  .compact time span { font-size: 25px; }
  .compact time small { font-size: 13px; }
  .compact .actions { top: 50%; transform: translateY(-50%); }
  .card:has(.menu) { z-index: 3; }
  @media (max-width: 850px) {
    .cover .read { padding: 62px 26px 26px; }
    .cover .title { font-size: 36px; }
    .cover .album { width: calc(100% - 100px); }
    .prints { bottom: 18px; right: 16px; }
    .prints img { width: 45px; height: 53px; }
    time span { font-size: 28px; }
    .excerpt { font-size: 15px; }
  }
  @media (max-width: 700px) {
    article { padding-top: 40px; }
    .stop {
      padding: 0 0 0 calc(20px + var(--gutter));
      left: calc(var(--axis) - 20px);
      right: auto;
    }
    .marker { right: auto; left: 20px; translate: -50% 0; width: 16px; height: 16px; }
    time { flex-direction: row; align-items: baseline; gap: 9px; }
    time span, .compact time span { font-size: 24px; }
    time small { font-size: 13px; }
    .read { padding: 22px 40px 22px 20px; border-radius: 16px; min-height: 108px; }
    .cover .read { padding: 84px 21px 22px; min-height: 260px; }
    .cover .title { font-size: 34px; }
    .title { font-size: 26px; }
    .cover .album { width: 100%; }
    .cover .excerpt, .excerpt { font-size: 14px; }
    .cover .read::before { background: linear-gradient(transparent 25%, #0c0a08cf); }
    .actions { right: 7px; top: 9px; }
    .cover .actions { right: 12px; top: 12px; }
    .prints { display: none; }
    .cover .badges { top: 14px; left: 15px; }
    .compact .read { padding: 12px 42px 12px 13px; gap: 10px; min-height: 78px; }
    .compact .main-image { width: 49px; height: 50px; }
    .compact .title { font-size: 21px; }
    .compact { padding-top: 34px; }
  }
</style>
