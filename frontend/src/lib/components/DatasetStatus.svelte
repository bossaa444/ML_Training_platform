<script lang="ts">
  import type { VersionStatus } from '#lib/api/datasets.js';
  import { t } from '#lib/i18n/index.svelte.js';
  import Icon, { type IconName } from './Icon.svelte';

  let { status }: { status: VersionStatus } = $props();

  // Every state has an icon and a word; colour only reinforces them.
  const icons: Record<VersionStatus, IconName> = {
    processing: 'spinner',
    ready: 'check',
    failed: 'alert',
    cancelled: 'stop'
  };
</script>

<span class="badge" data-status={status}>
  <Icon name={icons[status]} size={16} />
  <span>{t(`datasets.status.${status}`)}</span>
</span>

<style>
  .badge {
    display: inline-flex;
    align-items: center;
    gap: var(--s-1);
    white-space: nowrap;
    color: var(--c-text-muted);
  }

  [data-status='processing'] {
    color: var(--c-info);
    font-weight: 600;
  }

  [data-status='ready'] {
    color: var(--c-ok);
  }

  [data-status='failed'] {
    color: var(--c-err);
    font-weight: 600;
  }
</style>
