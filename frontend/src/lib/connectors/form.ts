import type {
  ConnectorInput,
  ConnectorKind,
  Dialect,
  PagingType,
  ServerFile
} from '#lib/api/connectors.js';

export const KINDS: ConnectorKind[] = ['database', 'rest_api', 'server_files'];
export const DIALECTS: Dialect[] = ['sqlite', 'postgresql', 'mysql', 'mssql'];
export const PAGINGS: PagingType[] = ['none', 'page', 'offset', 'cursor'];

export interface Pair {
  key: string;
  value: string;
}

export interface ConnectorForm {
  name: string;
  kind: ConnectorKind;
  // database
  dialect: Dialect;
  host: string;
  port: string;
  database: string;
  username: string;
  password: string;
  query: string;
  sqliteFile: string;
  // web API
  url: string;
  recordsPath: string;
  paging: PagingType;
  sizeParam: string;
  pageSize: string;
  pageParam: string;
  offsetParam: string;
  cursorParam: string;
  cursorPath: string;
  headers: Pair[];
  secretParams: Pair[];
  // server file
  file: string;
  sheet: string;
}

export const emptyForm = (kind: ConnectorKind = 'database'): ConnectorForm => ({
  name: '',
  kind,
  dialect: 'sqlite',
  host: '',
  port: '',
  database: '',
  username: '',
  password: '',
  query: '',
  sqliteFile: '',
  url: '',
  recordsPath: '',
  paging: 'none',
  sizeParam: '',
  pageSize: '100',
  pageParam: 'page',
  offsetParam: 'offset',
  cursorParam: 'cursor',
  cursorPath: '',
  headers: [{ key: '', value: '' }],
  secretParams: [{ key: '', value: '' }],
  file: '',
  sheet: ''
});

/** A server file as one value for a `<select>`: the folder number and the name inside it. */
export const fileKey = (file: Pick<ServerFile, 'root' | 'path'>) => `${file.root}|${file.path}`;

export function parseFileKey(key: string): { root: number; path: string } | null {
  const at = key.indexOf('|');
  if (at < 1) return null;
  const root = Number(key.slice(0, at));
  const path = key.slice(at + 1);
  return Number.isInteger(root) && root >= 0 && path ? { root, path } : null;
}

const DATABASE_FILES = /\.(db|sqlite|sqlite3)$/i;
export const isDatabaseFile = (file: ServerFile) => DATABASE_FILES.test(file.path);

const filled = (pairs: Pair[]) => pairs.filter((p) => p.key.trim() !== '');

function toRecord(pairs: Pair[]): Record<string, string> {
  return Object.fromEntries(filled(pairs).map((p) => [p.key.trim(), p.value]));
}

/** The first thing missing from the form, as the name of the field, or `null` if it is complete. */
export function missingField(form: ConnectorForm): string | null {
  if (form.name.trim() === '') return 'name';
  if (form.kind === 'server_files') return parseFileKey(form.file) ? null : 'file';
  if (form.kind === 'rest_api') return form.url.trim() === '' ? 'url' : null;
  if (form.query.trim() === '') return 'query';
  if (form.dialect === 'sqlite') return parseFileKey(form.sqliteFile) ? null : 'file';
  if (form.host.trim() === '') return 'host';
  return form.database.trim() === '' ? 'database' : null;
}

/** The request the server expects. Secrets go in `secret`, and nowhere else. */
export function buildInput(form: ConnectorForm): ConnectorInput {
  const name = form.name.trim();
  if (form.kind === 'server_files') {
    const file = parseFileKey(form.file);
    const config: Record<string, unknown> = { root: file?.root ?? 0, path: file?.path ?? '' };
    if (form.sheet.trim()) config.sheet = form.sheet.trim();
    return { name, kind: form.kind, config, secret: {} };
  }
  if (form.kind === 'rest_api') {
    const pagination: Record<string, unknown> = { type: form.paging };
    if (form.paging !== 'none') {
      if (form.sizeParam.trim()) pagination.size_param = form.sizeParam.trim();
      pagination.page_size = Number(form.pageSize) || 100;
    }
    if (form.paging === 'page') pagination.page_param = form.pageParam.trim() || 'page';
    if (form.paging === 'offset') pagination.offset_param = form.offsetParam.trim() || 'offset';
    if (form.paging === 'cursor') {
      pagination.cursor_param = form.cursorParam.trim() || 'cursor';
      if (form.cursorPath.trim()) pagination.cursor_path = form.cursorPath.trim();
    }
    const config: Record<string, unknown> = { url: form.url.trim(), pagination };
    if (form.recordsPath.trim()) config.records_path = form.recordsPath.trim();
    return {
      name,
      kind: form.kind,
      config,
      secret: { headers: toRecord(form.headers), params: toRecord(form.secretParams) }
    };
  }
  if (form.dialect === 'sqlite') {
    const file = parseFileKey(form.sqliteFile);
    return {
      name,
      kind: form.kind,
      config: {
        dialect: 'sqlite',
        root: file?.root ?? 0,
        database: file?.path ?? '',
        query: form.query.trim()
      },
      secret: {}
    };
  }
  const config: Record<string, unknown> = {
    dialect: form.dialect,
    host: form.host.trim(),
    database: form.database.trim(),
    query: form.query.trim()
  };
  if (form.port.trim()) config.port = Number(form.port);
  if (form.username.trim()) config.username = form.username.trim();
  return {
    name,
    kind: form.kind,
    config,
    secret: form.password ? { password: form.password } : {}
  };
}

/** Where a saved connector reads from, for the list: never a secret. */
export function describeSource(kind: ConnectorKind, config: Record<string, unknown>): string {
  if (kind === 'server_files') return String(config.path ?? '');
  if (kind === 'rest_api') {
    try {
      const url = new URL(String(config.url ?? ''));
      return `${url.host}${url.pathname}`;
    } catch {
      return String(config.url ?? '');
    }
  }
  if (config.dialect === 'sqlite') return String(config.database ?? '');
  return `${String(config.dialect ?? '')} · ${String(config.host ?? '')}/${String(config.database ?? '')}`;
}
