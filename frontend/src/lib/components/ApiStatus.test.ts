import { fireEvent, render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { setLocale } from '#lib/i18n/index.svelte.js';
import ApiStatus from './ApiStatus.svelte';

beforeEach(() => setLocale('en'));

describe('ApiStatus', () => {
  it('shows the API version once the health check succeeds', async () => {
    render(ApiStatus, { fetcher: async () => ({ status: 'ok', version: '0.1.0' }) });

    expect(await screen.findByText('API ready (v0.1.0)')).toBeInTheDocument();
    expect(screen.getByRole('status').parentElement).toHaveAttribute('data-phase', 'ready');
  });

  it('shows an error with a retry button when the request fails', async () => {
    render(ApiStatus, {
      fetcher: async () => {
        throw new Error('network down');
      }
    });

    expect(await screen.findByText('API unavailable')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument();
  });

  it('treats a non-ok status as unavailable', async () => {
    render(ApiStatus, { fetcher: async () => ({ status: 'degraded', version: '0.1.0' }) });

    expect(await screen.findByText('API unavailable')).toBeInTheDocument();
  });

  it('recovers when retry succeeds', async () => {
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new Error('down'))
      .mockResolvedValueOnce({ status: 'ok', version: '0.2.0' });
    render(ApiStatus, { fetcher });

    await fireEvent.click(await screen.findByRole('button', { name: 'Retry' }));

    expect(await screen.findByText('API ready (v0.2.0)')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument();
  });

  it('renders in the selected language', async () => {
    setLocale('th');
    render(ApiStatus, { fetcher: async () => ({ status: 'ok', version: '0.1.0' }) });

    expect(await screen.findByText('API พร้อมใช้งาน (v0.1.0)')).toBeInTheDocument();
  });
});
