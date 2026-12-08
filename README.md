# ML Training Platform

เครื่องมือ web สำหรับ data science และ ML training กับข้อมูลจำนวนมาก (v1: ข้อมูลตาราง)

> **สถานะ:** กำลัง refactor จากแอป Streamlit เดิมเป็น FastAPI + SvelteKit
> ความคืบหน้าดูที่ `.kiro/specs/ml-platform-web/tasks.md`

## โครงสร้าง

```
backend/           FastAPI, worker, ตรรกะ ML
frontend/          SvelteKit static SPA
config/            ค่าเริ่มต้นโมเดล
deploy/            Dockerfile และ docker compose
docs/              สถาปัตยกรรมและคู่มือ
samples/           ข้อมูลตัวอย่าง
scripts/           สคริปต์ช่วยงาน
legacy/streamlit/  แอป Streamlit เดิม
```

รายละเอียดอยู่ใน [docs/architecture.md](docs/architecture.md)

## รันระบบใหม่

ด้วย Docker (แนะนำ):

```powershell
docker compose -f deploy/docker-compose.yml up --build
# เครื่องที่มี NVIDIA GPU เพิ่ม: -f deploy/docker-compose.gpu.yml
```

แล้วเปิด <http://localhost:8000> ข้อมูลที่ระบบสร้างจะอยู่ใน `data/`

โหมดพัฒนา (ต้องมี Python 3.11 และ Node 22 ขึ้นไป):

```powershell
cd backend; python -m venv .venv; .\.venv\Scripts\pip install -e ".[dev]"   # ครั้งแรกครั้งเดียว
cd ..\frontend; npm install                                                  # ครั้งแรกครั้งเดียว
cd ..; .\scripts\dev.ps1    # เปิด API ที่ :8000 และหน้าเว็บที่ :5173
```

ตรวจคุณภาพ: `cd backend; ruff check . ; mypy src ; pytest` และ `cd frontend; npm run lint; npm run check; npm test`

## ใช้แอป Streamlit เดิม (legacy)

```powershell
pip install -r legacy/streamlit/requirements.txt
streamlit run legacy/streamlit/app.py
```

โมเดล pretrained ไม่ได้อยู่ใน git โหลดมาไว้ที่ `pretrained/` ด้วย

```powershell
python scripts/download_pretrained.py          # ทั้งหมด
python scripts/download_pretrained.py yolo     # เฉพาะ YOLO
python scripts/download_pretrained.py --list   # ดูสถานะ
```

## ความสามารถของแอปเดิม

- ข้อมูลตาราง, ข้อความ, ภาพ, เสียง, สัญญาณ และ object detection (YOLO)
- classification, regression และ recognition ด้วย scikit-learn, XGBoost, LightGBM, CatBoost, TensorFlow, PyTorch
- UI 3 ภาษา: ไทย อังกฤษ จีน
- Docker สำหรับ CPU และ NVIDIA GPU (ดู `legacy/streamlit/Dockerfile`)
