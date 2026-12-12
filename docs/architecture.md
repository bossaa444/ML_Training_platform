# Architecture

ML Training Platform เป็น web app สำหรับ data science และ ML training กับข้อมูลจำนวนมาก
รายละเอียดเต็มอยู่ใน `.kiro/specs/ml-platform-web/` (requirements, design, tasks)

## ภาพรวม

```mermaid
flowchart LR
    U[Browser SvelteKit SPA] -->|REST + SSE| API[FastAPI]
    API --> META[(SQLite metadata, jobs)]
    API --> DUCK[DuckDB]
    DUCK --> PQ[(Parquet datasets)]
    W[Worker process] -->|poll jobs| META
    W --> PQ
    W --> ART[(Model artifacts)]
```

- **API** รับคำสั่งและเสิร์ฟไฟล์ static ของ frontend ไม่รันงานหนักเอง
- **Worker** ดึงงานจากตาราง `jobs` มารัน (ingest, profile, train, predict) แยก process จาก API
- **DuckDB + Parquet** ให้ query ข้อมูลที่ใหญ่กว่า RAM ได้
- **SQLite** เก็บ metadata, คิวงาน, experiment และ run

## โครงสร้างโฟลเดอร์

| โฟลเดอร์ | หน้าที่ |
|---|---|
| `backend/` | FastAPI, worker, ตรรกะ ML (`src/mltp/`), migrations, tests |
| `frontend/` | SvelteKit (static SPA), i18n, design tokens |
| `config/` | ค่าเริ่มต้นของโมเดล (`models.yaml`) |
| `deploy/` | Dockerfile, docker compose, `.env.example` |
| `docs/` | เอกสารนี้และคู่มือใน `guides/` |
| `samples/` | ข้อมูลตัวอย่างขนาดเล็ก แยกตามประเภท |
| `scripts/` | สคริปต์ dev และ `download_pretrained.py` |
| `legacy/streamlit/` | แอป Streamlit เดิม เก็บไว้อ้างอิงสำหรับโมดูลรอบถัดไป ไม่พัฒนาต่อ |
| `data/` | ข้อมูลรันไทม์ (gitignored) |
| `pretrained/` | น้ำหนักโมเดล pretrained (gitignored โหลดด้วย `scripts/download_pretrained.py`) |

## Conventions

- แบ่งโมดูลตามฟีเจอร์ แต่ละฟีเจอร์มี `router.py`, `service.py`, `schemas.py`, `models.py`
- import ทางเดียว: `router` → `service` → db/storage ห้าม import ย้อนกลับ
- `training/` ห้ามรู้จัก HTTP เพื่อให้ worker เรียกใช้ได้ตรงๆ
- ไฟล์ไม่เกินประมาณ 400 บรรทัด
- ข้อความแปลอยู่ใน `frontend/src/lib/i18n/` เท่านั้น backend ส่ง error เป็นรหัส (เช่น `dataset.csv_invalid`)
- ตั้งชื่อ: Python `snake_case`, component Svelte `PascalCase.svelte`, โฟลเดอร์ route `kebab-case`

## การเทรนโมเดล (`backend/src/mltp/training/`)

1. `POST /api/runs` ตรวจคำขอ (โมเดล พารามิเตอร์ และคอลัมน์) แล้วสร้าง run ใน experiment ของ dataset และ target นั้น พร้อมต่อคิวงาน `train_model`
2. worker รับงาน เขียน `spec.json` ลง `data/runs/<id>/` แล้วเปิด process แยก (`python -m mltp.training.child`) ให้เทรน
3. process นั้นอ่านตารางจาก Parquet ด้วย DuckDB (สุ่มแบบ stratified ถ้าเกินงบ RAM) สร้าง sklearn `Pipeline` (เติมค่าว่าง, scale, one-hot, แยกวันที่) เทรน วัดผล และบันทึก `model.joblib`
4. worker อ่านผลจาก `result.json` เก็บ metrics กับ report ใน SQLite และเก็บ SHA-256 ของไฟล์โมเดล ส่วนการยกเลิกคือการ kill process เทรนจริง

ไฟล์โมเดลเป็น pickle จึงโหลดได้เมื่อ SHA-256 ตรงกับที่บันทึกตอนเทรนเท่านั้น (`bundle.load_bundle`)

## ใช้งานโมเดล (`backend/src/mltp/serving/`)

โมเดลมีเลขเดียวกับ run (`/api/models/{run_id}`) และเปิดได้เมื่อ run สำเร็จและไฟล์ตรงกับ SHA-256 เท่านั้น

| Endpoint | หน้าที่ |
| --- | --- |
| `GET /api/models/{id}` | คอลัมน์ที่โมเดลต้องการ (ชื่อ, ชนิด), กลุ่มที่ทำนายได้, ขนาด, SHA-256 |
| `POST /api/models/{id}/predict` | ทำนายแถวที่ส่งมาเป็น JSON (`{"rows": [{...}], "probabilities": false}`) ครั้งละไม่เกิน `MLTP_PREDICT_JSON_MAX_ROWS` แถว |
| `POST /api/models/{id}/predict-batch` | ต่องาน `batch_predict` ให้ทั้ง dataset version ผลเป็น CSV หรือ Parquet |
| `GET /api/predictions/{job_id}/download` | ดาวน์โหลดผลของงาน batch ที่เสร็จแล้ว |
| `GET /api/models/{id}/download` | ดาวน์โหลดไฟล์โมเดล (joblib) พร้อมหัว `X-Model-SHA256` |

- batch อ่านและให้คะแนนทีละ `MLTP_PREDICT_CHUNK_ROWS` แถว เขียนเป็นไฟล์ Parquet ย่อยแล้วรวมตอนท้าย จึงใช้ RAM ประมาณหนึ่งก้อนไม่ว่าตารางจะใหญ่แค่ไหน
- ผลลัพธ์คงคอลัมน์เดิมทุกคอลัมน์และลำดับแถวเดิม แล้วเพิ่ม `prediction` (กับ `probability_<กลุ่ม>` ถ้าขอ) ถ้าชื่อซ้ำจะเติม `_2`
- ไฟล์ที่ผู้ใช้อัปโหลดเป็น CSV เท่านั้น ระบบไม่เคย unpickle ไฟล์ที่ผู้ใช้ส่งมา
- ถ้าคอลัมน์ไม่ครบจะได้ `training.missing_columns` พร้อมรายชื่อ ก่อนที่งานจะถูกต่อคิว
- `GET /api/runs` กรองด้วย `status`, `model` และเรียงด้วย `sort` (`created`, `model` หรือชื่อ metric) กับ `desc`

## Connectors (`backend/src/mltp/connectors/`)

ดึงข้อมูลจากภายนอกมาเป็น dataset version ใหม่ (Parquet) โดยใช้ job `fetch_connector` ครั้งแรกสร้าง dataset ครั้งต่อไป (refresh) เพิ่ม version ใหม่และคง version เดิมไว้

| ชนิด | อ่านจาก | ข้อควรรู้ |
| --- | --- | --- |
| `database` | SQLite, PostgreSQL, MySQL, SQL Server ผ่าน SQLAlchemy | รันได้เฉพาะ `SELECT` เดียว ตรวจก่อนบันทึกและก่อนรันทุกครั้ง SQLite เปิดแบบอ่านอย่างเดียว PostgreSQL/MySQL ตั้ง session เป็น read only SQL Server ควรใช้บัญชีที่มีสิทธิ์อ่านอย่างเดียว ไดรเวอร์ติดตั้งเพิ่มด้วย `pip install ".[postgresql]"` (หรือ `mysql`, `mssql`) |
| `rest_api` | JSON ผ่าน HTTP(S) | แบ่งหน้าแบบเลขหน้า, offset หรือ cursor จำกัดจำนวนหน้า ปฏิเสธที่อยู่ที่ฝังรหัสผ่าน JSON ซ้อนถูกแปลงเป็นคอลัมน์ `a.b` และ list เป็นข้อความ JSON |
| `server_files` | CSV, TSV, Parquet, Excel (.xlsx), JSON (.json, .jsonl) | อ่านได้เฉพาะโฟลเดอร์ใน `MLTP_FILES_DIRS` path ถูก resolve (ตาม `..` และ link) แล้วเทียบกับโฟลเดอร์ก่อนใช้ |

- ข้อมูลถูกอ่านและเขียนเป็นก้อน (`MLTP_CONNECTOR_CHUNK_ROWS`) แล้วรวมเป็นไฟล์เดียว จึงใช้ RAM ประมาณหนึ่งก้อน
- รหัสผ่าน, header และ query parameter ที่เป็นความลับเก็บเข้ารหัส (Fernet) ใน `connectors.secret` ไม่ปรากฏใน response, log หรือ error ทุกข้อความที่มาจากภายนอกผ่าน `redact` ก่อนบันทึก
- REST connector เรียก URL ใดก็ได้ที่เป็น http(s) จากเซิร์ฟเวอร์ เหมาะกับทีมที่ไว้ใจกัน ถ้าเปิดให้คนนอกใช้ควรกั้นด้วยไฟร์วอลล์ขาออก

## Login และสถานะระบบ (`backend/src/mltp/auth/`, `mltp/system/`)

- บัญชีแรกสร้างผ่านหน้าเว็บ (`POST /api/auth/setup`) ครั้งเดียว เป็น admin และได้โปรเจค `Default` เฉพาะ admin เพิ่มบัญชี เปลี่ยน role และปิดหรือเปิดใช้งานบัญชีได้ (`POST /api/users`, `PATCH /api/users/{id}`) ระบบไม่ยอมให้เหลือ admin ที่ใช้งานได้ 0 คน (409 `users.last_admin`) บัญชีที่ถูกปิดล็อกอินไม่ได้และ session เดิมหมดทันที
- สิทธิ์ (`backend/src/mltp/access/`): ข้อมูลอยู่ในโปรเจค (`datasets`, `connectors`, `jobs` เก็บ `project_id` ส่วน experiment, run และโมเดลได้โปรเจคตาม dataset) การตัดสินอยู่ที่ `policy.decide(global_role, project_role, action)` ตัวเดียวซึ่งไม่มี I/O action มี `read`, `edit`, `manage` และ role ในโปรเจคมี `viewer` < `editor` < `owner` admin ผ่านทุกอย่าง ทุก router เรียก `Guard` (หา `project_id` ด้วย query เดียวแล้วถาม `decide`) คนนอกโปรเจคได้ 404 รหัสเดียวกับ id ที่ไม่มีอยู่ ส่วนสมาชิกที่ role ไม่พอได้ 403 `auth.forbidden` role อ่านจากฐานข้อมูลทุก request จึงมีผลทันที รายการ (`list`) กรองด้วย `Principal.visible(project_id)` ทุกโปรเจคมี owner อย่างน้อยหนึ่งคนเสมอ (409 `project.last_owner`) และลบโปรเจคได้เมื่อว่างเท่านั้น (409 `project.not_empty`) ถ้า `MLTP_AUTH_ENABLED=false` ทุก request ถือเป็น admin
- รหัสผ่านเก็บเป็น Argon2 session token สุ่มยาว 32 byte เก็บใน cookie `mltp_session` (`HttpOnly`, `SameSite=Lax`, `Secure` เมื่อเข้าทาง HTTPS) ฐานข้อมูลเก็บเฉพาะ SHA-256 ของ token
- middleware ปฏิเสธทุก `/api/*` ที่ไม่มี session ด้วย 401 `auth.required` ยกเว้น `/api/health`, `/api/auth/status|setup|login|logout`
- ใส่รหัสผ่านผิดเกินกำหนดจะถูกล็อกทั้งชื่อผู้ใช้และ IP (429 พร้อม `Retry-After`) การเปลี่ยนรหัสผ่านทำให้ทุก session ของบัญชีนั้นสิ้นสุด
- ชื่อผู้ใช้ถูกบันทึกใน `created_by` ของ job, dataset, experiment และ run (job ที่ถูกต่อคิวโดย job อื่นใช้ชื่อเดียวกัน)
- ไม่ได้ตั้ง IP จาก `X-Forwarded-For` เพราะปลอมได้ ถ้าอยู่หลัง proxy การจำกัดต่อ IP จะนับ IP ของ proxy
- `GET /api/system/stats` ให้ CPU, RAM, GPU (ผ่าน `nvidia-smi`), ดิสก์, ขนาดสิ่งที่เครื่องมือเก็บ และคิวงาน สำหรับหน้า System

## ความปลอดภัย

- SQL ใช้ parameter เสมอ
- ห้าม unpickle ไฟล์จากผู้ใช้ โหลดเฉพาะโมเดลที่ระบบสร้างและ hash ตรง
- credential เข้ารหัสด้วย key จาก env และห้ามขึ้น log
- file connector อ่านได้เฉพาะโฟลเดอร์ที่กำหนดไว้

## เครื่องมือตรวจคุณภาพ

ruff, mypy, pytest สำหรับ backend และ eslint, prettier, svelte-check, vitest สำหรับ frontend
ตั้งค่าไว้ใน `.pre-commit-config.yaml` (ติดตั้งด้วย `pip install pre-commit && pre-commit install`)

## งานออกแบบ UI

ใช้ Impeccable (`.kiro/skills/impeccable/`) สร้าง `PRODUCT.md` และ `DESIGN.md` ที่ root
Impeccable ไม่มี hook อัตโนมัติสำหรับ Kiro หลังแก้ไฟล์ UI ให้รัน
`.kiro/skills/impeccable/scripts/impeccable.cmd detect --json --changed` เอง
