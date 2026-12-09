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
