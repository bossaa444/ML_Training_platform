import { fireEvent, render, screen } from '@testing-library/svelte';
import { beforeEach, describe, expect, it } from 'vitest';
import { i18n, setLocale } from '#lib/i18n/index.svelte.js';
import { jobs } from '#lib/jobs.svelte.js';
import { initTheme, theme } from '#lib/theme.svelte.js';
import Topbar from './Topbar.svelte';

beforeEach(() => {
  localStorage.clear();
  document.documentElement.removeAttribute('data-theme');
  setLocale('en');
  localStorage.clear();
  jobs.running = 0;
  initTheme();
});

describe('Topbar', () => {
  it('switches the interface language, the page language and remembers the choice', async () => {
    render(Topbar);

    await fireEvent.change(screen.getByRole('combobox'), { target: { value: 'zh' } });

    expect(i18n.locale).toBe('zh');
    expect(document.documentElement.lang).toBe('zh');
    expect(localStorage.getItem('mltp.locale')).toBe('zh');
    expect(screen.getByText('没有运行中的任务')).toBeInTheDocument();
  });

  it('lists every language by its own name', () => {
    render(Topbar);

    const names = screen.getAllByRole('option').map((o) => o.textContent);
    expect(names).toEqual(['ไทย', 'English', '中文']);
  });

  it('toggles the theme and remembers it', async () => {
    render(Topbar);
    expect(theme.value).toBe('light');

    await fireEvent.click(screen.getByRole('button', { name: /Theme: Dark/ }));

    expect(theme.value).toBe('dark');
    expect(document.documentElement.dataset.theme).toBe('dark');
    expect(localStorage.getItem('mltp.theme')).toBe('dark');
    expect(screen.getByRole('button', { name: /Theme: Light/ })).toBeInTheDocument();
  });

  it('shows how many jobs are running', async () => {
    jobs.running = 2;
    render(Topbar);

    expect(await screen.findByText('2 running')).toBeInTheDocument();
  });
});
