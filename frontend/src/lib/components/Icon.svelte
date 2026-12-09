<script lang="ts">
  export type IconName =
    | 'datasets'
    | 'experiments'
    | 'connectors'
    | 'jobs'
    | 'system'
    | 'sun'
    | 'moon'
    | 'chevron-left'
    | 'chevron-right'
    | 'check'
    | 'alert'
    | 'upload'
    | 'clock'
    | 'spinner'
    | 'stop'
    | 'refresh'
    | 'plus'
    | 'close'
    | 'arrow-up'
    | 'arrow-down'
    | 'edit'
    | 'trash';

  let { name, size = 20 }: { name: IconName; size?: number } = $props();
</script>

<svg
  width={size}
  height={size}
  viewBox="0 0 24 24"
  fill="none"
  stroke="currentColor"
  stroke-width="1.75"
  stroke-linecap="round"
  stroke-linejoin="round"
  aria-hidden="true"
  focusable="false"
>
  {#if name === 'datasets'}
    <ellipse cx="12" cy="6" rx="7" ry="3" />
    <path d="M5 6v6c0 1.7 3.1 3 7 3s7-1.3 7-3V6" />
    <path d="M5 12v6c0 1.7 3.1 3 7 3s7-1.3 7-3v-6" />
  {:else if name === 'experiments'}
    <path d="M9 3h6" />
    <path d="M10 3v6L5 19a1.5 1.5 0 0 0 1.3 2.2h11.4A1.5 1.5 0 0 0 19 19l-5-10V3" />
    <path d="M7.5 15h9" />
  {:else if name === 'connectors'}
    <path d="M9 3v5" />
    <path d="M15 3v5" />
    <path d="M6 8h12v3a6 6 0 0 1-12 0z" />
    <path d="M12 17v4" />
  {:else if name === 'jobs'}
    <path d="M4 6h10" />
    <path d="M4 12h6" />
    <path d="M4 18h8" />
    <circle cx="17" cy="16" r="4" />
    <path d="M17 14v2l1.2 1" />
  {:else if name === 'system'}
    <path d="M4.5 18a8.5 8.5 0 1 1 15 0" />
    <path d="M12 14l4-5" />
    <circle cx="12" cy="14" r="1.2" />
  {:else if name === 'sun'}
    <circle cx="12" cy="12" r="4" />
    <path
      d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"
    />
  {:else if name === 'moon'}
    <path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z" />
  {:else if name === 'chevron-left'}
    <path d="M15 6l-6 6 6 6" />
  {:else if name === 'chevron-right'}
    <path d="M9 6l6 6-6 6" />
  {:else if name === 'check'}
    <path d="M5 12.5l4.5 4.5L19 7.5" />
  {:else if name === 'alert'}
    <path d="M12 4l9 16H3z" />
    <path d="M12 10v4" />
    <path d="M12 17.2v.1" />
  {:else if name === 'upload'}
    <path d="M12 16V4" />
    <path d="M7 9l5-5 5 5" />
    <path d="M5 20h14" />
  {:else if name === 'clock'}
    <circle cx="12" cy="12" r="9" />
    <path d="M12 7v5l3 2" />
  {:else if name === 'spinner'}
    <path class="spin" d="M12 3a9 9 0 1 0 9 9" />
  {:else if name === 'stop'}
    <circle cx="12" cy="12" r="9" />
    <path d="M8.5 8.5l7 7" />
  {:else if name === 'refresh'}
    <path d="M20 12a8 8 0 1 1-2.3-5.7" />
    <path d="M20 4v5h-5" />
  {:else if name === 'plus'}
    <path d="M12 5v14" />
    <path d="M5 12h14" />
  {:else if name === 'close'}
    <path d="M6 6l12 12" />
    <path d="M18 6L6 18" />
  {:else if name === 'arrow-up'}
    <path d="M12 19V5" />
    <path d="M6 11l6-6 6 6" />
  {:else if name === 'arrow-down'}
    <path d="M12 5v14" />
    <path d="M6 13l6 6 6-6" />
  {:else if name === 'edit'}
    <path d="M4 20h4L19 9l-4-4L4 16z" />
    <path d="M13 7l4 4" />
  {:else if name === 'trash'}
    <path d="M5 7h14" />
    <path d="M9 7V4h6v3" />
    <path d="M7 7l1 13h8l1-13" />
  {/if}
</svg>

<style>
  .spin {
    transform-origin: 12px 12px;
    animation: spin 1s linear infinite;
  }

  @keyframes spin {
    to {
      transform: rotate(360deg);
    }
  }
</style>
