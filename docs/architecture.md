# Architecture

ML Training Platform เป็น web app สำหรับ data science และ ML training กับข้อมูลตารางจำนวนมากและการจัดหมวดหมู่ภาพ (image classification) ส่วนข้อความ เสียง สัญญาณ และ YOLO ยังอยู่ใน `legacy/streamlit/`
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
- **Worker** ดึงงานจากตาราง `jobs` มารัน (ingest, profile, train, predict ทั้งของตารางและของภาพ) แยก process จาก API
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
| `pretrained/` | น้ำหนักโมเดล pretrained (gitignored โหลดด้วย `scripts/download_pretrained.py` โมเดลภาพอยู่ใน `pretrained/torch/`) |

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

หัวข้อนี้อธิบายโมเดลตาราง ส่วนโมเดลภาพดูหัวข้อ "ภาพ" ด้านล่าง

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

## ภาพ (`backend/src/mltp/vision/`)

รองรับการจัดหมวดหมู่ภาพ (image classification) ด้วย PyTorch เท่านั้น ไม่มี object detection (YOLO), Grad-CAM หรือหน้าติดป้ายกำกับ โมดูลนี้ใช้ได้เมื่อติดตั้ง extra `vision` (`torch`, `torchvision`, `pillow`) แต่ import ได้และ catalog แสดงได้แม้ไม่มี torch เพราะ import torch เฉพาะในฟังก์ชัน ถ้าขาดจะได้ `training.library_missing` ตอนต่อคิวหรือรันงาน

| ไฟล์ | หน้าที่ |
| --- | --- |
| `router.py` | `POST /api/datasets/upload-images` (zip), `POST /api/datasets/import-images` (โฟลเดอร์ใน `MLTP_FILES_DIRS`), `GET /api/datasets/{id}/versions/{v}/image` (ภาพย่อ JPEG 256 px หรือไฟล์เดิม), `GET /api/files/folders` |
| `layout.py` | หา label ของแต่ละภาพจาก path (ไม่มี I/O) ตัดโฟลเดอร์ห่อชั้นเดียว นับไฟล์ที่ข้ามตามเหตุผล และตรวจจำนวนกลุ่ม/ภาพขั้นต่ำ |
| `archive.py` | อ่าน zip แบบไม่ไว้ใจ: ไม่ใช้ `extractall` ตั้งชื่อไฟล์ปลายทางเอง นับไบต์ที่เขียนจริงเทียบ `MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES` |
| `images.py` | ตรวจภาพเดียว (ชนิดจากเนื้อไฟล์ ขนาดพิกเซลจาก header ก่อนถอดรหัส) ผลคือภาพที่ใช้ได้หรือ skip ด้วย `corrupt`, `too_large`, `unsupported` |
| `ingest.py` | งาน `ingest_images` คัดลอกภาพที่ผ่านเข้า dataset และเขียน Manifest |
| `profile.py` | สถิติของ Manifest: ภาพต่อกลุ่ม ขนาดกว้าง/สูง ชนิดไฟล์ (ใช้กับงาน `profile_dataset`) |
| `catalog.py` | โมเดลที่เทรนได้ (`mobilenet_v2`, `resnet18`, `resnet50`, `efficientnet_b0`, `custom_cnn`) พารามิเตอร์ และค่าเริ่มต้นจาก `image:` ใน `config/models.yaml` |
| `weights.py` | หาและโหลดน้ำหนัก ImageNet จาก `<MLTP_PRETRAINED_DIR>/torch/<model>.pth` ด้วย `weights_only=True` ไม่โหลดจากอินเทอร์เน็ตตอนรัน |
| `split.py`, `data.py` | แบ่ง train/validation/test แบบ stratified (ไม่ใช้ torch) และ Dataset กับ transform ของ torchvision |
| `spec.py`, `child.py`, `train.py`, `train_job.py` | spec ของการเทรน, process เทรน, วงเทรน และงาน `train_image` |
| `bundle.py` | บันทึกและโหลด `model.pt` |
| `predict.py`, `predict_job.py` | ทำนายภาพเดียว และงาน `batch_predict_images` |
| `runtime.py`, `recovery.py`, `errors.py` | ตรวจว่ามี torch, ล้างงานภาพที่ worker ที่ตายทิ้งค้างไว้, รหัส error ของการนำเข้า |

### Dataset ชนิด image และ Manifest

`datasets.kind` เป็น `table` (ค่าเดิม) หรือ `image` ชุดข้อมูลภาพเก็บเป็นโฟลเดอร์ `data/datasets/<id>/v<n>/images/<ดัชนีกลุ่ม>/<k>.<นามสกุล>` (ภาพที่ไม่มีกลุ่มอยู่ใน `_/`) ชื่อไฟล์เป็นเลขที่ระบบตั้งเอง และ Manifest `data/datasets/<id>/v<n>/data.parquet` มีคอลัมน์ `path` (สัมพันธ์กับ `images/`), `label` (ว่างได้ถ้าเป็น flat), `width`, `height`, `bytes` ภาพถูกคัดลอกจึงไม่พึ่งต้นทางอีก ขั้นตอน prepare ของตารางใช้กับ dataset ภาพไม่ได้ ส่วนจำนวนไฟล์ที่ข้ามตามเหตุผลเก็บเป็น warning `image.skipped.<เหตุผล>:<จำนวน>` ของ version

### ความปลอดภัยตอนนำเข้า

- ไม่ใช้ `zipfile.extractall` ทุกไฟล์เขียนเป็นชื่อที่ระบบตั้ง (`<ดัชนีกลุ่ม>/<k>.<นามสกุล>`) ไม่ใช้ชื่อจาก zip
- ข้ามรายการที่ path เป็น absolute มี drive, `..`, NUL หรือเป็น symlink (นับเป็น `unsafe_path`) ปฏิเสธ zip ที่เข้ารหัสหรือเสีย เกิน `MLTP_IMAGE_MAX_FILES` เกิน `MLTP_IMAGE_MAX_ARCHIVE_BYTES` ตอนรับ (นับระหว่างรับ stream) และเกิน `MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES` ตอนอ่าน (นับจากไบต์ที่อ่านจริง ไม่เชื่อขนาดที่ zip ประกาศ)
- โฟลเดอร์บนเซิร์ฟเวอร์ต้องผ่าน `resolve_folder` (เฉพาะใน `MLTP_FILES_DIRS`) และไม่ตาม symlink
- ชนิดไฟล์ตรวจจากเนื้อไฟล์ (JPEG, PNG, BMP, WEBP) และภาพที่เกิน `MLTP_IMAGE_MAX_PIXELS` ถูกข้ามก่อนถอดรหัสพิกเซล
- ถ้างานล้มหรือยกเลิก ระบบลบภาพและ Manifest ที่เขียนค้างไว้

### การเทรน

`POST /api/runs` กับ dataset ภาพ (task `image_classification`, target คือ `label`) ต่อคิวงาน `train_image` worker เขียน `ImageSpec` (`spec.json`) แล้วเปิด process แยก `python -m mltp.vision.child` ผ่านตัวรันเดียวกับตาราง (ยกเลิกคือ kill process) process นั้นแบ่งข้อมูลแบบ stratified เทรนด้วย AdamW และ mixed precision บน GPU (`mode=head_only` ฝึกเฉพาะชั้นสุดท้ายของโมเดล pretrained, `fine_tune` ฝึกทุกชั้น, `custom_cnn` ฝึกทุกชั้นเสมอ) โหลดภาพด้วย `MLTP_IMAGE_WORKERS` process เลือก device ด้วย `training.gpu.choose_device` (`MLTP_GPU`) และถ้า GPU ล้มก่อน epoch แรกจะเริ่มใหม่บน CPU แล้ววัดผลบนชุดทดสอบด้วย `classification_report` ชุดเดียวกับตาราง จากนั้นบันทึก `model.pt` ถ้าไม่มีน้ำหนัก pretrained ได้ `training.pretrained_missing` และถ้าไม่มี torch ได้ `training.library_missing`

### ไฟล์โมเดล `model.pt`

`data/runs/<id>/model.pt` เป็นไฟล์ที่ `torch.save` จาก dict ธรรมดา: `format` (1), `arch`, `classes`, `img_size`, `mean`, `std`, `num_classes`, `state_dict` ไม่มี object ที่ถูก pickle `load_image_bundle` โหลดได้เมื่อ SHA-256 ตรงกับที่เก็บไว้กับ run แล้วอ่านด้วย `torch.load(weights_only=True)` ตรวจทุกฟิลด์ (arch ต้องอยู่ใน catalog, จำนวนกลุ่มตรงกัน, น้ำหนักเข้ากับสถาปัตยกรรมแบบ strict) ถ้าไม่ตรงได้ `ModelIntegrityError`

### การใช้งานโมเดลภาพ (`serving/`)

โมเดลภาพใช้เลข run เดียวกับตาราง และ `serving.predict` เลือกตัวโหลดตาม task ของ run (`GET /api/models/{id}` ส่ง `kind` กับ `img_size`) ถ้าชนิดโมเดลไม่ตรงกับ dataset ได้ 409 `training.model_not_for_dataset`

| Endpoint | หน้าที่ |
| --- | --- |
| `POST /api/models/{id}/predict-image` | ภาพเดียวเป็น raw body (ไม่เกิน `MLTP_PREDICT_IMAGE_MAX_BYTES`) ได้ top-k (`top_k` ค่าเริ่มต้น 3) รันบน CPU สิทธิ์ read (viewer ใช้ได้) |
| `POST /api/models/{id}/predict-batch` | กับ dataset ภาพ ต่องาน `batch_predict_images` สิทธิ์ edit |
| `GET /api/predictions/{job_id}/download` | ผลของงาน batch เป็น CSV หรือ Parquet |

`batch_predict_images` อ่าน Manifest ทีละ `MLTP_PREDICT_IMAGE_CHUNK_ROWS` ภาพ ให้คะแนนเป็น torch batch เดียวและเขียนไฟล์ Parquet ย่อย แล้วรวมตอนท้าย ผลมีคอลัมน์ `path`, `label` (ถ้ามี), `prediction`, `probability`, `probability_<กลุ่ม>` และ `error` ภาพที่อ่านไม่ได้ได้ `error=image.unreadable` โดยงานไม่ล้ม

### ประเภทงาน

| ประเภท | ทำอะไร |
| --- | --- |
| `ingest_images` | นำเข้าภาพจาก zip หรือโฟลเดอร์เป็น dataset version แล้วต่อคิว `profile_dataset` |
| `train_image` | เทรนโมเดลภาพของ run หนึ่งใน process แยก |
| `batch_predict_images` | ทำนายทั้ง dataset version ภาพ |

เมื่อ worker เริ่มใหม่ `vision.recovery` ล้างงานภาพที่ worker เดิมทิ้งไว้ครึ่งทาง (ภาพและ Manifest ที่เขียนค้าง run ที่ยังเป็น queued/running กลายเป็น failed)

### Docker

`deploy/Dockerfile` ติดตั้ง `torch` และ `torchvision` จาก `TORCH_INDEX` (ค่าเริ่มต้นเป็น build CPU) ก่อนคัดลอกซอร์ส แล้วติดตั้ง `.[vision]` ตั้ง `WITH_VISION=false` เพื่อข้ามทั้งหมด `docker-compose.gpu.yml` เปลี่ยน `TORCH_INDEX` เป็น CUDA (ค่าเริ่มต้น cu126) `pretrained/` ของเครื่องเมานต์เข้า `/app/pretrained` แบบอ่านอย่างเดียวและ `MLTP_PRETRAINED_DIR` ชี้ที่นั่น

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
- ห้าม unpickle ไฟล์จากผู้ใช้ โหลดเฉพาะโมเดลที่ระบบสร้างและ hash ตรง (โมเดลภาพไม่ใช้ pickle เลย อ่านด้วย `torch.load(weights_only=True)`)
- zip ภาพถูกอ่านแบบไม่ไว้ใจ (ดูหัวข้อ "ความปลอดภัยตอนนำเข้า")
- credential เข้ารหัสด้วย key จาก env และห้ามขึ้น log
- file connector อ่านได้เฉพาะโฟลเดอร์ที่กำหนดไว้

## เครื่องมือตรวจคุณภาพ

ruff, mypy, pytest สำหรับ backend และ eslint, prettier, svelte-check, vitest สำหรับ frontend
ตั้งค่าไว้ใน `.pre-commit-config.yaml` (ติดตั้งด้วย `pip install pre-commit && pre-commit install`)

## งานออกแบบ UI

ใช้ Impeccable (`.kiro/skills/impeccable/`) สร้าง `PRODUCT.md` และ `DESIGN.md` ที่ root
Impeccable ไม่มี hook อัตโนมัติสำหรับ Kiro หลังแก้ไฟล์ UI ให้รัน
`.kiro/skills/impeccable/scripts/impeccable.cmd detect --json --changed` เอง
