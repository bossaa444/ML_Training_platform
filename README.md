# ML Training Platform

เครื่องมือ web สำหรับ data science และ ML training กับข้อมูลจำนวนมาก (v1: ข้อมูลตาราง)

> **สถานะ:** กำลัง refactor จากแอป Streamlit เดิมเป็น FastAPI + SvelteKit
> ความคืบหน้าดูที่ `.kiro/specs/ml-platform-web/tasks.md`

## โครงสร้าง

```
backend/           FastAPI, worker, ตรรกะ ML          (ยังไม่สร้าง: Task 2)
frontend/          SvelteKit static SPA               (ยังไม่สร้าง: Task 2)
config/            ค่าเริ่มต้นโมเดล
deploy/            Docker (ยังไม่สร้าง: Task 2)
docs/              สถาปัตยกรรมและคู่มือ
samples/           ข้อมูลตัวอย่าง
scripts/           สคริปต์ช่วยงาน
legacy/streamlit/  แอป Streamlit เดิม
```

รายละเอียดอยู่ใน [docs/architecture.md](docs/architecture.md)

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
