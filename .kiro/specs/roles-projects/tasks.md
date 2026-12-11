# Implementation Plan: roles-projects

## Overview

เพิ่ม role ระดับระบบ, โปรเจค และสิทธิ์รายโปรเจค ใน backend (Python, FastAPI, SQLAlchemy Core, Alembic) และ frontend (SvelteKit, TypeScript) ทำจากฐานข้อมูลขึ้นไป: migration → policy บริสุทธิ์ → บัญชี → โปรเจค → ตรวจสิทธิ์ทุก router → หน้าจอ

ทุก task ต้องผ่าน ruff, mypy, pytest (backend) และ prettier, eslint, svelte-check, vitest (frontend) ก่อนนับว่าเสร็จ ตามกติกาเดิมของโปรเจค

## Tasks

- [x] 1. Migration และตาราง
  - [x] 1.1 เขียน migration `0008_roles_projects.py`
    - เพิ่ม `users.role` (CHECK admin/member) และ `users.disabled_at`, แล้วตั้ง `role='admin'` ให้ทุกแถวเดิม
    - สร้าง `projects` (unique `name_key`) และ `project_members` (PK `project_id, user_id`, CHECK owner/editor/viewer)
    - ถ้ามีข้อมูลเดิม สร้าง `Default`, ใส่ทุก user เป็น owner, เติม `project_id` ใน `datasets`, `connectors`, `jobs` แล้วเปลี่ยน `datasets` และ `connectors` เป็น NOT NULL ด้วย `batch_alter_table`
    - เขียน `downgrade()` ย้อนกลับครบ
    - _Requirements: 1.1, 1.3, 3.4, 3.5, 4.1, 5.1_
  - [x] 1.2 อัปเดต `tables.py` ของ `auth`, `datasets`, `connectors`, `jobs` และสร้าง `access/tables.py` ให้ตรงกับ migration
    - _Requirements: 1.1, 4.1, 5.1_
  - [x] 1.3 เขียน integration test ของ migration
    - สร้างฐานข้อมูลที่ 0007 พร้อม user, dataset, connector, job แล้วอัปเกรดเป็น 0008 ตรวจว่าทุก user เป็น admin และ owner ของ `Default` และทุก resource อยู่ใน `Default`
    - ตรวจว่าฐานข้อมูลว่างอัปเกรดแล้วไม่มี `Default`, และ downgrade แล้ว upgrade ซ้ำได้
    - _Requirements: 1.3, 3.4, 3.5_

- [x] 2. Policy บริสุทธิ์
  - [x] 2.1 สร้าง `mltp/access/policy.py` มี `GlobalRole`, `ProjectRole`, `Action`, `Decision`, `RANK`, `NEEDS`, `decide()`
    - เพิ่ม `hypothesis` ใน dev dependencies ของ `backend/pyproject.toml`
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_
  - [x] 2.2 เขียน property test ของตารางการตัดสินสิทธิ์
    - **Property 1: ตารางการตัดสินสิทธิ์**
    - **Validates: Requirements 1.6, 4.7, 6.1, 6.2, 6.3, 6.4, 6.5, 6.6**
  - [x] 2.3 เขียน property test ว่า role ที่สูงกว่าไม่มีสิทธิ์น้อยกว่า
    - **Property 2: role ที่สูงกว่าไม่มีสิทธิ์น้อยกว่า**
    - **Validates: Requirements 6.1, 6.2, 6.3, 6.4**

- [x] 3. role และการปิดบัญชี
  - [x] 3.1 แก้ `AuthService`
    - `setup` ให้ role admin และสร้าง `Default` ถ้ายังไม่มีโปรเจค
    - `create_user(..., role=MEMBER)`
    - `update_user(user_id, role=None, disabled=None)` ตรวจ Admin คนสุดท้ายใน transaction เดียว และลบ session ทั้งหมดเมื่อปิดบัญชี
    - `login` และ `user_for_token` ไม่รับบัญชีที่ถูกปิด
    - _Requirements: 1.2, 1.4, 1.5, 1.7, 2.1, 2.2, 2.3, 2.4, 3.9_
  - [x] 3.2 แก้ router ของบัญชี
    - `UserOut` เพิ่ม `role` และ `disabled`
    - เพิ่ม `PATCH /api/users/{id}`
    - `POST`/`PATCH` ต้องเป็น Admin; `GET /api/users` คืนแค่ `id`, `username`, `disabled` ให้คนที่ไม่ใช่ Admin
    - map `users.last_admin` เป็น 409, `auth.forbidden` เป็น 403, `users.not_found` เป็น 404
    - _Requirements: 1.4, 1.6, 1.7, 2.1_
  - [x] 3.3 เขียน property test ว่ามี Admin ที่ใช้งานได้อย่างน้อยหนึ่งคนเสมอ
    - ใช้ Hypothesis stateful (`RuleBasedStateMachine`) กับ `AuthService` บน SQLite ชั่วคราว
    - **Property 3: มี Admin ที่ใช้งานได้อย่างน้อยหนึ่งคนเสมอ**
    - **Validates: Requirements 1.7**
  - [x] 3.4 เขียน unit test และ API test ของบัญชี
    - บัญชีแรกเป็น admin และได้ `Default`, role ตั้งต้นเป็น member, member เรียก `POST /api/users` ได้ 403
    - ปิดบัญชีแล้ว session เดิมได้ 401 `auth.required`, login ด้วยรหัสถูกได้ 401 `auth.invalid_login`, เปิดคืนแล้ว login ได้, `created_by` ของ dataset ยังอยู่
    - เปลี่ยน role แล้ว request ถัดไปเห็นผลทันที
    - _Requirements: 1.2, 1.4, 1.5, 1.6, 2.1, 2.2, 2.3, 2.4, 2.5, 3.9_

- [x] 4. โปรเจคและสมาชิก
  - [x] 4.1 สร้าง `mltp/access/principal.py`
    - `Principal`, `get_principal` ที่อ่าน role จากฐานข้อมูลทุก request, `visible()`, `can_edit_somewhere()`
    - ถ้า login ปิด ให้คืน Admin
    - _Requirements: 6.4, 6.11, 7.1_
  - [x] 4.2 สร้าง `mltp/access/projects.py` (`ProjectService`)
    - create (ผู้สร้างเป็น owner), rename, delete เมื่อว่าง (ลบ job ที่จบแล้ว), list ตาม `visible`
    - add, change, remove member พร้อมตรวจ owner คนสุดท้ายใน transaction เดียว
    - ตรวจชื่อด้วย trim, ยาว 1-80, `casefold` ไม่ซ้ำ
    - _Requirements: 3.1, 3.2, 3.3, 3.6, 3.7, 3.8, 4.2, 4.3, 4.4, 4.5, 4.6_
  - [x] 4.3 สร้าง `mltp/access/router.py` และลงทะเบียนใน `main.py`
    - endpoint ตามที่ระบุใน design ทุกตัว ใช้ `Guard.project` (task 6.1 ทำก่อนใน dependency graph) กับ Manage_Action
    - _Requirements: 3.1, 3.6, 3.7, 3.8, 4.2, 4.3, 4.4, 4.5, 4.7_
  - [x] 4.4 เขียน property test ว่าทุกโปรเจคมี owner อย่างน้อยหนึ่งคนเสมอ
    - **Property 4: ทุกโปรเจคมี owner อย่างน้อยหนึ่งคนเสมอ**
    - **Validates: Requirements 4.5**
  - [x] 4.5 เขียน property test ว่าชื่อโปรเจคถูกต้องและไม่ซ้ำ
    - **Property 5: ชื่อโปรเจคถูกต้องและไม่ซ้ำ**
    - **Validates: Requirements 3.2, 3.3**
  - [x] 4.6 เขียน unit test และ API test ของโปรเจค
    - ผู้สร้างเป็น owner, ลบโปรเจคที่ยังมี dataset ได้ 409, ลบโปรเจคว่างแล้วสมาชิกหายด้วย
    - เพิ่มคนที่เป็นสมาชิกอยู่แล้วได้ 409, เพิ่มบัญชีที่ถูกปิดได้ 404, editor เรียก endpoint สมาชิกได้ 403
    - เอาสมาชิกออกแล้ว dataset ที่เขาสร้างยังอยู่
    - _Requirements: 3.1, 3.7, 3.8, 4.2, 4.3, 4.6, 4.7_

- [x] 5. Checkpoint
  - รัน ruff, mypy และ pytest ทั้งชุดให้ผ่าน ถามผู้ใช้ถ้ามีคำถาม

- [ ] 6. ตรวจสิทธิ์ทุก router
  - [x] 6.1 สร้าง `mltp/access/guard.py`
    - `Guard.project/dataset/experiment/run/connector/job` หา `project_id` ด้วย query เดียว ใช้ `decide()` แล้ว raise 404 ด้วยรหัสเดิมของ resource หรือ 403 `auth.forbidden`
    - _Requirements: 5.2, 6.5, 6.6_
  - [x] 6.2 ใส่ `project_id` ใน job
    - `JobService.enqueue(..., project_id)`, `list(..., project_ids)`, `summary(project_ids)`
    - `JobContext.enqueue` ส่งต่อ `project_id` ของ job ปัจจุบัน
    - `POST /api/jobs` รับ `project_id` และต้องมี Edit_Action
    - get, events และ cancel ใช้ `Guard.job`
    - _Requirements: 5.4, 5.5, 6.7, 6.9_
  - [x] 6.3 ตรวจสิทธิ์ใน datasets router และ `DatasetService`
    - upload ต้องมี `project_id` (422 `project.required`) และ Edit_Action
    - list และ recipes กรองด้วย `visible()`
    - get, rows, profile ใช้ READ ส่วน profile ใหม่และ prepare ใช้ EDIT
    - _Requirements: 5.2, 5.3, 5.4, 6.1, 6.2, 6.7, 6.8_
  - [x] 6.4 ตรวจสิทธิ์ใน connectors router และ `ConnectorService`
    - create ต้องมี `project_id` และ Edit_Action, list กรอง, get ใช้ READ, delete/test/fetch ใช้ EDIT
    - fetch สร้าง dataset ในโปรเจคของ connector
    - `server-files` ต้อง `can_edit_somewhere()`
    - _Requirements: 5.3, 5.6, 6.7, 6.8, 6.10_
  - [x] 6.5 ตรวจสิทธิ์ใน training router และ `TrainingService`
    - list experiments และ runs join ไป `datasets.project_id` และกรอง
    - get ใช้ READ, create run ใช้ `Guard.dataset(..., EDIT)`, suggest-task ใช้ READ
    - _Requirements: 5.2, 6.1, 6.2, 6.7, 6.8_
  - [x] 6.6 ตรวจสิทธิ์ใน serving และ housekeeping router
    - model info, predict, model download ใช้ `Guard.run(..., READ)`, predict-batch ใช้ EDIT, predictions download ใช้ `Guard.job(..., READ)`
    - delete dataset, experiment, run ใช้ EDIT
    - _Requirements: 5.2, 6.1, 6.2_
  - [x] 6.7 แก้ test เดิมให้ส่ง `project_id`
    - เพิ่ม fixture `project` ใน `tests/conftest.py` แล้วแก้ test ที่สร้าง dataset, connector หรือ job
    - ตรวจว่า login ปิดแล้วยังเก็บ `project_id` และทำได้ทุกอย่าง
    - _Requirements: 7.1, 7.2_
  - [~] 6.8 เขียน property test ว่ารายการแสดงเฉพาะโปรเจคที่มองเห็น
    - สุ่มผู้ใช้, โปรเจค, สมาชิกภาพ และ resource แล้วเทียบผลของ list endpoint ทุกตัวและ job summary กับการกรองในหน่วยความจำ
    - **Property 6: รายการแสดงเฉพาะโปรเจคที่มองเห็น**
    - **Validates: Requirements 3.6, 6.7, 6.8, 6.9**
  - [~] 6.9 เขียน integration test ตาราง endpoint × role
    - ผู้ใช้สี่คน (owner, editor, viewer, คนนอก) เรียกทุก endpoint ในตาราง "การจับคู่ endpoint กับ action" ของ design ตรวจ status และรหัส
    - ตรวจว่าคนนอกได้รหัส not-found เดียวกับ id ที่ไม่มีอยู่จริง
    - job ต่อเนื่องที่ worker สร้างอยู่ในโปรเจคเดียวกับ job แรก
    - _Requirements: 5.3, 5.4, 5.5, 6.1, 6.2, 6.3, 6.5, 6.6, 6.10, 6.11_

- [~] 7. Checkpoint
  - รัน ruff, mypy และ pytest ทั้งชุดให้ผ่าน ถามผู้ใช้ถ้ามีคำถาม

- [ ] 8. Frontend
  - [~] 8.1 สร้าง API client และ helper สิทธิ์
    - `lib/api/projects.ts`, เพิ่ม `role` และ `updateUser` ใน `lib/api/auth.ts`
    - `lib/access.ts` มี `can()` ที่ใช้ตารางเดียวกับ `decide()`
    - _Requirements: 8.6, 8.7, 8.8_
  - [~] 8.2 สร้าง state ของโปรเจค `lib/projects.svelte.ts`
    - `pickProject(remembered, visible)`, `load()`, `select()` และเก็บใน `localStorage` key `mltp.project`
    - _Requirements: 8.3, 8.4_
  - [~] 8.3 สร้าง `ProjectSwitcher.svelte` และ `ProjectEmpty.svelte` แล้วใส่ใน `+layout.svelte`
    - switcher แสดงโปรเจคที่มองเห็นพร้อม role, ปุ่มสร้างโปรเจค และลิงก์ตั้งค่าเมื่อจัดการได้
    - empty state เมื่อไม่มีโปรเจค
    - _Requirements: 8.1, 8.5_
  - [~] 8.4 แก้หน้า list และฟอร์มให้ใช้โปรเจคที่เลือก
    - `/`, `/datasets`, `/connectors`, `/experiments`, `/jobs` ส่ง `project_id` และโหลดใหม่เมื่อสลับ
    - ฟอร์มอัปโหลดและ `ConnectorForm` ส่ง `project_id`
    - ซ่อนปุ่ม Edit_Action (อัปโหลด, prepare, เทรน, ทำนาย batch, ยกเลิก, ลบ, สร้างและดึงข้อมูล connector) เมื่อเป็น viewer
    - _Requirements: 8.2, 8.6_
  - [~] 8.5 สร้างหน้า `routes/projects/[id]/settings/+page.svelte`
    - เปลี่ยนชื่อ, ลบด้วย `ConfirmDelete`, ตารางสมาชิกพร้อมเลือก role, เพิ่มจากรายชื่อบัญชี และเอาออก
    - _Requirements: 8.8_
  - [~] 8.6 แก้ส่วนบัญชีใน `routes/system/+page.svelte`
    - แสดง role และสถานะ, เลือก role ตอนสร้าง, เปลี่ยน role, ปิดและเปิดใช้งาน เฉพาะ Admin
    - _Requirements: 8.7_
  - [~] 8.7 เพิ่มข้อความใน `th.json`, `en.json`, `zh.json`
    - ข้อความหน้าจอใหม่ทั้งหมด และรหัส error `auth.forbidden`, `users.last_admin`, `users.not_found`, `project.name_taken`, `project.name_invalid`, `project.not_empty`, `project.already_member`, `project.last_owner`, `project.required`
    - _Requirements: 8.9, 8.10_
  - [~] 8.8 เขียน vitest
    - edge case ของ `pickProject` (จำไว้แล้วยังเห็น, จำไว้แต่หายไป, ไม่มีโปรเจค)
    - ตาราง `can()` ตรงกับตารางอ้างอิงเดียวกับ Property 1
    - ProjectSwitcher, empty state, การซ่อนปุ่มของ viewer, หน้า settings, ส่วนบัญชีใน System และการแสดงข้อความ error ใหม่
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6, 8.7, 8.8, 8.9_

- [~] 9. Checkpoint สุดท้าย
  - รัน backend และ frontend checks ทั้งหมด, `impeccable detect`, และ `docker compose build` กับ `up` แล้วลองล็อกอินสามบัญชี (owner, editor, viewer) ในเบราว์เซอร์
  - อัปเดต `README.md` และ `docs/architecture.md` ส่วนบัญชีและโปรเจค ถามผู้ใช้ถ้ามีคำถาม

## Notes

- ไม่มี task ที่เป็น optional เพราะงานนี้เกี่ยวกับความปลอดภัย test ของสิทธิ์จึงต้องมีครบ
- ก่อนอัปเกรดฐานข้อมูลที่ใช้งานจริง ให้สำรองด้วย `python -m mltp.housekeeping.backup`
- Property test ใช้ Hypothesis อย่างน้อย 100 ตัวอย่างต่อ property และติด tag `# Feature: roles-projects, Property N`

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["1.3", "2.1"] },
    { "id": 3, "tasks": ["2.2", "2.3", "3.1"] },
    { "id": 4, "tasks": ["3.2", "3.3", "4.1"] },
    { "id": 5, "tasks": ["3.4", "4.2", "6.1"] },
    { "id": 6, "tasks": ["4.3", "4.4", "4.5"] },
    { "id": 7, "tasks": ["4.6"] },
    { "id": 8, "tasks": ["5", "6.2"] },
    { "id": 9, "tasks": ["6.3", "6.4", "6.5"] },
    { "id": 10, "tasks": ["6.6"] },
    { "id": 11, "tasks": ["6.7"] },
    { "id": 12, "tasks": ["6.8", "6.9"] },
    { "id": 13, "tasks": ["7", "8.1", "8.2"] },
    { "id": 14, "tasks": ["8.3", "8.5", "8.6", "8.7"] },
    { "id": 15, "tasks": ["8.4"] },
    { "id": 16, "tasks": ["8.8"] },
    { "id": 17, "tasks": ["9"] }
  ]
}
```
