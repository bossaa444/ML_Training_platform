import { render, screen } from '@testing-library/svelte';
import { describe, expect, it } from 'vitest';
import IdBand from './IdBand.svelte';

describe('IdBand', () => {
  it('always shows the number, and the name when given', () => {
    render(IdBand, { kind: 'DS', n: 14, name: 'weld.csv' });

    expect(screen.getByText('DS-014')).toBeInTheDocument();
    expect(screen.getByText('weld.csv')).toBeInTheDocument();
  });

  it('draws three bands in the colour of each digit and hides them from assistive tech', () => {
    const { container } = render(IdBand, { kind: 'DS', n: 14 });

    const group = container.querySelector('.bands');
    expect(group).toHaveAttribute('aria-hidden', 'true');
    const colors = [...container.querySelectorAll('.bands i')].map(
      (el) => (el as HTMLElement).style.background
    );
    expect(colors).toEqual(['var(--band-black)', 'var(--band-brown)', 'var(--band-yellow)']);
  });
});
