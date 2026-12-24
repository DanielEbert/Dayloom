<script lang="ts">
  import { onDestroy, untrack } from 'svelte';
  import { ImagePlus, Paintbrush, Plus, Search, X } from '@lucide/svelte';
  import Dialog from './Dialog.svelte';
  import ImageSearch from './ImageSearch.svelte';
  import PhotoStage from './PhotoStage.svelte';
  import TagEditor from './TagEditor.svelte';
  import LocationEditor from './LocationEditor.svelte';
  import { api, message, periodOf, periods, photoUrl, siteName, today, type Entry, type Place, type WebImage } from './diary';

  let { entry, available, close, saved, locate = false }: {
    locate?: boolean;
    available: string[];
    entry?: Entry;
    close: () => void;
    saved: (id: number, isEdit: boolean) => void;
  } = $props();

  type DraftPhoto = { url: string; id?: number; file?: File; ai?: boolean; source?: string; origin?: string };
  const initial = untrack(() => entry);
  const when = initial?.date ?? today();
  const months = Array.from({ length: 12 }, (_, i) =>
    new Date(2000, i, 1).toLocaleDateString('en-US', { month: 'long' })
  );
  let period = $state(periodOf(when));
  let day = $state(when + '-01'.repeat(3 - when.split('-').length));
  let time = $state(initial?.time ?? '');
  let heading = $state(initial?.heading ?? '');
  let body = $state(initial?.body ?? '');
  let tags = $state<string[]>(initial?.tags.slice() ?? []);
  let tagQuery = $state('');
  let place = $state.raw<Place | null>(initial?.location ?? null);
  let locationQuery = $state('');
  const moved = $derived(place !== (initial?.location ?? null));
  let photos = $state<DraftPhoto[]>(initial?.photos.map(id => ({
    id, url: photoUrl(id), ai: initial.ai_photos.includes(id), source: initial.sources[id]
  })) ?? []);
  let picker = $state<HTMLInputElement>();
  let busy = $state(false);
  let drawing = $state(false);
  let finding = $state(false);
  let importing = $state(0);
  let error = $state('');
  let dragging = $state(false);
  let discarding = $state(false);
  let viewing = $state<number | null>(null);
  const described = $derived(!!(heading.trim() || body.trim() || place));
  const date = $derived(day.slice(0, period === 'Day' ? 10 : period === 'Month' ? 7 : 4));
  const changed = $derived(date !== when || (period === 'Day' && time !== (initial?.time ?? '')) ||
    moved || !!locationQuery.trim() ||
    heading !== (initial?.heading ?? '') || body !== (initial?.body ?? '') ||
    !!tagQuery.trim() || tags.length !== (initial?.tags.length ?? 0) || tags.some((tag, i) => tag !== initial?.tags[i]) ||
    photos.length !== (initial?.photos.length ?? 0) || photos.some((p, i) => p.id !== initial?.photos[i]));

  function changeYear(year: string) {
    day = year.padStart(4, '0') + (day.slice(4, 7) || '-01') + '-01';
  }
  function add(files: FileList | null) {
    if (!files) return;
    error = '';
    for (const file of files) {
      if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
        error = 'Some files were skipped. Choose JPEG, PNG or WebP photos.';
        continue;
      }
      photos.push({ file, url: URL.createObjectURL(file) });
    }
    if (picker) picker.value = '';
  }
  function paste(e: ClipboardEvent) {
    const data = e.clipboardData;
    if (busy || discarding || viewing !== null || finding || !data?.files.length) return;
    // Office apps copy rich text together with a picture of it. Keep the text when pasting into a field.
    const typing = e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement;
    if (typing && data.getData('text/plain') && data.getData('text/html')) return;
    e.preventDefault();
    add(data.files);
  }
  function dropPhoto(i: number) {
    const [item] = photos.splice(i, 1);
    if (item.file) URL.revokeObjectURL(item.url);
  }
  onDestroy(() => {
    for (const item of photos) if (item.file) URL.revokeObjectURL(item.url);
  });
  function cancel() {
    if (busy) return;
    if (changed) discarding = !discarding;
    else close();
  }

  function draft(photos: DraftPhoto[]) {
    const form = new FormData();
    form.set('date', date);
    form.set('time', period === 'Day' ? time : '');
    form.set('heading', heading);
    form.set('body', body);
    for (const tag of tags) form.append('tags', tag);
    photos.forEach((photo, i) => {
      const key = photo.file ? `new-${i}` : String(photo.id);
      form.append('photos', key);
      if (photo.file) form.append(key, photo.file);
      if (photo.ai) form.append('ai', key);
      if (photo.file && photo.source) form.set(`source-${key}`, photo.source);
    });
    return form;
  }
  function draftWithPlace(photos: DraftPhoto[]) {
    const form = draft(photos);
    if (place) {
      form.set('location', place.name);
      form.set('country', place.country);
    }
    return form;
  }
  async function illustrate() {
    if (drawing) return;
    drawing = true;
    error = '';
    try {
      const image = await api<Blob>('/api/images/generate', 'POST', draftWithPlace([]));
      const file = new File([image], 'illustration.png', { type: image.type });
      photos.push({ file, url: URL.createObjectURL(file), ai: true });
    } catch (e) {
      error = message(e);
    } finally {
      drawing = false;
    }
  }
  async function searches() {
    return (await api<{ queries: string[] }>('/api/images/queries', 'POST', draftWithPlace([]))).queries;
  }
  async function addWebImage(image: WebImage) {
    const form = new FormData();
    form.set('url', image.url);
    importing++;
    try {
      const data = await api<Blob>('/api/images/import', 'POST', form);
      const file = new File([data], 'web.webp', { type: data.type });
      photos.push({ file, url: URL.createObjectURL(file), source: image.source, origin: image.url });
    } finally {
      importing--;
    }
  }
  function removeWebImage(image: WebImage) {
    const i = photos.findIndex(photo => photo.origin === image.url);
    if (i >= 0) dropPhoto(i);
  }
  const own = (photo: DraftPhoto) => !photo.ai && !photo.source;
  async function suggest() {
    // The backend looks at the first six photos, so don't upload more. Illustrations and web images aren't the user's.
    const form = draftWithPlace(photos.filter(own).slice(0, 6));
    return (await api<{ tags: string[] }>('/api/tags/suggest', 'POST', form)).tags;
  }

  async function submit(e: SubmitEvent) {
    e.preventDefault();
    if (busy || drawing || importing || discarding) return;
    error = '';
    if (!heading.trim()) {
      error = 'Give your entry a heading.';
      return;
    }
    if (locationQuery.trim()) {
      error = 'Select a location from the list or clear the location field.';
      return;
    }
    if (photos.reduce((sum, photo) => sum + (photo.file?.size ?? 0), 0) > 63 * 1024 * 1024) {
      error = 'Choose less than 63 MB of new photos per save.';
      return;
    }
    const form = draft(photos);
    if (moved) {
      form.set('location', place?.name ?? '');
      if (place) {
        form.set('country', place.country);
        form.set('lat', String(place.lat));
        form.set('lng', String(place.lng));
      }
    }
    if (tagQuery.trim()) form.append('tags', tagQuery);
    busy = true;
    try {
      const result = await api<{ id: number }>(
        `/api/entries${initial ? '/' + initial.id : ''}`, initial ? 'PUT' : 'POST', form
      );
      saved(result.id, !!initial);
    } catch (e) {
      error = message(e);
      busy = false;
    }
  }
</script>

<svelte:window onpaste={paste}/>

<Dialog label={initial ? 'Edit entry' : 'New entry'} close={cancel} width="700px"
  focus={locate ? 'input[aria-label="Location"]' : '#heading'}>
  {#if discarding}
    <div class="discard">
      <h2>Discard changes?</h2>
      <p>Your unsaved changes will be lost.</p>
      <footer>
        <button class="secondary" onclick={cancel}>Keep writing</button>
        <button class="danger" onclick={close}>Discard</button>
      </footer>
    </div>
  {:else}
    <form onsubmit={submit}>
      <div class="top">
        <h2>{initial ? 'Edit entry' : 'New entry'}</h2>
        <button class="icon" aria-label="Close editor" type="button" onclick={cancel}><X size={21}/></button>
      </div>
      <fieldset disabled={busy}>
        <div class="date-row">
          <div class="segment">
            {#each periods as option}
              <button type="button" aria-pressed={option === period} onclick={() => {
                if (!day) day = today();
                period = option;
              }}>{option}</button>
            {/each}
          </div>
          {#if period === 'Day'}
            <input aria-label="Date" type="date" required min="0001-01-01" max="9999-12-31" bind:value={day} />
            <label>
              <span>Time</span>
              <input aria-label="Time (optional)" title="Optional time" type="time" bind:value={time} />
            </label>
          {:else}
            {#if period === 'Month'}
              <select aria-label="Month" value={day.slice(5, 7)}
                onchange={e => day = day.slice(0, 4) + '-' + e.currentTarget.value + '-01'}>
                {#each months as month, i}
                  <option value={String(i + 1).padStart(2, '0')}>{month}</option>
                {/each}
              </select>
            {/if}
            <input aria-label="Year" type="number" min="1" max="9999" required
              value={Number(day.slice(0, 4))} oninput={e => changeYear(e.currentTarget.value)}/>
          {/if}
        </div>
        <input id="heading" aria-label="Heading" placeholder="Heading" required maxlength="160" bind:value={heading}/>
        <textarea aria-label="Body" placeholder="What would you like to remember?" bind:value={body}
          maxlength="100000" rows="5"></textarea>
        <TagEditor {available} bind:tags bind:query={tagQuery} {suggest}
          suggestable={described || photos.some(own)}/>
        <LocationEditor bind:place bind:query={locationQuery}/>
        <input hidden type="file" accept="image/png,image/jpeg,image/webp" multiple
          bind:this={picker} onchange={e => add(e.currentTarget.files)} />
        {#if photos.length}<div class="caption">Photos</div>{/if}
        <div class={['photos', { dragging }]}
          role="group" aria-label="Entry photos"
          ondragover={e => { e.preventDefault(); dragging = true; }}
          ondragleave={() => dragging = false}
          ondrop={e => { e.preventDefault(); dragging = false; add(e.dataTransfer?.files ?? null); }}>
          {#each photos as photo, i (photo.url)}
            <div class="thumb">
              <button class="view" type="button" aria-label="View photo {i + 1}" onclick={() => viewing = i}>
                <img src={photo.url} alt="" />
              </button>
              {#if photo.ai}<span class="ai-label" title="AI-generated illustration">AI</span>
              {:else if photo.source}
                <a class="ai-label" href={photo.source} target="_blank" rel="noopener noreferrer"
                  title="Found on {siteName(photo.source)}">Web</a>
              {/if}
              {#if i === 0}<span class="cover">Cover</span>{:else}
                <button class="cover" type="button" aria-label="Make photo {i + 1} the cover"
                  onclick={() => { photos = [photo, ...photos.filter((_, n) => n !== i)]; }}>Set cover</button>
              {/if}
              <button class="remove" type="button" aria-label="Remove photo {i + 1}" onclick={() => dropPhoto(i)}>
                <X size={14}/>
              </button>
            </div>
          {/each}
          <button type="button" class={['upload', { small: photos.length > 0 }]}
            aria-label="Add photos" onclick={() => picker?.click()}>
            {#if photos.length}<Plus size={23}/>{:else}
              <ImagePlus size={22} strokeWidth={1.7}/>
              <span>Add photos <small>or drop or paste them here</small></span>
            {/if}
          </button>
          <button type="button" class={['upload', { small: photos.length > 0 }]} aria-label="Find images"
            title="Sends this draft’s text, date and location to OpenRouter to suggest searches, and searches to Serper"
            onclick={() => finding = true}>
            <Search size={22} strokeWidth={1.7}/>
            {#if !photos.length}<span>Find images <small>on the web</small></span>{/if}
          </button>
          {#if !photos.length}
            <button type="button" class="upload" disabled={drawing || !described}
              title="Sends this draft’s text, date and location to OpenRouter" onclick={illustrate}>
              <Paintbrush size={22} strokeWidth={1.7}/>
              <span aria-live="polite">{drawing ? 'Painting…' : 'Create illustration'} <small>with AI</small></span>
            </button>
          {/if}
        </div>
        {#if error}<p role="alert" class="error">{error}</p>{/if}
      </fieldset>
      <footer>
        <button class="secondary" type="button" disabled={busy} onclick={cancel}>Cancel</button>
        <button class="primary" type="submit" disabled={busy || drawing || importing > 0}>
          {busy ? 'Saving…' : importing ? 'Adding image…' : initial ? 'Save changes' : 'Save entry'}
        </button>
      </footer>
    </form>
  {/if}
</Dialog>

<!-- Kept outside the editor dialog so that their clicks don't bubble there and close it. -->
{#if finding}
  <ImageSearch added={photos.flatMap(photo => photo.origin ?? [])} add={addWebImage} remove={removeWebImage}
    suggest={described ? searches : undefined} close={() => finding = false}/>
{/if}
{#if viewing !== null}
  <Dialog label="Photo preview" close={() => viewing = null} width="94vw" focus=".viewer">
    <div class="viewer" tabindex="-1">
      <PhotoStage urls={photos.map(photo => photo.url)} ai={photos.map(photo => !!photo.ai)}
        sources={photos.map(photo => photo.source)} label={heading.trim() || 'Entry'} zoomed
        bind:index={() => viewing ?? 0, i => viewing = i} toggle={() => viewing = null}/>
      <button class="exit icon glass" type="button" aria-label="Close photo" onclick={() => viewing = null}>
        <X size={21}/>
      </button>
    </div>
  </Dialog>
{/if}

<style>
  form, .discard { padding: 31px 35px 26px; }
  .top, footer { display: flex; align-items: center; justify-content: space-between; }
  .top { margin-bottom: 24px; }
  .top .icon { background: var(--faint); }
  h2 { font-size: 34px; padding-top: 6px; }
  fieldset { padding: 0; border: 0; margin: 0; min-width: 0; }
  .date-row, .date-row label { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  .date-row { padding-bottom: 23px; border-bottom: 1px solid var(--rule); }
  .date-row label { gap: 7px; color: var(--muted); font-size: 13px; }
  .segment button { min-width: 60px; height: 32px; }
  .date-row input, select {
    color: var(--ink); font-size: 14px; padding: 0 11px; height: 40px;
    border: 1px solid var(--rule); border-radius: 10px; background: white;
  }
  input[type=number] { width: 96px; }
  input:focus-visible, select:focus-visible { outline: 2px solid #ec5a3266; }
  #heading, textarea { width: 100%; outline: 0; display: block; }
  #heading { font: 500 37px/1.35 var(--serif); letter-spacing: -.03em; margin: 24px 0 9px; }
  textarea { font-size: 16px; line-height: 1.65; resize: vertical; min-height: 100px; }
  ::placeholder { color: #a6a199; }
  .caption { margin-top: 16px; font-size: 14px; font-weight: 600; }
  .photos { display: flex; gap: 14px; flex-wrap: wrap; padding: 13px 0; border-radius: 12px; }
  .photos.dragging, .upload:hover { background: var(--faint); }
  .upload {
    flex: 1 1 180px; padding: 0 14px; border: 1px dashed #c9c4ba; border-radius: 12px;
    height: 86px; background: #f9f8f4; font-weight: 600; font-size: 14px;
  }
  .upload:disabled { background: none; }
  .upload.small { flex: none; padding: 0; }
  .upload small { color: var(--muted); font-weight: 400; font-size: 14px; }
  .thumb, .small { width: 93px; height: 78px; position: relative; }
  .thumb img { width: 100%; height: 100%; object-fit: cover; border-radius: 9px; }
  .view { width: 100%; height: 100%; border-radius: 9px; cursor: zoom-in; }
  .thumb .ai-label { position: absolute; top: 4px; left: 5px; }
  .thumb span.ai-label { pointer-events: none; }
  .thumb a.ai-label { text-decoration: none; }
  .cover, .remove { position: absolute; background: #24231fdf; color: white; }
  .cover { bottom: 4px; left: 5px; font-size: 11px; padding: 1px 6px; border-radius: 10px; }
  button.cover { background: #fffefae6; color: var(--ink); }
  button.cover:hover { background: white; }
  .remove { top: -6px; right: -6px; width: 24px; height: 24px; border-radius: 50%; border: 2px solid white; }
  footer { margin-top: 16px; gap: 10px; justify-content: flex-end; }
  .viewer { position: relative; outline: 0; }
  .exit { position: absolute; right: 20px; top: 20px; }
  .discard p { color: var(--muted); margin: 8px 0 26px; }
  @media (max-width: 700px) {
    form, .discard { padding: 22px 18px; }
    .segment { width: 100%; }
    .segment button { flex: 1; }
    .date-row { gap: 10px; }
    .date-row input { padding: 0 7px; }
    .date-row label span, .upload small { display: none; }
    #heading { font-size: 31px; }
    .thumb, .small { width: 76px; height: 65px; }
    .upload { height: 65px; }
    textarea { height: 115px; }
    .exit { right: 11px; top: 11px; }
  }
</style>
