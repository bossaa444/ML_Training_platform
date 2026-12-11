# Design Document: roles-projects

## Overview

เพิ่ม role ระดับระบบและโปรเจคเข้าไปใน ML Training Platform ที่มีอยู่ (FastAPI + SQLite + SvelteKit) โดยไม่เปลี่ยนวิธี login เดิม

ทุกการตัดสินสิทธิ์ผ่านฟังก์ชันบริสุทธิ์ `decide()` ตัวเดียว ทุก router เรียกผ่าน `Guard` ที่หา Project ของ resource ก่อน แล้วถาม `decide()` ผลมีสามแบบ: อนุญาต, ไม่พบ (404) หรือห้าม (403)

### Key decisions

| เรื่อง | ตัดสินใจ | เหตุผล |
|---|---|---|
| เก็บ `project_id` ที่ไหน | `datasets`, `connectors`, `jobs` เท่านั้น | experiment ผูกกับ dataset อยู่แล้ว (`experiments.dataset_id`, unique ต่อ dataset+target) run ผูกกับ experiment จึงได้ Project ตาม dataset ไม่ต้องตรวจว่า dataset กับ experiment อยู่โปรเจคเดียวกัน job ต้องเก็บเองเพราะ job ดึงข้อมูลของ connector เกิดก่อน dataset |
| คนนอกโปรเจค | 404 ด้วยรหัสเดิมของ resource นั้น | ไม่บอกว่ามี resource อยู่ (Requirement 6.5) |
| เมื่อ role ไม่พอ | 403 `auth.forbidden` | Member รู้อยู่แล้วว่ามี resource นั้น |
| เวลาที่อ่าน role | อ่านจากฐานข้อมูลทุก request | เปลี่ยน role หรือปิดบัญชีแล้วมีผลทันที (Requirement 6.11) ผู้ใช้ 4-5 คน ค่าใช้จ่ายของ query เล็กน้อย |
| ลบบัญชี | ปิดใช้งานแทนลบ | เก็บ `created_by` (Requirement 2.5) |
| ลบโปรเจค | ลบได้เมื่อว่างเท่านั้น | ไม่มีการลบข้อมูลจำนวนมากแบบไม่ตั้งใจ (การลบ dataset มีอยู่แล้วใน housekeeping) |
| ข้อมูลเดิม | migration สร้าง `Default` และทุกบัญชีเดิมเป็น admin และ owner | ไม่มีใครเสียสิทธิ์ที่เคยมีหลังอัปเกรด |
| login ปิด | ผู้เรียกทุกคนเป็น Admin | เหมือนพฤติกรรม v1 ที่ทุกคนทำได้ทุกอย่าง |

## Architecture

```mermaid
flowchart LR
  B[Browser] -->|cookie| MW[AuthMiddleware]
  MW -->|user_id| R[Routers]
  R --> P[principal dependency]
  P -->|users + project_members| DB[(SQLite)]
  R --> G[Guard]
  G -->|project_of_*| DB
  G --> D[decide - pure policy]
  R --> S[Services]
  S -->|project_ids filter| DB
  W[Worker] -->|JobContext.enqueue inherits project_id| DB
```

ลำดับใน request หนึ่ง:
1. `AuthMiddleware` (มีอยู่แล้ว) ตรวจ session และใส่ `user_id` ใน scope `user_for_token` เพิ่มเงื่อนไข `disabled_at IS NULL`
2. dependency `principal` โหลด `Principal(user_id, username, global_role, roles: dict[project_id, ProjectRole])` จากฐานข้อมูล
3. endpoint ที่แตะ resource เดี่ยวเรียก `guard.dataset(id, Action.EDIT)` และ guard ตัวอื่นแบบเดียวกัน
4. endpoint ที่คืนรายการส่ง `principal.visible(project_id)` ซึ่งได้ `set[int]` หรือ `None` (ทุกโปรเจค) ไปให้ service

## Components and Interfaces

### `mltp/access/policy.py` (ใหม่, ไม่มี I/O)

```python
class GlobalRole(StrEnum): ADMIN = "admin"; MEMBER = "member"
class ProjectRole(StrEnum): OWNER = "owner"; EDITOR = "editor"; VIEWER = "viewer"
class Action(StrEnum): READ = "read"; EDIT = "edit"; MANAGE = "manage"
class Decision(StrEnum): ALLOW = "allow"; NOT_FOUND = "not_found"; FORBIDDEN = "forbidden"

RANK = {VIEWER: 1, EDITOR: 2, OWNER: 3}
NEEDS = {READ: VIEWER, EDIT: EDITOR, MANAGE: OWNER}

def decide(global_role: GlobalRole, project_role: ProjectRole | None, action: Action) -> Decision:
    if global_role is GlobalRole.ADMIN: return Decision.ALLOW
    if project_role is None: return Decision.NOT_FOUND
    return Decision.ALLOW if RANK[project_role] >= RANK[NEEDS[action]] else Decision.FORBIDDEN
```

### `mltp/access/principal.py` (ใหม่)

- `Principal` dataclass: `user_id: int | None`, `username: str | None`, `global_role`, `roles: Mapping[int, ProjectRole]`
- `is_admin`, `role_in(project_id)`, `visible(project_id: int | None) -> set[int] | None` (Admin ที่ไม่ระบุโปรเจคได้ `None`)
- `can_edit_somewhere() -> bool`
- dependency `get_principal(request, engine, settings)`: ถ้า login ปิด คืน Admin ที่ไม่มี `user_id` (Requirement 7.1)
- `CurrentPrincipal = Annotated[Principal, Depends(get_principal)]`

### `mltp/access/guard.py` (ใหม่)

```python
class Guard:
    def project(self, project_id: int, action: Action) -> None
    def dataset(self, dataset_id: int, action: Action) -> int          # คืน project_id
    def experiment(self, experiment_id: int, action: Action) -> int    # ผ่าน experiments.dataset_id
    def run(self, run_id: int, action: Action) -> int                  # ผ่าน runs -> experiments -> datasets
    def connector(self, connector_id: int, action: Action) -> int
    def job(self, job_id: int, action: Action) -> int
```

- แต่ละ method หา `project_id` ด้วย query เดียว ถ้าไม่พบ resource หรือ `decide` ได้ `NOT_FOUND` ให้ raise `ApiError(404, <รหัส not-found เดิมของ resource>)` เช่น `dataset.not_found`, `training.run_not_found` ใช้รหัสเดิมที่ router ใช้อยู่
- ถ้าได้ `FORBIDDEN` ให้ raise `ApiError(403, "auth.forbidden")`
- dependency `get_guard` สร้าง `Guard(engine, principal)`

### การจับคู่ endpoint กับ action

| Router | Read_Action | Edit_Action |
|---|---|---|
| datasets | list, get, rows, profile (GET), recipes | upload (`project_id` ใน query), profile (POST), prepare preview, prepare save |
| connectors | list, get | create (`project_id` ใน body), delete, test, fetch; `server-files` ต้อง `can_edit_somewhere()` |
| training | experiments list/get, runs list/get, suggest-task | create run (ใช้ `guard.dataset`) |
| serving | model info, predict, model download, predictions download (`guard.job`) | predict-batch |
| jobs | list, summary, get, events | create, cancel |
| housekeeping | – | delete dataset, experiment, run |
| projects | list (ของตัวเอง) | create (ทุก Active_User) |
| projects/{id} | get | rename, delete, members (Manage_Action) |
| users | – | ทุก endpoint ต้องเป็น Admin |

`training/models`, `training/system`, `training/recommend`, `system/stats`, `auth/*` ไม่ผูกกับโปรเจค แค่ต้อง login เหมือนเดิม

`POST /api/jobs` ทั่วไปรับ `project_id` ใน body และต้องมี Edit_Action ในโปรเจคนั้น

### Services ที่เปลี่ยน

- `DatasetService.list_datasets(..., project_ids)`, `list_recipes(..., project_ids)`, `create_import(..., project_id)`
- `ConnectorService.list(..., project_ids)`, `create(..., project_id)`; `fetch` ส่ง `project_id` ของ connector ไปที่ `create_import` (Requirement 5.6)
- `TrainingService.list_experiments/list_runs(..., project_ids)` join ไป `datasets.project_id`
- `JobService.enqueue(..., project_id)`, `list(..., project_ids)`, `summary(project_ids)`
- `JobContext.enqueue` ใช้ `project_id` ของ job ปัจจุบัน เหมือนที่ใช้ `created_by` อยู่แล้ว (Requirement 5.5)
- `project_ids=None` แปลว่าไม่กรอง ส่วน `set()` ว่างให้ผลว่างโดยไม่ query

### `mltp/access/projects.py` + `router.py` (ใหม่)

```
GET    /api/projects                         -> [ProjectOut{id,name,role,created_at}]
POST   /api/projects        {name}           -> ProjectOut (201)
GET    /api/projects/{id}                    -> ProjectOut
PATCH  /api/projects/{id}   {name}           -> ProjectOut
DELETE /api/projects/{id}                    -> 204 | 409 project.not_empty
GET    /api/projects/{id}/members            -> [MemberOut{user_id,username,role,disabled}]
POST   /api/projects/{id}/members {user_id, role} -> MemberOut (201)
PATCH  /api/projects/{id}/members/{user_id} {role} -> MemberOut
DELETE /api/projects/{id}/members/{user_id}  -> 204
```

- `ProjectService` ทำการตรวจ owner คนสุดท้ายและเปลี่ยนแปลงใน transaction เดียว (`BEGIN IMMEDIATE` ของ SQLite ผ่าน `engine.begin()`) เพื่อไม่ให้สอง request แข่งกันจนไม่เหลือ owner
- ชื่อตรวจด้วย `name.strip()` ยาว 1-80 และเก็บ `name_key = casefold()` ที่มี unique index

### `mltp/auth` ที่เปลี่ยน

- `users` เพิ่ม `role` และ `disabled_at`
- `setup` สร้าง Admin และสร้าง Project `Default` ให้เป็น owner ถ้ายังไม่มี Project ใดเลย ติดตั้งใหม่ก็มีโปรเจคพร้อมใช้ (Requirement 3.9)
- `create_user(username, password, role=MEMBER)`
- endpoint ใหม่: `PATCH /api/users/{id}` รับ `{role?, disabled?}` ตรวจ Admin คนสุดท้ายใน transaction เดียว การปิดบัญชีลบ session ทั้งหมดของบัญชีนั้น
- `login` และ `user_for_token` ไม่รับบัญชีที่ `disabled_at` ไม่เป็น null โดยตอบ `auth.invalid_login` และ `auth.required` ตามลำดับ (Requirement 2.2, 2.3)
- `UserOut` เพิ่ม `role` และ `disabled`
- `GET /api/users` ยังให้ Active_User ทุกคนเรียกได้ เพื่อให้ owner เลือกคนเข้าโปรเจคได้ แต่คืนแค่ `id`, `username`, `disabled` ถ้าผู้เรียกไม่ใช่ Admin ส่วน `POST`/`PATCH` ต้องเป็น Admin

### Frontend

- `lib/api/projects.ts`: client ของ endpoint ข้างบน
- `lib/api/auth.ts`: เพิ่ม `role` ใน `User` และเพิ่ม `updateUser(id, {role?, disabled?})`
- `lib/access.ts`: `can(globalRole, projectRole | null, action)` ใช้ตารางเดียวกับ `decide()` ไว้ซ่อนปุ่ม (Requirement 8.6) แต่ backend ยังเป็นผู้ตัดสินจริง
- `lib/projects.svelte.ts`: state ของโปรเจคที่เลือก ประกอบด้วย `list`, `current`, `load()`, `select(id)` เก็บ `mltp.project` ใน `localStorage` ฟังก์ชันบริสุทธิ์ `pickProject(remembered, visible)` คืน id ที่จำไว้ถ้ายังเห็นอยู่ ไม่เช่นนั้นคืนตัวแรก หรือ `null` (Requirement 8.3, 8.4)
- `ProjectSwitcher.svelte` ใน header ของ `+layout.svelte` มีรายการโปรเจค, role, ปุ่ม "สร้างโปรเจค" และลิงก์ตั้งค่าเมื่อจัดการได้
- `ProjectEmpty.svelte`: empty state เมื่อไม่มีโปรเจค (Requirement 8.5)
- หน้า list (`/`, `/datasets`, `/connectors`, `/experiments`, `/jobs`) ส่ง `project_id` ของโปรเจคที่เลือก และโหลดใหม่เมื่อสลับโปรเจค ฟอร์มอัปโหลดและสร้าง connector ส่ง `project_id`
- `routes/projects/[id]/settings/+page.svelte`: เปลี่ยนชื่อ, ลบ (ใช้ `ConfirmDelete` เดิม), ตารางสมาชิกพร้อมเลือก role, เพิ่มและเอาออก
- `routes/system/+page.svelte`: ส่วนบัญชีที่มีอยู่แล้วแสดง role, ช่องเลือก role ตอนสร้าง, ปุ่มเปลี่ยน role และปิดหรือเปิดใช้งาน แสดงเฉพาะ Admin (Requirement 8.7)
- `lib/api/client.ts` แปลรหัส error ผ่าน i18n ซึ่งมีอยู่แล้ว เพิ่มรหัสใหม่ใน `th.json`, `en.json`, `zh.json` (Requirement 8.9, 8.10)

## Data Models

Migration `0008_roles_projects.py` (SQLite ต้องใช้ `op.batch_alter_table`):

```
users            + role VARCHAR(16) NOT NULL DEFAULT 'member' CHECK (role IN ('admin','member'))
                 + disabled_at DATETIME NULL
projects         id PK, name VARCHAR(80) NOT NULL, name_key VARCHAR(80) NOT NULL UNIQUE,
                 created_by VARCHAR(128), created_at DATETIME NOT NULL
project_members  project_id FK projects ON DELETE CASCADE, user_id FK users ON DELETE CASCADE,
                 role VARCHAR(16) NOT NULL CHECK (role IN ('owner','editor','viewer')),
                 added_at DATETIME NOT NULL, PRIMARY KEY (project_id, user_id)
datasets         + project_id INTEGER NOT NULL FK projects ON DELETE RESTRICT, index
connectors       + project_id INTEGER NOT NULL FK projects ON DELETE RESTRICT, index
jobs             + project_id INTEGER NULL FK projects ON DELETE CASCADE, index
```

ลำดับใน `upgrade()`:
1. เพิ่มคอลัมน์ใน `users` แล้ว `UPDATE users SET role='admin'` (Requirement 1.3)
2. สร้าง `projects`, `project_members`
3. ถ้ามีแถวใน `users`, `datasets`, `connectors` หรือ `jobs` ให้ใส่ Project `Default` และใส่ทุก user เป็น owner (Requirement 3.4, 3.5)
4. เพิ่ม `project_id` แบบ nullable, `UPDATE ... SET project_id = <default id>`, แล้วเปลี่ยนเป็น NOT NULL สำหรับ `datasets` และ `connectors`

`jobs.project_id` เป็น nullable เพราะงานระบบที่ไม่ผูกกับโปรเจค (ถ้ามีในอนาคต) จะเห็นได้เฉพาะ Admin ส่วนงานที่ API สร้างต้องใส่ `project_id` เสมอ

`downgrade()` ลบคอลัมน์และตารางใหม่ตามลำดับย้อนกลับ ก่อนอัปเกรดฐานข้อมูลจริงให้สำรองก่อนด้วย backup CLI ที่มีอยู่ (`python -m mltp.housekeeping.backup`)

`tables.py` ของแต่ละโมดูลเพิ่มคอลัมน์ให้ตรงกับ migration ตามแบบเดิม (migration คือแหล่งความจริง)

## Error Handling

| สถานการณ์ | Status | รหัส |
|---|---|---|
| ไม่ใช่ Admin เรียก endpoint จัดการบัญชี | 403 | `auth.forbidden` |
| role ไม่พอใน Project | 403 | `auth.forbidden` |
| ไม่ใช่ Member และไม่ใช่ Admin | 404 | รหัส not-found เดิมของ resource |
| `server-files` โดยคนที่ไม่มีสิทธิ์แก้ไขในโปรเจคใดเลย | 403 | `auth.forbidden` |
| เหลือ Admin ที่ใช้งานได้ 0 คน | 409 | `users.last_admin` |
| เหลือ owner 0 คนในโปรเจค | 409 | `project.last_owner` |
| ชื่อโปรเจคซ้ำ (ไม่สนตัวพิมพ์) | 409 | `project.name_taken` |
| ชื่อว่างหรือยาวเกิน 80 | 422 | `project.name_invalid` |
| ลบโปรเจคที่ยังมีของ | 409 | `project.not_empty` |
| เพิ่มคนที่เป็นสมาชิกอยู่แล้ว | 409 | `project.already_member` |
| เพิ่มบัญชีที่ไม่มีหรือถูกปิด | 404 | `users.not_found` |
| บัญชีถูกปิดแล้ว login | 401 | `auth.invalid_login` |
| token ของบัญชีที่ถูกปิด | 401 | `auth.required` |
| upload/create ไม่ส่ง `project_id` | 422 | `project.required` |

ทุก error ใช้ `ApiError(status, code, params)` และรูปแบบ `{code, params}` เดิม

## Testing Strategy

- **Property-based tests**: ใช้ Hypothesis (เพิ่มใน dev dependencies ของ `backend/pyproject.toml`) ตั้ง `max_examples=200` (อย่างน้อย 100) แต่ละ property มี test หนึ่งตัวที่ติด tag `# Feature: roles-projects, Property N: ...`
- **Unit tests**: ตัวอย่างของ Requirement 1.2, 1.4, 2.x, 3.1, 3.7, 3.8, 3.9, 4.2, 4.3, 4.6, 5.4-5.6, 6.10, 7.x
- **Integration tests** (`TestClient` + SQLite ชั่วคราว): migration 0007 → 0008 บนฐานข้อมูลที่มีข้อมูลเดิม (Requirement 1.3, 3.4, 3.5), ตาราง endpoint × role ทุกแถวของตาราง "การจับคู่ endpoint กับ action" ด้วยผู้ใช้สามคน (owner, editor, viewer) และคนนอก (Requirement 5.3, 6.1-6.6), การเปลี่ยน role หรือปิดบัญชีมีผลใน request ถัดไป (Requirement 1.5, 4.4, 6.11)
- **Test เดิม**: `tests/conftest.py` ปิด login อยู่แล้ว จึงได้สิทธิ์ Admin ตาม Requirement 7.1 test เดิมที่สร้าง dataset หรือ connector ต้องส่ง `project_id` ผ่าน fixture `project` ใหม่
- **Frontend** (vitest + Testing Library): `pickProject` แบบ edge case, ตาราง `can()` ตรงกับตารางของ backend, ProjectSwitcher, empty state, การซ่อนปุ่มของ viewer, หน้า settings ของโปรเจค, ส่วนบัญชีในหน้า System, การแปลรหัส error ใหม่ ส่วน test ที่ตรวจว่าทั้ง 3 ภาษามี key เท่ากันมีอยู่แล้ว
- **Manual**: ล็อกอินในเบราว์เซอร์จริงด้วยสามบัญชี (owner, editor, viewer) และถ่ายภาพหน้าจอ

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system, essentially a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: ตารางการตัดสินสิทธิ์

*For any* `global_role` ใน {admin, member}, `project_role` ใน {owner, editor, viewer, ไม่มี} และ `action` ใน {read, edit, manage}, `decide(global_role, project_role, action)` SHALL เท่ากับตารางอ้างอิงที่เขียนแยกใน test คือ admin ได้ ALLOW เสมอ, member ที่ไม่มี role ได้ NOT_FOUND, member ที่มี role ได้ ALLOW เมื่อ role ถึงระดับที่ action ต้องการ และได้ FORBIDDEN ในกรณีอื่น ทั้งนี้การจัดการบัญชีถือเป็น action ที่ต้องเป็น admin

**Validates: Requirements 1.6, 4.7, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**

### Property 2: role ที่สูงกว่าไม่มีสิทธิ์น้อยกว่า

*For any* global role, project role สองตัว `a` และ `b` ที่ `RANK[a] >= RANK[b]` และ action ใดๆ, ถ้า `decide(g, b, action)` เป็น ALLOW แล้ว `decide(g, a, action)` SHALL เป็น ALLOW ด้วย และสำหรับ role และ action ใดๆ, `decide(admin, role, action)` SHALL เป็น ALLOW

**Validates: Requirements 6.1, 6.2, 6.3, 6.4**

### Property 3: มี Admin ที่ใช้งานได้อย่างน้อยหนึ่งคนเสมอ

*For any* ลำดับคำสั่งที่สุ่มจาก สร้างบัญชี (พร้อม role), เปลี่ยน role, ปิดใช้งาน และเปิดใช้งาน ที่ใช้ผ่าน `AuthService` บนฐานข้อมูลที่เริ่มด้วย Admin หนึ่งคน, หลังทุกคำสั่งจำนวน Active_User ที่เป็น admin SHALL มากกว่าหรือเท่ากับ 1 และคำสั่งที่ถูกปฏิเสธด้วย `users.last_admin` SHALL ไม่เปลี่ยนแถวใดในตาราง `users`

**Validates: Requirements 1.7**

### Property 4: ทุกโปรเจคมี owner อย่างน้อยหนึ่งคนเสมอ

*For any* ลำดับคำสั่งที่สุ่มจาก เพิ่มสมาชิก, เปลี่ยน role และเอาสมาชิกออก บนโปรเจคที่เริ่มด้วย owner หนึ่งคน, หลังทุกคำสั่งโปรเจค SHALL มี Member ที่เป็น owner อย่างน้อยหนึ่งคน และคำสั่งที่ถูกปฏิเสธด้วย `project.last_owner` SHALL ไม่เปลี่ยนแถวใดในตาราง `project_members`

**Validates: Requirements 4.5**

### Property 5: ชื่อโปรเจคถูกต้องและไม่ซ้ำ

*For any* ลำดับคำสั่งสร้างและเปลี่ยนชื่อโปรเจคด้วยข้อความที่สุ่ม (รวมช่องว่าง, ตัวพิมพ์ใหญ่เล็กต่างกัน, อักษรไทย และความยาว 0-100), คำสั่ง SHALL สำเร็จก็ต่อเมื่อชื่อหลัง trim ยาว 1-80 และไม่มีโปรเจคอื่นที่ชื่อ casefold ตรงกัน และหลังทุกคำสั่งไม่มีสองโปรเจคใดที่ `name_key` ซ้ำกัน

**Validates: Requirements 3.2, 3.3**

### Property 6: รายการแสดงเฉพาะโปรเจคที่มองเห็น

*For any* ชุดข้อมูลที่สุ่ม ประกอบด้วยผู้ใช้ (admin หรือ member), โปรเจค, สมาชิกภาพ และ dataset, connector, experiment, run และ job ที่กระจายในโปรเจคเหล่านั้น และ *for any* ผู้ใช้กับตัวกรอง `project_id` ที่เลือกได้ (รวมโปรเจคที่ผู้ใช้มองไม่เห็น), ผลของ list endpoint ทุกตัว (projects, datasets, connectors, experiments, runs, jobs, recipes) SHALL เท่ากับผลของการกรองอ้างอิงในหน่วยความจำ (ของที่ project ∈ Visible_Project ∩ ตัวกรอง) และจำนวนใน job summary SHALL เท่ากับจำนวน job ในผลการกรองอ้างอิงเดียวกัน

**Validates: Requirements 3.6, 6.7, 6.8, 6.9**
