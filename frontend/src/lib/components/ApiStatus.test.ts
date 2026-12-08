import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import ApiStatus from './ApiStatus.svelte';

describe('ApiStatus', () => {
  it('shows the API version once the health check succeeds', async () => {
    render(ApiStatus, { fetcher: async () => ({ status: 'ok', version: '0.1.0' }) });

    expect(await screen.findByText('API ready (v0.1.0)')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveAttribute('data-phase', 'ready');
  });

  it('shows an error when the request fails', async () => {
    render(ApiStatus, {
      fetcher: async () => {
        throw new Error('network down');
      }
    });

    expect(await screen.findByText('API unavailable')).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveAttribute('data-phase', 'error');
  });

  it('treats a non-ok status as unavailable', async () => {
    render(ApiStatus, { fetcher: async () => ({ status: 'degraded', version: '0.1.0' }) });

    expect(await screen.findByText('API unavailable')).toBeInTheDocument();
  });
});
