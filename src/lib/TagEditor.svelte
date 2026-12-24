<script lang="ts">
  import { tick } from 'svelte';
  import { Plus, Tag, X } from '@lucide/svelte';

  let { available, tags = $bindable(), query = $bindable() }: {
    available: string[];
    tags: string[];
    query: string;
  } = $props();

  let input: HTMLInputElement;
  let list: HTMLDivElement;
  let active = $state(-1);
  const name = $derived(query.trim().replace(/\s+/g, ' '));
  const key = $derived(name.toLowerCase());
  const matches = $derived(available.filter(tag =>
    !tags.includes(tag) && tag.toLowerCase().includes(key)
  ).sort((a, b) => Number(b.toLowerCase().startsWith(key)) - Number(a.toLowerCase().startsWith(key))));
  const duplicate = $derived(tags.some(tag => tag.toLowerCase() === key));
  const create = $derived(name && !duplicate && !matches.some(tag => tag.toLowerCase() === key));
  // Keep the best completion and the option to create a shorter name together.
  const options = $derived(create ? [...matches.slice(0, 1), name, ...matches.slice(1)] : matches);
  const highlighted = $derived(active >= 0 ? active : name && !duplicate ? 0 : -1);

  function add(tag: string) {
    tags = [...tags, tag];
    query = '';
    active = -1;
    list.scrollTop = 0;
    input.focus();
  }

  async function navigate(e: KeyboardEvent) {
    if (e.isComposing) return;
    if (e.key === 'Enter') {
      e.preventDefault();
      if (options[highlighted]) add(options[highlighted]);
    } else if (e.key === 'Escape' && (query || active >= 0)) {
      e.preventDefault();
      query = '';
      active = -1;
    } else if (options.length && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      e.preventDefault();
      const step = e.key === 'ArrowDown' ? 1 : -1;
      active = active < 0 ? (step === 1 ? 0 : options.length - 1)
        : (active + step + options.length) % options.length;
      await tick();
      document.getElementById(`suggestion-${active}`)?.scrollIntoView({ block: 'nearest' });
    }
  }
</script>

<div class="tags">
  <div class="field">
    <Tag size={16}/>
    {#each tags as tag}
      <button type="button" class="tag" aria-label="Remove tag {tag}"
        onclick={() => { tags = tags.filter(t => t !== tag); active = -1; }}>
        {tag}<X size={13}/>
      </button>
    {/each}
    <input bind:this={input} bind:value={query} maxlength="50" autocomplete="off"
      placeholder="Find or add a tag…" aria-label="Tags" role="combobox"
      aria-autocomplete="list" aria-expanded={options.length > 0} aria-controls="suggestions"
      aria-activedescendant={highlighted >= 0 ? `suggestion-${highlighted}` : undefined}
      oninput={() => { active = -1; list.scrollTop = 0; }} onkeydown={navigate}/>
  </div>
  <div bind:this={list} id="suggestions" role="listbox" aria-label="Suggested tags">
    {#each options as tag, i}
      <button type="button" role="option" aria-selected={highlighted === i} id="suggestion-{i}"
        tabindex="-1" onclick={() => add(tag)}>
        {#if create && tag === name}<Plus size={14}/>Create “{tag}”{:else}{tag}{/if}
      </button>
    {/each}
  </div>
  {#if duplicate}<small role="status">Already added</small>{/if}
</div>

<style>
  .tags { margin: 15px 0 5px; color: var(--muted); }
  .field, #suggestions { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .field { padding: 6px 12px; border: 1px solid var(--rule); border-radius: 12px; background: white; }
  .field:focus-within { outline: 2px solid #ec5a3266; }
  input { flex: 1 1 145px; min-width: 0; height: 30px; color: var(--ink); outline: none; font-size: 14px; }
  #suggestions { max-height: 100px; overflow: auto; }
  #suggestions:not(:empty) { margin-top: 9px; }
  button { font-size: 13px; padding: 4px 10px; border: 1px solid var(--rule); border-radius: 20px;
    gap: 5px; overflow-wrap: anywhere; max-width: 100%; }
  button:hover, button[aria-selected=true] { color: #a74222; background: #fff0e8; border-color: #efb49f; }
</style>
