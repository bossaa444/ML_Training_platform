import { describe, expect, it } from 'vitest';
import { durationParts, durationSeconds, errorKey, isActive, percent } from './jobs-format';

const T0 = '2026-12-09T10:00:00Z';
const at = (seconds: number) => Date.parse(T0) + seconds * 1000;

describe('durationSeconds', () => {
  it('is null before the job starts', () => {
    expect(durationSeconds({ started_at: null, finished_at: null }, at(5))).toBeNull();
  });

  it('counts up to now while the job is running', () => {
    expect(durationSeconds({ started_at: T0, finished_at: null }, at(42))).toBe(42);
  });

  it('is fixed once the job has finished', () => {
    const finished = '2026-12-09T10:01:30Z';
    expect(durationSeconds({ started_at: T0, finished_at: finished }, at(9999))).toBe(90);
  });

  it('never goes negative when clocks disagree', () => {
    expect(durationSeconds({ started_at: T0, finished_at: null }, at(-10))).toBe(0);
  });
});

describe('durationParts', () => {
  it.each([
    [0, 'time.seconds', { n: 0 }],
    [59, 'time.seconds', { n: 59 }],
    [60, 'time.minutes', { m: 1, s: 0 }],
    [125, 'time.minutes', { m: 2, s: 5 }],
    [3599, 'time.minutes', { m: 59, s: 59 }],
    [3600, 'time.hours', { h: 1, m: 0 }],
    [7384, 'time.hours', { h: 2, m: 3 }]
  ])('%i seconds', (seconds, key, params) => {
    expect(durationParts(seconds)).toEqual({ key, params });
  });
});

describe('percent', () => {
  it('rounds the fraction', () => {
    expect(percent({ progress: 0.456, status: 'running' })).toBe(46);
  });

  it('does not show 100 until the job has succeeded', () => {
    expect(percent({ progress: 0.999, status: 'running' })).toBe(99);
    expect(percent({ progress: 1, status: 'running' })).toBe(99);
    expect(percent({ progress: 0.2, status: 'succeeded' })).toBe(100);
  });

  it('stays within 0 to 99 while in progress', () => {
    expect(percent({ progress: -1, status: 'running' })).toBe(0);
  });
});

describe('helpers', () => {
  it('prefixes error codes', () => {
    expect(errorKey('job.not_found')).toBe('error.job.not_found');
  });

  it('treats queued and running as active', () => {
    expect(isActive({ status: 'queued' })).toBe(true);
    expect(isActive({ status: 'running' })).toBe(true);
    expect(isActive({ status: 'succeeded' })).toBe(false);
    expect(isActive({ status: 'failed' })).toBe(false);
    expect(isActive({ status: 'cancelled' })).toBe(false);
  });
});
