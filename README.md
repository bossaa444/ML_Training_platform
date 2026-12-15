# ML Training Platform

เครื่องมือ web สำหรับ data science และ ML training กับข้อมูลตารางจำนวนมาก ใช้ได้ 4-5 คนพร้อมกันบนเซิร์ฟเวอร์ธรรมดา

- นำเข้าข้อมูลจากไฟล์ CSV, ฐานข้อมูล (SQLite, PostgreSQL, MySQL, SQL Server), REST API หรือไฟล์บนเซิร์ฟเวอร์ (CSV, Parquet, Excel, JSON)
- สำรวจข้อมูล หลายล้านแถว เรียง กรอง ดูสรุปคอลัมน์ และเตรียมข้อมูลด้วยขั้นตอนที่ย้อนกลับได้ (สร้าง version ใหม่ ไม่ทับของเดิม)
- เทรน 17 โมเดล (scikit-learn, XGBoost, LightGBM, CatBoost, MLP) พร้อมใช้ GPU NVIDIA เมื่อมี ดูผลลัพธ์ เทียบหลายครั้ง
- ทำนายทั้งตารางเป็นงานเบื้องหลังหรือผ่าน API ดาวน์โหลดโมเดลได้
- เทรนโมเดลจัดหมวดหมู่ภาพ (PyTorch: MobileNetV2, ResNet18, ResNet50, EfficientNet-B0 และ CNN เล็ก) จากไฟล์ zip หรือโฟลเดอร์บนเซิร์ฟเวอร์ ดูหัวข้อ "ภาพ (image classification)"
- UI ไทย อังกฤษ จีน ธีมสว่างและมืด

> รองรับข้อมูลตารางและภาพ (จัดหมวดหมู่ภาพ image classification เท่านั้น) ข้อความ เสียง สัญญาณ และ YOLO ยังอยู่ในแอป Streamlit เดิมที่ `legacy/streamlit/`
> สถานะงานและสิ่งที่ยังไม่ได้ตรวจดูที่ `.kiro/specs/ml-platform-web/tasks.md`

## ติดตั้งด้วย Docker

```powershell
docker compose -f deploy/docker-compose.yml up --build -d
# เครื่องที่มี NVIDIA GPU เพิ่ม: -f deploy/docker-compose.gpu.yml
```

เปิด <http://localhost:8000> ครั้งแรกจะให้สร้างบัญชีแรก บัญชีแรกเป็น admin และมีโปรเจค "Default" ให้ admin เพิ่มบัญชีอื่น เปลี่ยน role (admin หรือ member) และปิดหรือเปิดใช้งานบัญชีได้ที่หน้า "ระบบ" ส่วนข้อมูลทั้งหมด (dataset, connector, experiment, โมเดล, งาน) อยู่ในโปรเจค แต่ละโปรเจคมีสมาชิกพร้อม role: viewer ดูผลและทำนายทีละแถวได้, editor อัปโหลด เทรน ลบได้, owner จัดการสมาชิก เปลี่ยนชื่อ และลบโปรเจคได้ (ลบได้เมื่อโปรเจคว่าง) คนนอกโปรเจคจะไม่เห็นข้อมูลของโปรเจคนั้นเลย เมื่ออัปเกรดจากเวอร์ชันก่อน ข้อมูลเดิมย้ายเข้า "Default" และทุกบัญชีเดิมเป็น admin (ควรสำรองฐานข้อมูลก่อนอัปเกรดด้วย `python -m mltp.housekeeping.backup`)

มี 2 บริการ: `app` (เว็บและ API) กับ `worker` (งานเบื้องหลัง: นำเข้า เทรน ทำนาย) ใช้โฟลเดอร์ `data/` ร่วมกัน ต้องมี worker เพียงตัวเดียว

image ของ Docker ติดตั้ง PyTorch ให้ด้วย (รุ่น CPU เป็นค่าเริ่มต้น) เพื่อเทรนและทำนายภาพ ถ้าใช้เฉพาะข้อมูลตารางและอยากได้ image ที่เล็กกว่ามาก ให้ build ด้วย `WITH_VISION=false` ดูรายละเอียดในหัวข้อ "ภาพ (image classification)"

> ทดสอบ `docker compose build` และรัน app กับ worker จริงแล้วบน Docker Desktop (Windows): health ผ่าน, ไม่ล็อกอินได้ 401, สร้างผู้ดูแล, อัปโหลด CSV แล้ว worker นำเข้าจนพร้อมใช้ ยังไม่ได้ทดสอบไฟล์ `docker-compose.gpu.yml` (ไม่มี GPU ให้ทดสอบ)

### ใช้หลัง HTTPS

ใส่เว็บไว้หลัง reverse proxy ที่ทำ HTTPS (nginx, Caddy, Traefik) แล้วให้ proxy ส่ง `X-Forwarded-Proto: https` ระบบจะใส่ `Secure` ให้ cookie เอง อย่าเปิดพอร์ต 8000 ตรงสู่อินเทอร์เน็ต

### อัปเกรด

```powershell
git pull
docker compose -f deploy/docker-compose.yml up --build -d
```

ฐานข้อมูลถูกปรับ schema เองตอนเริ่มระบบ สำรองข้อมูลก่อนอัปเกรดทุกครั้ง

## ภาพ (image classification)

เทรนโมเดลจัดหมวดหมู่ภาพ (บอกว่าภาพหนึ่งเป็นกลุ่มไหน) รองรับเฉพาะงานนี้ ยังไม่มี YOLO (object detection), Grad-CAM และหน้าติดป้ายกำกับภาพ (labeling) ส่วนข้อความ เสียง และสัญญาณยังอยู่ใน `legacy/streamlit/`

### รูปแบบข้อมูล

จัดภาพเป็นโฟลเดอร์ตามกลุ่ม ชื่อโฟลเดอร์คือชื่อกลุ่ม แล้วบีบเป็น zip หรือวางเป็นโฟลเดอร์บนเซิร์ฟเวอร์

```
cats/001.jpg
cats/002.jpg
dogs/001.png
dogs/002.png
```

- มีโฟลเดอร์ห่อชั้นนอกชั้นเดียวได้ เช่น `my_photos/cats/001.jpg` ระบบตัดชั้นนอกทิ้งให้
- ถ้าภาพทั้งหมดอยู่ในโฟลเดอร์เดียวกันโดยไม่แยกกลุ่ม (flat) จะใช้ทำนายได้อย่างเดียว เทรนไม่ได้ ส่วนการวางภาพทั้งในรากและในโฟลเดอร์กลุ่มปนกันจะถูกปฏิเสธ (`image.mixed_layout`)
- เทรนได้เมื่อมีอย่างน้อย 2 กลุ่ม และแต่ละกลุ่มมีอย่างน้อย 2 ภาพ
- รับไฟล์ `.jpg`, `.jpeg`, `.png`, `.bmp`, `.webp` ระบบตรวจชนิดจากเนื้อไฟล์จริง ไม่ใช่จากนามสกุล
- ไฟล์ที่ข้าม (นามสกุลอื่น ไฟล์ซ่อน `.xxx` กับ `__MACOSX` ภาพเสีย ภาพใหญ่เกิน `MLTP_IMAGE_MAX_PIXELS` ชื่อ path ไม่ปลอดภัยใน zip ชื่อกลุ่มยาวเกิน 100 ตัวอักษร) จะถูกนับแยกตามเหตุผล แสดงเป็นคำเตือนที่ชุดข้อมูลหลังนำเข้าเสร็จ ภาพที่ผ่านจะถูกคัดลอกเข้า `data/datasets/` จึงไม่ขึ้นกับต้นทางอีก
- ขีดจำกัดตั้งด้วย `MLTP_IMAGE_MAX_*` ในตารางด้านบน (zip ได้ 4 GB, แตกแล้วรวม 20 GB, 200000 ไฟล์) zip ที่ใหญ่เกินหรือแตกแล้วใหญ่เกินจะถูกปฏิเสธ (`image.archive_too_large`, `image.too_large_uncompressed`, `image.too_many_files`)

### นำเข้าภาพ 2 วิธี

1. อัปโหลดไฟล์ zip ที่หน้าชุดข้อมูล (`POST /api/datasets/upload-images`)
2. เลือกโฟลเดอร์บนเซิร์ฟเวอร์ ต้องอยู่ในโฟลเดอร์ที่ admin อนุญาตด้วย `MLTP_FILES_DIRS` (`POST /api/datasets/import-images`)

การนำเข้าเป็นงานเบื้องหลัง (worker) ต้องมีสิทธิ์ editor ขึ้นไปในโปรเจค ระบบไม่ใช้ `extractall` ตั้งชื่อไฟล์เองและนับไบต์ตอนอ่านจริง จึงกัน zip bomb และ path traversal ได้ จากนั้นสร้างชุดข้อมูลชนิด `image` พร้อมสถิติจำนวนภาพต่อกลุ่มและขนาดภาพ ขั้นตอนเตรียมข้อมูลของตารางใช้กับชุดข้อมูลภาพไม่ได้

### ติดตั้งส่วนเสริมบนเครื่องพัฒนา

PyTorch ไม่ได้อยู่ในการติดตั้งพื้นฐาน ติดตั้ง torch ให้ตรงกับเครื่องก่อน แล้วค่อยติดตั้ง extra `vision` (ถ้าติดตั้ง extra เลยโดยไม่เลือก index จะได้ build ที่ PyPI ให้ ซึ่งบน Linux เป็นรุ่น CUDA ขนาดใหญ่ และบน Windows เป็นรุ่น CPU)

```powershell
cd backend
# CPU
.\.venv\Scripts\pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
# หรือ NVIDIA GPU (CUDA 12.6) เลือก cuXXX ให้ตรงกับไดรเวอร์ ดูตัวเลือกที่ https://pytorch.org/get-started/locally/
.\.venv\Scripts\pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
# แล้วติดตั้ง extra
.\.venv\Scripts\pip install -e ".[vision]"
# ตรวจว่า torch เห็น GPU หรือไม่ (False = ใช้ CPU)
.\.venv\Scripts\python -c "import torch;print(torch.__version__, torch.cuda.is_available())"
```

ถ้ายังไม่ได้ติดตั้ง ส่วนของภาพจะแจ้ง `training.library_missing` ตอนต่อคิวเทรน ส่วนตารางยังใช้ได้ตามปกติ

### โหลดน้ำหนัก pretrained

โมเดล MobileNetV2, ResNet18, ResNet50 และ EfficientNet-B0 เริ่มจากน้ำหนัก ImageNet ซึ่งระบบไม่โหลดเองตอนเทรน (เซิร์ฟเวอร์อาจไม่มีอินเทอร์เน็ต) ให้โหลดมาไว้ก่อนด้วยเครื่องที่ออกเน็ตได้

```powershell
python scripts/download_pretrained.py image-torch    # ไปที่ pretrained/torch/
python scripts/download_pretrained.py --list         # ดูว่ามีไฟล์ครบหรือยัง
```

สคริปต์ตรวจ sha256 ของไฟล์ที่โหลดและข้ามไฟล์ที่มีอยู่แล้ว ถ้าไม่มีไฟล์ ระบบแจ้ง `training.pretrained_missing` พร้อมคำสั่งนี้ ถ้าไฟล์เสียแจ้ง `training.pretrained_invalid` โมเดล `custom_cnn` เทรนจากศูนย์และไม่ต้องใช้ไฟล์

### เทรนบนหน้าเว็บ

1. นำเข้าภาพ แล้วเปิดชุดข้อมูลดูจำนวนภาพต่อกลุ่ม สถิติขนาดภาพ และคำเตือนของไฟล์ที่ข้าม
2. ไปหน้าการเทรน เลือกชุดข้อมูลภาพ (เป้าหมายคือกลุ่มของภาพเสมอ) แล้วเลือกโมเดลและพารามิเตอร์: ขนาดภาพ (`img_size`), `batch_size`, `epochs`, `learning_rate`, `mode`, `pretrained`, `augment` (สุ่มพลิก/ปรับภาพ) และ `patience` (หยุดก่อนเมื่อไม่ดีขึ้น 0 = ปิด) ค่าเริ่มต้นแก้ได้ใน `config/models.yaml` หัวข้อ `image`
3. กดเทรน ดูความคืบหน้าได้ ยกเลิกได้จริง ผลลัพธ์คือ metrics (เช่น accuracy) และรายงานแยกตามกลุ่มบนชุดทดสอบที่แยกไว้ (ค่าเริ่มต้น 20%) พร้อมประวัติ loss และ accuracy ของแต่ละ epoch เทียบหลายครั้งได้เหมือนโมเดลตาราง

ค่าเริ่มต้นคือ `mode: head_only` เทรนเฉพาะชั้นสุดท้าย ที่เหลือคงน้ำหนัก ImageNet ไว้ เร็วและใช้ได้ดีกับภาพไม่มาก `fine_tune` เทรนทุกชั้น ได้ผลดีกว่าเมื่อมีภาพมากแต่ช้ากว่าหลายเท่า โดยเฉพาะบน CPU ถ้าเปิด `pretrained` ไม่ได้หรือใช้ `custom_cnn` ทุกชั้นจะถูกเทรนเสมอ

- **CPU**: ใช้ได้ทุกเครื่อง แนะนำ `mobilenet_v2` หรือ `resnet18` กับ `head_only` `resnet50` และ `fine_tune` ช้ามาก
- **GPU**: ใช้ NVIDIA GPU อัตโนมัติเมื่อ torch เห็น (`MLTP_GPU=auto`) และผู้ใช้ไม่ปิด GPU ในคำขอเทรน ถ้าไม่พบ GPU หรือ GPU ล้มก่อนเริ่ม epoch แรก (เช่น หน่วยความจำไม่พอ) ระบบเทรนใหม่บน CPU เองและบันทึกไว้ใน log `MLTP_GPU=off` บังคับใช้ CPU
- การเทรนรันใน process แยกเช่นเดียวกับตาราง ถ้า RAM หมดจะล้มเฉพาะงานนั้น

### ทำนาย

- **ภาพเดียว**: เปิดโมเดลที่เทรนเสร็จ แล้วอัปโหลดภาพ (ไม่เกิน `MLTP_PREDICT_IMAGE_MAX_BYTES`) ได้กลุ่มที่เป็นไปได้สูงสุด 3 อันดับพร้อมความน่าจะเป็น (`POST /api/models/{id}/predict-image?top_k=3`) รันบน CPU เสมอ viewer ใช้ได้
- **ทั้งชุดข้อมูลภาพ** (หรือโฟลเดอร์ที่ไม่มีกลุ่ม ซึ่งนำเข้าเป็นชุดข้อมูลแบบ flat): เป็นงานเบื้องหลัง `batch_predict_images` ต้องมีสิทธิ์ editor ขึ้นไป ใช้ GPU เมื่อพบ และถือภาพไว้ใน RAM ครั้งละ `MLTP_PREDICT_IMAGE_CHUNK_ROWS` ภาพ ดาวน์โหลดผลเป็น CSV หรือ Parquet

คอลัมน์ผลของการทำนายทั้งชุด: `path` (ที่อยู่ภาพในชุดข้อมูล), `label` (เฉพาะเมื่อชุดข้อมูลมีกลุ่ม), `prediction` (กลุ่มที่ทำนาย), `probability` (ความน่าจะเป็นของกลุ่มนั้น), `probability_<กลุ่ม>` ของทุกกลุ่ม และ `error` ภาพที่อ่านไม่ได้ได้ `error = image.unreadable` โดยไม่มีผลทำนาย และงานทำต่อไปโดยไม่ล้ม ชื่อคอลัมน์ที่ซ้ำกันจะเติม `_2`

ประเภทโมเดลต้องตรงกับชุดข้อมูล: โมเดลภาพใช้กับชุดข้อมูลตารางไม่ได้และกลับกัน (`training.model_not_for_dataset`, `training.wrong_model_kind`)

### ไฟล์โมเดล `model.pt`

โมเดลภาพบันทึกเป็น `data/runs/<id>/model.pt` เป็น dict ของตัวเลขและ tensor (สถาปัตยกรรม ชื่อกลุ่ม ขนาดภาพ ค่า normalize และ `state_dict`) ไม่ใช่ object ที่ pickle ระบบเก็บ SHA-256 ตอนเทรน และโหลดได้เมื่อ SHA-256 ตรงเท่านั้น (ไม่ตรงแจ้งว่าไฟล์เสีย) แล้วอ่านด้วย `torch.load(weights_only=True)` ดาวน์โหลดไฟล์ได้ด้วย `GET /api/models/{id}/download`

### ลบและสิทธิ์

- ลบชุดข้อมูลภาพ การทดลอง และโมเดลได้ที่หน้าเดิมเหมือนข้อมูลตาราง ลบไม่ได้ขณะมีงานที่ใช้อยู่ ชุดข้อมูลภาพเก็บภาพใน `data/datasets/<id>/v<n>/images/` จึงรวมอยู่ในการสำรอง `data/` และกินพื้นที่ตามขนาดภาพ
- viewer ดูผลและทำนายภาพเดียวได้ editor นำเข้า เทรน ทำนายทั้งชุด และลบได้ owner จัดการสมาชิก

### ยังไม่มี

YOLO และ object detection, Grad-CAM (แผนที่ว่าโมเดลมองตรงไหน), หน้าติดป้ายกำกับภาพในแอป, การเทรนบนข้อความ เสียง สัญญาณ

### Docker: CPU และ GPU

image ติดตั้ง PyTorch ในขั้นตอน build และเมานต์ `pretrained/` ของเครื่องเข้า `/app/pretrained` แบบอ่านอย่างเดียว (ทั้ง `app` และ `worker`) ดังนั้นให้โหลดน้ำหนักบนเครื่องโฮสต์ก่อน (`python scripts/download_pretrained.py image-torch`)

```powershell
# CPU (ค่าเริ่มต้น)
docker compose -f deploy/docker-compose.yml build
docker compose -f deploy/docker-compose.yml up -d

# GPU: ต้องมี NVIDIA Container Toolkit build PyTorch รุ่น CUDA 12.6 (cu126)
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.gpu.yml build
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.gpu.yml up -d

# GPU รุ่น CUDA อื่นให้ตรงกับไดรเวอร์ (ดู https://pytorch.org/get-started/locally/)
$env:TORCH_INDEX = "https://download.pytorch.org/whl/cu130"
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.gpu.yml build

# ไม่ใช้ภาพ: image เล็กลงมาก ไม่มี PyTorch
$env:WITH_VISION = "false"
docker compose -f deploy/docker-compose.yml build
```

ตรวจว่าในคอนเทนเนอร์เห็น GPU: `docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.gpu.yml exec worker python -c "import torch;print(torch.cuda.is_available())"` ตัวแปร `MLTP_IMAGE_*` ใน `deploy/.env.example` ปรับได้โดยไม่ต้อง build ใหม่

### แก้ปัญหา

| อาการ | สาเหตุและวิธีแก้ |
| --- | --- |
| `training.library_missing` | ไม่ได้ติดตั้ง torch หรือ torchvision: บนเครื่องพัฒนา `pip install -e ".[vision]"` (ดูหัวข้อติดตั้ง) ใน Docker ต้อง build โดยไม่ตั้ง `WITH_VISION=false` |
| `training.pretrained_missing` | ไม่มีไฟล์น้ำหนัก: รัน `python scripts/download_pretrained.py image-torch` (ใน Docker รันบนโฮสต์ แล้ว restart) หรือปิดตัวเลือก `pretrained` / ใช้ `custom_cnn` |
| `training.pretrained_invalid` | ไฟล์น้ำหนักเสียหรือไม่ใช่ของโมเดลนี้: ลบไฟล์ใน `pretrained/torch/` แล้วโหลดใหม่ |
| ไม่พบ CUDA (`torch.cuda.is_available()` เป็น `False`, เทรนบน CPU) | torch เป็นรุ่น CPU: ติดตั้งใหม่ด้วย index `cuXXX` ที่ตรงกับไดรเวอร์ (`nvidia-smi`) ตรวจว่า `MLTP_GPU` ไม่ใช่ `off` ใน Docker ต้องใช้ไฟล์ `docker-compose.gpu.yml` และมี NVIDIA Container Toolkit |
| `image.mixed_layout` / `image.too_few_classes` / `image.class_too_small` / `image.no_images` | โครงสร้างโฟลเดอร์ไม่ตรงข้อกำหนดด้านบน |
| `image.archive_invalid` | zip เสีย หรือใส่รหัสผ่าน |
| `image.archive_too_large`, `image.too_large_uncompressed`, `image.too_many_files` | เกินขีดจำกัด เพิ่มค่า `MLTP_IMAGE_MAX_*` หรือแบ่งข้อมูลเป็นหลายชุด |
| `image.too_large` (ตอนทำนายภาพเดียว) | ภาพเกิน `MLTP_PREDICT_IMAGE_MAX_BYTES` |
| `image.unreadable` | ภาพเสีย ไม่ใช่ชนิดที่รองรับ หรือใหญ่เกิน `MLTP_IMAGE_MAX_PIXELS` |
| เทรนล้มเพราะหน่วยความจำ | ลด `batch_size` หรือ `img_size` ลด `MLTP_IMAGE_WORKERS` |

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
| `MLTP_IMAGE_MAX_ARCHIVE_BYTES` | 4 GB | ไฟล์ zip ภาพที่อัปโหลดได้ใหญ่สุด |
| `MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES` | 20 GB | ขนาดรวมสูงสุดหลังแตก zip (นับจากไบต์ที่อ่านจริง) |
| `MLTP_IMAGE_MAX_FILES` | 200000 | จำนวนไฟล์สูงสุดในการนำเข้าภาพหนึ่งครั้ง |
| `MLTP_IMAGE_MAX_PIXELS` | 50000000 | จำนวนพิกเซลสูงสุดของภาพหนึ่งภาพ ภาพที่เกินจะถูกข้าม |
| `MLTP_PREDICT_IMAGE_MAX_BYTES` | 10 MB | ภาพเดี่ยวที่ส่งมาทำนายได้ใหญ่สุด |
| `MLTP_IMAGE_WORKERS` | 2 | จำนวน process ที่โหลดภาพตอนเทรน (0 = ใช้ process เดียว) |
| `MLTP_PRETRAINED_DIR` | `pretrained/` | โฟลเดอร์น้ำหนัก pretrained (โมเดลภาพอยู่ใน `torch/`) Docker ตั้งเป็น `/app/pretrained` |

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
