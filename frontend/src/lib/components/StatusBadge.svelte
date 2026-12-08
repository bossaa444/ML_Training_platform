<script lang="ts">
  import type { JobStatus } from '#lib/api/jobs.js';
  import { t } from '#lib/i18n/index.svelte.js';
  import Icon, { type IconName } from './Icon.svelte';

  let { status, cancelling = false }: { status: JobStatus; cancelling?: boolean } = $props();

  // Every state has an icon and a word; colour only reinforces them.
  const icons: Record<JobStatus, IconName> = {
    queued: 'clock',
    running: 'spinner',
    succeeded: 'check',
    failed: 'alert',
    cancelled: 'stop'
  };
</script>

<span class="badge" data-status={status} data-cancelling={cancelling}>
  <Icon name={icons[status]} size={16} />
  <span>{cancelling ? t('jobs.cancelling') : t(`jobs.status.${status}`)}</span>
</span>

<style>
  .badge {
    display: inline-flex;
    align-items: center;
    gap: var(--s-1);
    white-space: nowrap;
    color: var(--c-text-muted);
  }

  [data-status='running'] {
    color: var(--c-info);
    font-weight: 600;
  }

  [data-status='succeeded'] {
    color: var(--c-ok);
  }

  [data-status='failed'] {
    color: var(--c-err);
    font-weight: 600;
  }

  [data-cancelling='true'] {
    color: var(--c-warn);
  }
</style>
