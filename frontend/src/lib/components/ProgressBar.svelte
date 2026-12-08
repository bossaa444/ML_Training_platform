<script lang="ts">
  let { value, label }: { value: number; label: string } = $props();
</script>

<div class="wrap">
  <div
    class="bar"
    role="progressbar"
    aria-label={label}
    aria-valuemin="0"
    aria-valuemax="100"
    aria-valuenow={value}
  >
    <div class="fill" style:width={`${value}%`}></div>
  </div>
  <span class="num">{value}%</span>
</div>

<style>
  .wrap {
    display: flex;
    align-items: center;
    gap: var(--s-2);
    min-width: 8rem;
  }

  .bar {
    flex: 1;
    height: 8px;
    border-radius: var(--r-1);
    background: var(--c-line);
    overflow: hidden;
  }

  .fill {
    height: 100%;
    background: var(--c-action);
    transition: width 300ms var(--ease-out);
  }

  .num {
    min-width: 2.75rem;
    text-align: right;
    color: var(--c-text-muted);
    font-size: var(--fs-xs);
  }
</style>
