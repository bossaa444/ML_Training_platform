import { createProject, listProjects, type Project, type ProjectRole } from '#lib/api/projects.js';

export const PROJECT_KEY = 'mltp.project';

/** The remembered project if it is still visible, else the first visible one, else null. */
export function pickProject(remembered: number | null, visibleIds: number[]): number | null {
  if (remembered !== null && visibleIds.includes(remembered)) return remembered;
  return visibleIds[0] ?? null;
}

function remembered(): number | null {
  try {
    const raw = localStorage.getItem(PROJECT_KEY);
    if (raw === null || raw.trim() === '') return null;
    const id = Number(raw);
    return Number.isInteger(id) ? id : null;
  } catch {
    return null;
  }
}

function remember(id: number | null) {
  try {
    if (id === null) localStorage.removeItem(PROJECT_KEY);
    else localStorage.setItem(PROJECT_KEY, String(id));
  } catch {
    // Storage may be blocked; the choice then lasts until the page closes.
  }
}

class ProjectsState {
  list = $state<Project[]>([]);
  /** The id of the selected project, or null when none is visible. */
  current = $state<number | null>(null);
  loading = $state(false);
  /** True once the first load has finished (so "no project" is not shown while waiting). */
  loaded = $state(false);

  /** The signed-in user's role in the selected project (null when nothing is selected). */
  get role(): ProjectRole | null {
    return this.list.find((p) => p.id === this.current)?.role ?? null;
  }

  /** Fetch the projects the user can see and keep the selection valid. */
  async load(): Promise<void> {
    this.loading = true;
    try {
      this.list = await listProjects();
      this.current = pickProject(
        this.current ?? remembered(),
        this.list.map((p) => p.id)
      );
      remember(this.current);
      this.loaded = true;
    } finally {
      this.loading = false;
    }
  }

  /** Create a project, reload the list and switch to the new project. */
  async create(name: string): Promise<void> {
    const created = await createProject(name);
    await this.load();
    this.select(created.id);
  }

  select(id: number): void {
    this.current = id;
    remember(id);
  }

  /** Forget everything, for example after a logout. */
  reset(): void {
    this.list = [];
    this.current = null;
    this.loaded = false;
  }
}

export const projects = new ProjectsState();
