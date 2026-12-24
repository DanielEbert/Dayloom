<script lang="ts">
  import { onMount, type Snippet } from 'svelte';

  let { label, children, close, width = '480px', preview = false, focus, onpin }: {
    label: string;
    children: Snippet;
    close: () => void;
    width?: string;
    preview?: boolean;
    focus?: string;
    onpin?: () => void;
  } = $props();

  let dialog: HTMLDialogElement;
  let outside = false;
  function isOutside(e: MouseEvent) {
    const box = dialog.getBoundingClientRect();
    return e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom;
  }

  onMount(() => {
    dialog.showModal();
    if (focus) dialog.querySelector<HTMLElement>(focus)?.focus();
    return () => dialog.close();
  });
</script>

<dialog
  bind:this={dialog}
  style:width
  aria-label={label}
  oncancel={(e) => { e.preventDefault(); close(); }}
  onpointerdown={(e) => { outside = isOutside(e); if (!outside) onpin?.(); }}
  onpointerup={(e) => { if (outside && isOutside(e)) close(); }}
  onpointermove={(e) => { if (preview && isOutside(e)) close(); }}
  onwheel={(e) => {
    if (!preview || Math.abs(e.deltaY) <= 1) return;
    if (dialog.scrollHeight > dialog.clientHeight && e.deltaY > 0) onpin?.();
    else {
      close();
      window.scrollBy(0, e.deltaY);
    }
  }}
>
  {@render children()}
</dialog>

<style>
  dialog {
    background: #fffefa; color: var(--ink);
    max-width: calc(100% - 42px);
    max-height: 92dvh;
    border-radius: 24px;
    border: 0;
    margin: auto;
    padding: 0;
    box-shadow: 0 20px 100px #16120d38;
    animation: unfold .26s cubic-bezier(.2,.8,.2,1);
    overscroll-behavior: contain;
  }
  dialog::backdrop {
    background: #19171475;
    backdrop-filter: blur(7px);
    -webkit-backdrop-filter: blur(7px);
    animation: fade .24s;
  }
  @keyframes unfold {
    from { opacity: 0; transform: translateY(10px) scale(.965); }
  }
  @keyframes fade { from { opacity: 0; } }
  @media (max-width: 700px) {
    dialog { max-width: calc(100% - 22px); max-height: 95dvh; border-radius: 19px; }
  }
</style>
