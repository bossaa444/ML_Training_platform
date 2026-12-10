import { describe, expect, it } from 'vitest';
import {
  buildInput,
  describeSource,
  emptyForm,
  fileKey,
  isDatabaseFile,
  missingField,
  parseFileKey
} from './form';

describe('server file keys', () => {
  it('carry the folder number and the name, and nothing else', () => {
    const key = fileKey({ root: 1, path: 'sub/a|b.csv' });

    expect(parseFileKey(key)).toEqual({ root: 1, path: 'sub/a|b.csv' });
    expect(parseFileKey('')).toBeNull();
    expect(parseFileKey('x|a.csv')).toBeNull();
    expect(parseFileKey('0|')).toBeNull();
    expect(parseFileKey('-1|a.csv')).toBeNull();
  });

  it('tell a database file from a table file', () => {
    expect(isDatabaseFile({ root: 0, path: 'shop.SQLITE', bytes: 1 })).toBe(true);
    expect(isDatabaseFile({ root: 0, path: 'sensors.csv', bytes: 1 })).toBe(false);
  });
});

describe('what is missing from the form', () => {
  it('names the first thing to fill in', () => {
    const form = emptyForm('database');
    expect(missingField(form)).toBe('name');
    form.name = 'orders';
    expect(missingField(form)).toBe('query');
    form.query = 'SELECT 1';
    expect(missingField(form)).toBe('file'); // SQLite needs a file
    form.sqliteFile = '0|shop.db';
    expect(missingField(form)).toBeNull();
    form.dialect = 'postgresql';
    expect(missingField(form)).toBe('host');
    form.host = 'db';
    expect(missingField(form)).toBe('database');
    form.database = 'sales';
    expect(missingField(form)).toBeNull();
  });

  it('asks a web API for an address and a file for a file', () => {
    const api = { ...emptyForm('rest_api'), name: 'x' };
    expect(missingField(api)).toBe('url');
    expect(missingField({ ...api, url: 'https://x.test/a' })).toBeNull();
    const file = { ...emptyForm('server_files'), name: 'x' };
    expect(missingField(file)).toBe('file');
    expect(missingField({ ...file, file: '0|a.csv' })).toBeNull();
  });
});

describe('the request that is sent', () => {
  it('keeps a database password in the secret and out of the config', () => {
    const form = {
      ...emptyForm('database'),
      name: ' orders ',
      dialect: 'postgresql' as const,
      host: ' db.internal ',
      port: '5433',
      database: 'sales',
      username: 'reader',
      password: 'p@ss word',
      query: ' SELECT * FROM orders '
    };

    const input = buildInput(form);

    expect(input.name).toBe('orders');
    expect(input.config).toEqual({
      dialect: 'postgresql',
      host: 'db.internal',
      database: 'sales',
      query: 'SELECT * FROM orders',
      port: 5433,
      username: 'reader'
    });
    expect(input.secret).toEqual({ password: 'p@ss word' });
    expect(JSON.stringify(input.config)).not.toContain('p@ss');
  });

  it('points a SQLite connector at a file in an allowed folder, with no secret', () => {
    const input = buildInput({
      ...emptyForm('database'),
      name: 'shop',
      sqliteFile: '0|data/shop.db',
      query: 'SELECT 1'
    });

    expect(input.config).toEqual({
      dialect: 'sqlite',
      root: 0,
      database: 'data/shop.db',
      query: 'SELECT 1'
    });
    expect(input.secret).toEqual({});
  });

  it('puts headers and secret query parameters in the secret, skipping blank rows', () => {
    const input = buildInput({
      ...emptyForm('rest_api'),
      name: 'api',
      url: ' https://api.test/items ',
      recordsPath: 'data.items',
      paging: 'cursor',
      sizeParam: 'limit',
      pageSize: '50',
      cursorParam: 'after',
      cursorPath: 'meta.next',
      headers: [
        { key: 'Authorization', value: 'Bearer abc' },
        { key: '  ', value: 'ignored' }
      ],
      secretParams: [{ key: 'api_key', value: 'k-123' }]
    });

    expect(input.config).toEqual({
      url: 'https://api.test/items',
      records_path: 'data.items',
      pagination: {
        type: 'cursor',
        size_param: 'limit',
        page_size: 50,
        cursor_param: 'after',
        cursor_path: 'meta.next'
      }
    });
    expect(input.secret).toEqual({
      headers: { Authorization: 'Bearer abc' },
      params: { api_key: 'k-123' }
    });
    expect(JSON.stringify(input.config)).not.toMatch(/abc|k-123/);
  });

  it('sends only the paging fields of the chosen kind of paging', () => {
    const base = { ...emptyForm('rest_api'), name: 'a', url: 'https://x.test' };

    expect(buildInput(base).config.pagination).toEqual({ type: 'none' });
    expect(buildInput({ ...base, paging: 'page', sizeParam: 'size' }).config.pagination).toEqual({
      type: 'page',
      size_param: 'size',
      page_size: 100,
      page_param: 'page'
    });
    expect(buildInput({ ...base, paging: 'offset' }).config.pagination).toEqual({
      type: 'offset',
      page_size: 100,
      offset_param: 'offset'
    });
  });

  it('reads a server file by folder and name, with an optional sheet', () => {
    const input = buildInput({
      ...emptyForm('server_files'),
      name: 'sensors',
      file: '1|logs/a.xlsx',
      sheet: ' Jan '
    });

    expect(input.config).toEqual({ root: 1, path: 'logs/a.xlsx', sheet: 'Jan' });
    expect(input.secret).toEqual({});
  });
});

describe('describeSource', () => {
  it('shows where a connector reads from, without a query string', () => {
    expect(describeSource('server_files', { path: 'a/b.csv' })).toBe('a/b.csv');
    expect(describeSource('rest_api', { url: 'https://api.test/v1/items?x=1' })).toBe(
      'api.test/v1/items'
    );
    expect(describeSource('database', { dialect: 'sqlite', database: 'shop.db' })).toBe('shop.db');
    expect(
      describeSource('database', { dialect: 'mysql', host: 'h', database: 'd', query: 'SELECT 1' })
    ).toBe('mysql · h/d');
  });
});
