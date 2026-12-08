# Design: ML Training Platform (Web App, v1 Tabular)

## Overview

แยกเป็น 3 ส่วนที่รันใน Docker image เดียว: FastAPI (API + เสิร์ฟไฟล์ static ของ frontend), worker process ที่ดึงงานจากคิว
และ SvelteKit ที่ build เป็น static SPA ข้อมูลใหญ่เก็บเป็น Parquet และ query ด้วย DuckDB ส่วน metadata และคิวงานเก็บใน SQLite

## Stack

| ส่วน | เลือก | เหตุผล |
|---|---|---|
| Frontend | SvelteKit (Svelte 5) + TypeScript, `adapter-static` โหมด SPA (`ssr=false`) | bundle เล็ก มี routing ตามโฟลเดอร์ ไม่ต้องรัน Node บน server |
| กราฟ / ตาราง | ECharts, ตารางแบบ virtual scroll | รับข้อมูลหลายแสนจุดได้ |
| i18n | JSON `th.json`, `en.json`, `zh.json` | แก้ข้อความโดยไม่แตะโค้ด |
| Backend | FastAPI + Pydantic v2 + pydantic-settings | ใช้ไลบรารี ML ของ Python ต่อได้ |
| Data engine | DuckDB + Parquet (+ Polars) | query ไฟล์ใหญ่กว่า RAM ได้ ตั้ง `memory_limit` และ `temp_directory` |
| Metadata | SQLite (WAL) + SQLAlchemy 2 + Alembic | ไม่ต้องติดตั้งเพิ่ม ย้ายไป PostgreSQL ได้ภายหลัง |
| Jobs | worker แยก process + ตารางคิวใน SQLite + SSE | ไม่ต้องใช้ Redis |
| ML | scikit-learn, XGBoost, LightGBM, CatBoost | ตรวจ GPU อัตโนมัติ ใช้ sklearn MLP แทน Keras |
| Deploy | Docker multi-stage + docker compose, override สำหรับ GPU | ติดตั้งคำสั่งเดียว |

## Architecture

```mermaid
flowchart LR
    U[Browser SvelteKit SPA] -->|REST + SSE| API[FastAPI]
    API --> META[(SQLite metadata, jobs)]
    API --> DUCK[DuckDB query/profile/preview]
    DUCK --> PQ[(Parquet datasets)]
    W[Worker process] -->|poll jobs| META
    W --> PQ
    W --> ART[(Model artifacts joblib + hash)]
    SRC1[CSV upload] --> API
    SRC2[DB / REST API / server files] --> W
```

## กลยุทธ์ข้อมูลใหญ่
1. อัปโหลดแบบ streaming เขียนลงดิสก์เป็นท่อนและจำกัดขนาดสูงสุด
2. แปลง CSV เป็น Parquet ครั้งเดียวในงานเบื้องหลัง
3. preview และ profile ด้วย DuckDB SQL ที่ใช้ parameter เสมอ
4. การเตรียมข้อมูลเป็น recipe (JSON) แปลงเป็น SQL แบบ lazy แล้วบันทึกเป็น dataset version ใหม่
5. ถ้าข้อมูลเกินงบ RAM สุ่มตัวอย่างแบบ stratified ก่อนเทรน และบันทึกใน run (external memory ไว้รอบหน้า)

## โครงสร้างโปรเจค

```
ML_Training_platform/
├── backend/
│   ├── pyproject.toml          # deps, ruff, mypy, pytest
│   ├── alembic.ini
│   ├── migrations/
│   ├── src/mltp/
│   │   ├── main.py  settings.py
│   │   ├── core/               # db, logging, errors, security
│   │   ├── jobs/               # queue, worker, events (SSE)
│   │   ├── datasets/           # ingest, profile, recipes, storage
│   │   ├── connectors/         # database, rest_api, server_files
│   │   ├── training/           # registry, pipelines, gpu, sampling, evaluation
│   │   ├── experiments/        # runs, compare, predict
│   │   ├── auth/
│   │   └── system/
│   └── tests/{unit,integration,fixtures}/
├── frontend/
│   ├── package.json  svelte.config.js  vite.config.ts  tsconfig.json
│   ├── src/routes/             # datasets/ experiments/ connectors/ jobs/ system/
│   ├── src/lib/{api,components,i18n,stores}/
│   ├── src/styles/tokens.css
│   └── tests/
├── config/models.yaml
├── deploy/{Dockerfile,docker-compose.yml,docker-compose.gpu.yml,.env.example}
├── docs/                       # architecture.md, guides/
├── samples/{tabular,text,images,audio,signal}/
├── scripts/                    # dev.ps1, dev.sh, download_pretrained.py
├── legacy/streamlit/           # แอปเดิม เก็บไว้อ้างอิงสำหรับโมดูลรอบหน้า
├── data/                       # gitignored runtime
├── pretrained/                 # gitignored
├── PRODUCT.md  DESIGN.md       # จาก /impeccable
├── .editorconfig  .pre-commit-config.yaml  .gitignore  .dockerignore
└── README.md
```

## Conventions
- แบ่งตามฟีเจอร์ แต่ละฟีเจอร์มี `router.py`, `service.py`, `schemas.py`, `models.py`
- import ทางเดียว: router → service → db/storage และ `training/` ห้ามรู้จัก HTTP
- ไม่เกินประมาณ 400 บรรทัดต่อไฟล์
- ข้อความแปลอยู่ใน `frontend/src/lib/i18n/` เท่านั้น backend ส่ง error เป็นรหัส
- ตั้งชื่อ: Python `snake_case`, component Svelte `PascalCase.svelte`, โฟลเดอร์ route `kebab-case`

## Data model (ระดับแนวคิด)
- `jobs`: id, type, status (queued/running/succeeded/failed/cancelled), progress, log, error, result, user, timestamps
- `datasets`, `dataset_versions`: ชื่อ, แหล่งที่มา, path ของ Parquet, schema, จำนวนแถว, ขนาด, recipe ที่สร้าง version นี้, version แม่
- `connections`: ชนิด, config ที่เข้ารหัสแล้ว
- `experiments`, `runs`: dataset version, โมเดล, params, seed, metrics, ใช้ตัวอย่างหรือไม่, path ของ artifact, hash, ผู้รัน
- `users`, `sessions` (Task 12)

## Error handling
backend ส่ง `{ "code": "dataset.csv_invalid", "params": {...} }` ให้ frontend แปลตามภาษา ห้ามส่งข้อความภาษาใดภาษาหนึ่งใน API

## Security
- SQL ใช้ parameter เสมอ ชื่อคอลัมน์ตรวจกับ schema ที่รู้จักก่อนใช้
- credential เข้ารหัสด้วย key จาก env ห้ามขึ้น log หรือ response
- ห้าม unpickle ไฟล์จากผู้ใช้ โหลดเฉพาะโมเดลที่ระบบสร้างและ hash ตรง
- file connector อ่านได้เฉพาะโฟลเดอร์ allowlist และ resolve path ก่อนเทียบ
- อัปโหลดตรวจนามสกุลและเนื้อหา จำกัดขนาด

## Testing
- Backend: pytest (unit, integration), ข้อมูลทดสอบ generate เองใน `tests/fixtures`
- Frontend: vitest สำหรับ component, e2e ตั้งแต่อัปโหลดถึงเห็นผลลัพธ์
- คุณภาพ: ruff, mypy, eslint, prettier, svelte-check รันผ่าน pre-commit

## UI design process
หน้าแบบ Operate: datasets, explorer, recipes, training setup, run monitor, results, compare, connectors, jobs, system
เริ่มด้วย `/impeccable init` (PRODUCT.md) ใช้ `/impeccable shape` ก่อนทำแต่ละหน้า อ่าน `reference/craft-floor.md` ก่อนแก้ไฟล์ UI
และจบด้วย critique, audit, polish Impeccable ไม่มี hook อัตโนมัติสำหรับ Kiro จึงต้องรัน `impeccable detect --json --changed` เองหลังแก้ UI
