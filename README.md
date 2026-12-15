# ML Training Platform

เครื่องมือ web สำหรับ data science และ ML training กับข้อมูลตารางจำนวนมาก ใช้ได้ 4-5 คนพร้อมกันบนเซิร์ฟเวอร์ธรรมดา

- นำเข้าข้อมูลจากไฟล์ CSV, ฐานข้อมูล (SQLite, PostgreSQL, MySQL, SQL Server), REST API หรือไฟล์บนเซิร์ฟเวอร์ (CSV, Parquet, Excel, JSON)
- สำรวจข้อมูล หลายล้านแถว เรียง กรอง ดูสรุปคอลัมน์ และเตรียมข้อมูลด้วยขั้นตอนที่ย้อนกลับได้ (สร้าง version ใหม่ ไม่ทับของเดิม)
- เทรน 17 โมเดล (scikit-learn, XGBoost, LightGBM, CatBoost, MLP) พร้อมใช้ GPU NVIDIA เมื่อมี ดูผลลัพธ์ เทียบหลายครั้ง
- ทำนายทั้งตารางเป็นงานเบื้องหลังหรือผ่าน API ดาวน์โหลดโมเดลได้
- UI ไทย อังกฤษ จีน ธีมสว่างและมืด

> v1 รองรับข้อมูลตารางเท่านั้น ข้อความ ภาพ เสียง สัญญาณ และ YOLO ยังอยู่ในแอป Streamlit เดิมที่ `legacy/streamlit/`
> สถานะงานและสิ่งที่ยังไม่ได้ตรวจดูที่ `.kiro/specs/ml-platform-web/tasks.md`

## ติดตั้งด้วย Docker

```powershell
docker compose -f deploy/docker-compose.yml up --build -d
# เครื่องที่มี NVIDIA GPU เพิ่ม: -f deploy/docker-compose.gpu.yml
```

เปิด <http://localhost:8000> ครั้งแรกจะให้สร้างบัญชีแรก บัญชีแรกเป็น admin และมีโปรเจค "Default" ให้ admin เพิ่มบัญชีอื่น เปลี่ยน role (admin หรือ member) และปิดหรือเปิดใช้งานบัญชีได้ที่หน้า "ระบบ" ส่วนข้อมูลทั้งหมด (dataset, connector, experiment, โมเดล, งาน) อยู่ในโปรเจค แต่ละโปรเจคมีสมาชิกพร้อม role: viewer ดูผลและทำนายทีละแถวได้, editor อัปโหลด เทรน ลบได้, owner จัดการสมาชิก เปลี่ยนชื่อ และลบโปรเจคได้ (ลบได้เมื่อโปรเจคว่าง) คนนอกโปรเจคจะไม่เห็นข้อมูลของโปรเจคนั้นเลย เมื่ออัปเกรดจากเวอร์ชันก่อน ข้อมูลเดิมย้ายเข้า "Default" และทุกบัญชีเดิมเป็น admin (ควรสำรองฐานข้อมูลก่อนอัปเกรดด้วย `python -m mltp.housekeeping.backup`)

มี 2 บริการ: `app` (เว็บและ API) กับ `worker` (งานเบื้องหลัง: นำเข้า เทรน ทำนาย) ใช้โฟลเดอร์ `data/` ร่วมกัน ต้องมี worker เพียงตัวเดียว

> ทดสอบ `docker compose build` และรัน app กับ worker จริงแล้วบน Docker Desktop (Windows): health ผ่าน, ไม่ล็อกอินได้ 401, สร้างผู้ดูแล, อัปโหลด CSV แล้ว worker นำเข้าจนพร้อมใช้ ยังไม่ได้ทดสอบไฟล์ `docker-compose.gpu.yml` (ไม่มี GPU ให้ทดสอบ)

### ใช้หลัง HTTPS

ใส่เว็บไว้หลัง reverse proxy ที่ทำ HTTPS (nginx, Caddy, Traefik) แล้วให้ proxy ส่ง `X-Forwarded-Proto: https` ระบบจะใส่ `Secure` ให้ cookie เอง อย่าเปิดพอร์ต 8000 ตรงสู่อินเทอร์เน็ต

### อัปเกรด

```powershell
git pull
docker compose -f deploy/docker-compose.yml up --build -d
```

ฐานข้อมูลถูกปรับ schema เองตอนเริ่มระบบ สำรองข้อมูลก่อนอัปเกรดทุกครั้ง

## สำรองข้อมูล

ทุกอย่างอยู่ใน `data/`:

| ที่ | คืออะไร |
| --- | --- |
| `metadata.db` | บัญชี งาน dataset experiment run connector (SQLite) |
| `datasets/` | ข้อมูลที่นำเข้าแล้ว (Parquet) |
| `runs/` | โมเดลที่เทรนแล้ว |
| `predictions/` | ผลการทำนายทั้งตาราง |
| `secret.key` | กุญแจที่เข้ารหัสรหัสผ่านของ connector (ถ้าไม่ได้ตั้ง `MLTP_SECRET_KEY`) |

อย่าก๊อปปี้ `metadata.db` ตรงๆ ขณะระบบรันเพราะอาจได้ไฟล์ที่เขียนค้าง ให้ทำสำเนาที่สอดคล้องกันด้วย

```powershell
python -m mltp.housekeeping.backup --keep 14      # ได้ data/backups/metadata-<เวลา>.db เก็บ 14 ชุดล่าสุด
# ใน Docker:  docker compose -f deploy/docker-compose.yml exec app python -m mltp.housekeeping.backup
```

จากนั้นสำรองโฟลเดอร์ `data/` (ยกเว้น `tmp/` และ `uploads/`) เช่นด้วย cron หรือ Task Scheduler และเก็บ `secret.key` หรือ `MLTP_SECRET_KEY` แยกไว้ที่ปลอดภัย ถ้ากุญแจหาย connector ที่เก็บรหัสผ่านไว้จะอ่านรหัสไม่ได้ (ต้องสร้างใหม่) แต่ข้อมูลอื่นไม่เสีย

กู้คืน: หยุดระบบ คืน `data/` และคัดลอกไฟล์สำรองไปเป็น `data/metadata.db` แล้วเริ่มระบบ

## ลบของเก่า

ปุ่มลบมีที่หน้าชุดข้อมูล (ลบทุก version การทดลอง และโมเดลที่เกี่ยวข้อง) หน้าการทดลอง และหน้าการเทรน การลบทำไม่ได้ขณะมีงานที่ใช้อยู่ หน้า "ระบบ" แสดงพื้นที่ดิสก์ที่แต่ละส่วนใช้

## ตั้งค่า

ค่าเริ่มต้นของโมเดลอยู่ใน `config/models.yaml` ส่วนค่าของเซิร์ฟเวอร์ตั้งด้วยตัวแปรแวดล้อม (ขึ้นต้นด้วย `MLTP_`)

| ตัวแปร | ค่าเริ่มต้น | ความหมาย |
| --- | --- | --- |
| `MLTP_DATA_DIR` | `data/` | ที่เก็บข้อมูลทั้งหมด |
| `MLTP_LOG_LEVEL` / `MLTP_LOG_FORMAT` | `INFO` / `text` | `json` ให้ log หนึ่งบรรทัดต่อหนึ่ง JSON (Docker ตั้งเป็น `json`) |
| `MLTP_MAX_CONCURRENT_JOBS` | 1 | จำนวนงานเบื้องหลังที่รันพร้อมกัน |
| `MLTP_MAX_UPLOAD_BYTES` | 20 GB | ไฟล์ CSV ที่อัปโหลดได้ใหญ่สุด |
| `MLTP_DUCKDB_MEMORY_LIMIT` | `2GB` | RAM ที่ DuckDB ใช้ได้ เกินจากนี้จะพักลงดิสก์ |
| `MLTP_TRAIN_MEMORY_BUDGET_MB` | 2048 | RAM ที่การเทรนวางแผนไว้ ตารางที่ใหญ่กว่านี้จะถูกสุ่มแบบ stratified แล้วบอกผู้ใช้ |
| `MLTP_TRAIN_THREADS` | ทุก core | จำนวน thread ที่โมเดลใช้ |
| `MLTP_GPU` | `auto` | `auto` ใช้ GPU NVIDIA เมื่อพบ (XGBoost, CatBoost) ส่วน `off` ใช้ CPU เสมอ |
| `MLTP_CONFIG_DIR` | `config/` | โฟลเดอร์ที่มี `models.yaml` |
| `MLTP_AUTH_ENABLED` | `true` | ต้อง login ทุก endpoint ยกเว้น `/api/health` (ปิดได้เฉพาะเครื่องที่คนอื่นเข้าไม่ถึง) |
| `MLTP_SESSION_HOURS` | 12 | login อยู่ได้นานกี่ชั่วโมง |
| `MLTP_COOKIE_SECURE` | `auto` | `auto` ใส่ `Secure` ให้ cookie เมื่อเข้าทาง HTTPS (หรือหลัง proxy ที่ส่ง `X-Forwarded-Proto: https`) |
| `MLTP_LOGIN_MAX_FAILURES` | 5 | ใส่รหัสผ่านผิดได้กี่ครั้งต่อชื่อผู้ใช้ภายในช่วงเวลา (ต่อ IP นับเป็น 4 เท่า) |
| `MLTP_LOGIN_WINDOW_MINUTES` | 15 | ช่วงเวลาที่นับครั้งที่ผิด และเวลาที่ต้องรอเมื่อถูกล็อก |
| `MLTP_SECRET_KEY` | สร้างเองใน `data/secret.key` | กุญแจ Fernet ที่เข้ารหัสรหัสผ่านและ token ของ connector สร้างด้วย `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `MLTP_FILES_DIRS` | `data/files` | โฟลเดอร์บนเซิร์ฟเวอร์ที่ connector แบบไฟล์อ่านได้ เป็น JSON เช่น `["D:/data","/mnt/share"]` |
| `MLTP_CONNECTOR_CHUNK_ROWS` | 50000 | จำนวนแถวที่ connector ถือใน RAM ตอนดึงข้อมูล |
| `MLTP_CONNECTOR_TIMEOUT_SECONDS` | 30 | เวลารอต่อหนึ่งคำขอของ connector |
| `MLTP_PREDICT_CHUNK_ROWS` | 50000 | จำนวนแถวที่การทำนายทั้งตารางถือใน RAM พร้อมกัน |
| `MLTP_PREDICT_JSON_MAX_ROWS` | 1000 | จำนวนแถวสูงสุดของ `POST /api/models/{id}/predict` |
| `MLTP_PREDICT_IMAGE_CHUNK_ROWS` | 256 | จำนวนภาพที่การทำนายทั้ง dataset ภาพถือใน RAM พร้อมกัน |

การเทรนแต่ละครั้งรันใน process แยก ยกเลิกได้จริง และถ้าโมเดลใช้ RAM เกินก็ล้มเฉพาะงานนั้น

ไดรเวอร์ของฐานข้อมูลที่ไม่ใช่ SQLite ติดตั้งเพิ่มเมื่อใช้: `pip install ".[postgresql]"`, `".[mysql]"` หรือ `".[mssql]"` (ใน Docker ให้เพิ่มใน `deploy/Dockerfile`) connector ฐานข้อมูลทดสอบแล้วกับ SQLite เท่านั้น

## ใช้ API จากโปรแกรมอื่น

เอกสารโต้ตอบได้ที่ `/docs` ตัวอย่างทำนายไม่กี่แถว (ต้องส่ง cookie ของ session ที่ login แล้ว):

```
POST /api/models/{run_id}/predict
{"rows": [{"age": 31, "income": 52000, "region": "north"}], "probabilities": true}
```

คอลัมน์ที่ไม่ครบจะได้ error `training.missing_columns` พร้อมรายชื่อที่ขาด

## ทดสอบโหลด

```powershell
python scripts/load_test.py --base http://127.0.0.1:8000 --rows 5000000 --users 5 --pids <pid ของ API>,<pid ของ worker>
```

สร้างตาราง 5 ล้านแถว อัปโหลด แล้วให้ผู้ใช้ 5 คนเปิดหน้า เรียง กรอง ขณะเทรนและทำนายทั้งตาราง พิมพ์เวลาตอบและ RAM สูงสุด

## โครงสร้างโปรเจกต์

```
backend/           FastAPI, worker, ตรรกะ ML
frontend/          SvelteKit static SPA
config/            ค่าเริ่มต้นโมเดล
deploy/            Dockerfile และ docker compose
docs/              สถาปัตยกรรม (docs/architecture.md)
scripts/           สคริปต์ช่วยงาน
legacy/streamlit/  แอป Streamlit เดิม
```

## พัฒนา

ต้องมี Python 3.11 และ Node 22 ขึ้นไป

```powershell
cd backend; python -m venv .venv; .\.venv\Scripts\pip install -e ".[dev]"   # ครั้งแรกครั้งเดียว
cd ..\frontend; npm install                                                  # ครั้งแรกครั้งเดียว
cd ..; .\scripts\dev.ps1    # เปิด API ที่ :8000 และหน้าเว็บที่ :5173
```

ตรวจคุณภาพ: `cd backend; ruff check . ; mypy src ; pytest` และ `cd frontend; npm run lint; npm run check; npm test`
ตอนพัฒนา ถ้าไม่อยากสร้างบัญชี ตั้ง `MLTP_AUTH_ENABLED=false`

## แอป Streamlit เดิม (legacy)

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
