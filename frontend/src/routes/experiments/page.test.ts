import { render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { setLocale } from '#lib/i18n/index.svelte.js';
import Page from './+page.svelte';

const trainingApi = vi.hoisted(() => ({ listExperiments: vi.fn() }));
vi.mock('#lib/api/training.js', async (importOriginal) => ({
  ...(await importOriginal<typeof import('#lib/api/training.js')>()),
  ...trainingApi
}));

beforeEach(() => {
  vi.resetAllMocks();
  setLocale('en');
});

describe('Experiments page', () => {
  it('lists experiments with a link to each', async () => {
    trainingApi.listExperiments.mockResolvedValue({
      total: 1,
      items: [
        {
          id: 2,
          name: 'shop: colour',
          dataset_id: 4,
          target: 'colour',
          created_by: null,
          created_at: '2026-12-09T10:00:00Z',
          run_count: 3
        }
      ]
    });
    render(Page);

    const link = await screen.findByRole('link', { name: 'Open shop: colour' });
    expect(link).toHaveAttribute('href', expect.stringMatching(/\/experiments\/2$/));
    expect(screen.getByText('1 experiments')).toBeInTheDocument();
  });

  it('explains what to do when there are none', async () => {
    trainingApi.listExperiments.mockResolvedValue({ total: 0, items: [] });
    render(Page);

    expect(await screen.findByText('No experiments yet')).toBeInTheDocument();
  });

  it('offers a retry when loading fails', async () => {
    trainingApi.listExperiments.mockRejectedValue(new Error('down'));
    render(Page);

    expect(await screen.findByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });
});
