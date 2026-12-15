import { render, screen, within } from '@testing-library/svelte';
import { beforeEach, describe, expect, it } from 'vitest';
import type { HistoryPoint } from '#lib/api/training.js';
import { setLocale } from '#lib/i18n/index.svelte.js';
import HistoryChart from './HistoryChart.svelte';

const point = (epoch: number, over: Partial<HistoryPoint> = {}): HistoryPoint => ({
  epoch,
  train_loss: 1 / epoch,
  val_loss: 1.2 / epoch,
  train_acc: 0.5 + epoch / 20,
  val_acc: 0.4 + epoch / 20,
  ...over
});

beforeEach(() => setLocale('en'));

describe('HistoryChart', () => {
  it('draws loss and accuracy panels with all four series and a legend', () => {
    const { container } = render(HistoryChart, {
      history: [point(1), point(2), point(3)],
      bestEpoch: 2
    });

    expect(screen.getAllByRole('img')).toHaveLength(2);
    for (const key of ['train_loss', 'val_loss', 'train_acc', 'val_acc']) {
      expect(container.querySelectorAll(`polyline[data-series="${key}"]`)).toHaveLength(1);
      expect(container.querySelectorAll(`circle[data-series="${key}"]`)).toHaveLength(3);
    }
    expect(screen.getAllByText('Loss (training)').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Accuracy (checking)').length).toBeGreaterThan(0);
  });

  it('marks the best epoch in both panels and names it in the legend', () => {
    const { container } = render(HistoryChart, {
      history: [point(1), point(2), point(3)],
      bestEpoch: 2
    });

    expect(screen.getByTestId('best-loss')).toBeInTheDocument();
    expect(screen.getByTestId('best-acc')).toBeInTheDocument();
    expect(screen.getByText('Best epoch: 2 of 3')).toBeInTheDocument();
    expect(container.querySelectorAll('.best')).toHaveLength(2);
  });

  it('draws no best-epoch mark when it is unknown', () => {
    render(HistoryChart, { history: [point(1), point(2)], bestEpoch: null });

    expect(screen.queryByTestId('best-loss')).toBeNull();
  });

  it('skips the checking series when the values are null', () => {
    const { container } = render(HistoryChart, {
      history: [
        point(1, { val_loss: null, val_acc: null }),
        point(2, { val_loss: null, val_acc: null })
      ]
    });

    expect(container.querySelector('[data-series="val_loss"]')).toBeNull();
    expect(container.querySelector('[data-series="val_acc"]')).toBeNull();
    expect(container.querySelectorAll('polyline[data-series="train_loss"]')).toHaveLength(1);
    expect(screen.queryByText('Loss (checking)')).toBeNull();
  });

  it('shows a single epoch as points without a line', () => {
    const { container } = render(HistoryChart, { history: [point(1)], bestEpoch: 1 });

    expect(container.querySelectorAll('polyline')).toHaveLength(0);
    expect(container.querySelectorAll('circle')).toHaveLength(4);
  });

  it('offers the numbers as a table', () => {
    render(HistoryChart, { history: [point(1), point(2, { val_loss: null })] });

    const table = screen.getByRole('table', { hidden: true });
    const rows = within(table).getAllByRole('row', { hidden: true });
    expect(rows).toHaveLength(3);
    expect(within(rows[2]).getAllByRole('cell', { hidden: true })[0]).toHaveTextContent('0.5');
    expect(within(rows[2]).getAllByRole('cell', { hidden: true })[1]).toHaveTextContent('–');
  });

  it('renders nothing for an empty history', () => {
    const { container } = render(HistoryChart, { history: [] });

    expect(container.querySelector('figure')).toBeNull();
  });
});
