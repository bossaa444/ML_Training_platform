import { fireEvent, render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { setLocale } from '#lib/i18n/index.svelte.js';
import ConfirmDelete from './ConfirmDelete.svelte';

beforeEach(() => setLocale('en'));

describe('ConfirmDelete', () => {
  it('asks first and deletes only after the second click', async () => {
    const onconfirm = vi.fn();
    render(ConfirmDelete, { label: 'Delete this run', warning: 'Cannot be undone.', onconfirm });

    await fireEvent.click(screen.getByRole('button', { name: 'Delete this run' }));
    expect(onconfirm).not.toHaveBeenCalled();
    expect(screen.getByRole('alert')).toHaveTextContent('Cannot be undone.');
    await fireEvent.click(screen.getByRole('button', { name: 'Yes, delete' }));

    expect(onconfirm).toHaveBeenCalledTimes(1);
  });

  it('goes back to the plain button when cancelled', async () => {
    const onconfirm = vi.fn();
    render(ConfirmDelete, { label: 'Delete this run', warning: 'Sure?', onconfirm });
    await fireEvent.click(screen.getByRole('button', { name: 'Delete this run' }));

    await fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(screen.getByRole('button', { name: 'Delete this run' })).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(onconfirm).not.toHaveBeenCalled();
  });
});
