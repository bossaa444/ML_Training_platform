import { isAbort, isCsvName, type UploadOptions, type UploadResult } from '#lib/api/datasets.js';
import { toErrorInfo, type ErrorInfo } from '#lib/errors.js';

export interface UploadItem {
  key: number;
  file: File;
  name: string;
  size: number;
  encoding: string;
  state: 'queued' | 'uploading' | 'failed';
  loaded: number;
  error: ErrorInfo | null;
  controller: AbortController | null;
}

interface Deps {
  upload: (file: File, options: Omit<UploadOptions, 'projectId'>) => Promise<UploadResult>;
  onUploaded: () => void;
}

/**
 * Files wait here and go to the server one at a time, so a drop of many files does not open
 * many connections and the server's import queue sees them in order. A file that is clearly not
 * a CSV is refused at once without being sent.
 */
export class UploadQueue {
  items = $state<UploadItem[]>([]);
  private nextKey = 1;
  private pumping = false;

  constructor(private readonly deps: Deps) {}

  add(files: File[], encoding: string): void {
    for (const file of files) {
      const refused = !isCsvName(file.name);
      this.items.push({
        key: this.nextKey++,
        file,
        name: file.name,
        size: file.size,
        encoding,
        state: refused ? 'failed' : 'queued',
        loaded: 0,
        error: refused ? { code: 'dataset.unsupported_type', params: {} } : null,
        controller: null
      });
    }
    void this.pump();
  }

  /** Stop a file that is uploading, or drop one that is waiting. */
  cancel(key: number): void {
    const item = this.items.find((i) => i.key === key);
    if (!item) return;
    if (item.state === 'uploading') item.controller?.abort();
    else this.remove(key);
  }

  dismiss(key: number): void {
    this.remove(key);
  }

  private remove(key: number): void {
    const index = this.items.findIndex((i) => i.key === key);
    if (index >= 0) this.items.splice(index, 1);
  }

  private async pump(): Promise<void> {
    if (this.pumping) return;
    this.pumping = true;
    try {
      for (;;) {
        const item = this.items.find((i) => i.state === 'queued');
        if (!item) break;
        item.state = 'uploading';
        item.controller = new AbortController();
        try {
          await this.deps.upload(item.file, {
            encoding: item.encoding,
            signal: item.controller.signal,
            onProgress: (loaded) => {
              item.loaded = loaded;
            }
          });
          this.remove(item.key);
          this.deps.onUploaded();
        } catch (error) {
          if (isAbort(error)) {
            this.remove(item.key);
          } else {
            item.state = 'failed';
            item.error = toErrorInfo(error);
            item.controller = null;
          }
        }
      }
    } finally {
      this.pumping = false;
    }
  }
}
