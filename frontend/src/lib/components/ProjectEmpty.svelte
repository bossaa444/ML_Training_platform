<script lang="ts">
  import { t } from '#lib/i18n/index.svelte.js';
  import EmptyState from './EmptyState.svelte';
  import ProjectCreate from './ProjectCreate.svelte';
</script>

<EmptyState icon="datasets" title={t('project.empty.title')} body={t('project.empty.body')}>
  <ProjectCreate />
</EmptyState>
