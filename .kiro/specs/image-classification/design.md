# Design Document: image-classification

## Overview

เพิ่มการจำแนกภาพบนโครงสร้างเดิม (FastAPI + SQLite + DuckDB/Parquet + คิวงาน + worker + SvelteKit) โดยไม่สร้างระบบคู่ขนาน:

- ชุดภาพคือ **dataset ชนิดใหม่ (`kind = image`)** ที่ใช้ตาราง `datasets`/`dataset_versions` เดิม Manifest เป็น Parquet ตามเดิม จึงใช้หน้า rows, profile และ guard เดิมต่อได้
- การเทรนคือ **run** ใน experiment เดิม (`target = "label"`, `task = "image_classification"`) เทรนใน process ลูกแบบเดียวกับตาราง ใช้ progress และ cancel เดิม
- โมเดลเก็บเป็น `model.pt` (state dict, ไม่ใช้ pickle) ตรวจ SHA-256 ก่อนโหลดเหมือน `model.joblib`
- ทำนายผ่าน `/api/models/{run_id}/...` เดิม แยกตามชนิดของ run

### Key decisions

| เรื่อง | ตัดสินใจ | เหตุผล |
|---|---|---|
| ชนิดของ dataset | คอลัมน์ `datasets.kind` (`table` ค่าเดิม, `image`) | ไม่มี concept นี้ในโค้ดตอนนี้ แยกพฤติกรรมของหน้า prepare/train/predict ได้ชัด |
| ที่เก็บภาพ | คัดลอกเข้า `datasets/<id>/v<n>/images/<class_index>/<n>.<ext>` | version ไม่เปลี่ยนแม้ต้นทางถูกแก้หรือลบ ตัด path traversal ออก (ตั้งชื่อไฟล์เอง) แลกกับพื้นที่ดิสก์สองเท่าตอนนำเข้าจากโฟลเดอร์ |
| Manifest | Parquet `data.parquet`: `path` (สัมพัทธ์กับ `images/`), `label`, `width`, `height`, `bytes` | ใช้ explorer เดิม ตั้ง `columns`, `rows`, `size_bytes` ใน `dataset_versions` ตามเดิม |
| zip | `zipfile` อ่านทีละ entry เป็น stream ไม่แตกทั้งก้อนลงดิสก์ก่อน | จำกัดหน่วยความจำและกัน zip bomb ระหว่างเขียน |
| โฟลเดอร์บนเซิร์ฟเวอร์ | endpoint นำเข้าที่ใช้ `resolve_inside` ขยายให้รับโฟลเดอร์ ไม่เพิ่ม connector kind | ไม่มีการ refresh ต่อเนื่องในรอบนี้ (นอกขอบเขต) จึงไม่ต้องมี connector เป็น entity |
| เฟรมเวิร์ก | PyTorch + torchvision, optional extra `vision` | ผู้ใช้เลือก YOLO ของ Ultralytics ในรอบถัดไปใช้ PyTorch เช่นกัน |
| น้ำหนัก pretrained | ไฟล์ `.pth` ใน `pretrained/torch/` โหลดด้วย `torch.load(weights_only=True)` | ไม่รันโค้ดจากไฟล์ ไม่ดาวน์โหลดอัตโนมัติระหว่างเทรน (เซิร์ฟเวอร์อาจไม่มีอินเทอร์เน็ต) |
| รูปแบบโมเดล | `model.pt` = dict ของ tensor และค่าธรรมดา | `weights_only=True` ปฏิเสธ object อื่น และตรวจ SHA ก่อนเปิด |
| Transfer learning | ค่าเริ่มต้น `head_only` (แช่แข็ง backbone) | CPU เทรนทั้งโครงข่ายช้ามาก `fine_tune` เป็นตัวเลือก |
| Report | ใช้ `evaluate.classification_report` เดิม + `history` | หน้าผลเดิม (confusion matrix, per class, ROC) ใช้ได้เลย |
| ขนาดข้อมูล | อ่านจากดิสก์เป็น batch ด้วย `DataLoader` (workers ตั้งค่าได้) | ไม่เก็บทั้งชุดใน RAM |
| ไม่มี Grad-CAM, ไม่มี YOLO | ตามที่ผู้ใช้เลือก | ลดขอบเขต |

## Architecture

```mermaid
flowchart LR
  B[Browser] --> R[Routers: datasets / training / serving]
  R --> G[Guard + project]
  R --> J[(jobs queue)]
  J --> W[Worker]
  W -->|ingest_images| I[vision.ingest]
  I --> A[archive.py / layout.py / images.py]
  I --> DS[(datasets/ id / v n / images + data.parquet)]
  W -->|train_image| T[vision.train_job]
  T -->|spec.json| C[child process: vision.child]
  C --> D[data.py + models + weights.py]
  C --> M[(runs/ id / model.pt)]
  R -->|predict-image| P[serving: ImageBundle via ModelCache]
  W -->|batch_predict_images| BP[vision.predict_job]
```

โมดูลใหม่อยู่ที่ `backend/src/mltp/vision/` (ไม่ import torch ที่ระดับโมดูลนอกไฟล์ที่ต้องใช้ torch เพื่อให้ระบบเริ่มได้เมื่อไม่ได้ติดตั้ง extra):

| ไฟล์ | หน้าที่ | ใช้ torch |
|---|---|---|
| `layout.py` | แปลงรายการ path เป็น label, ตรวจ layout (ฟังก์ชันบริสุทธิ์) | ไม่ |
| `archive.py` | อ่าน zip อย่างปลอดภัย (ชื่อ, ขนาด, จำนวน) | ไม่ |
| `images.py` | ตรวจและอ่านขนาด/รูปแบบภาพด้วย Pillow | ไม่ (Pillow) |
| `ingest.py` | job `ingest_images` | ไม่ |
| `profile.py` | โปรไฟล์ของชุดภาพ | ไม่ |
| `split.py` | แบ่ง train/val/test แบบ stratified (บริสุทธิ์) | ไม่ |
| `catalog.py` | นิยามโมเดลภาพ + พารามิเตอร์ (`ParamSpec` เดิม) | ไม่ |
| `weights.py` | หา/ตรวจ/โหลดน้ำหนัก pretrained | ใช้เมื่อโหลด |
| `data.py` | `Dataset`, transform, normalize | ใช่ |
| `train.py` | วงเทรน, evaluate, early stopping | ใช่ |
| `child.py` | entry ของ process ลูก | ใช่ |
| `bundle.py` | บันทึก/โหลด `model.pt` + ตรวจ SHA | ใช่ |
| `train_job.py` | job `train_image` (คล้าย `training/train_job.py`) | ไม่ |
| `predict.py` | ทำนายภาพเดียว/ชุด, top-k | ใช่ |
| `predict_job.py` | job `batch_predict_images` | ไม่ |
| `runtime.py` | `require_torch()`, ข้อมูล torch/CUDA | ตรวจแบบ lazy |

## Components and Interfaces

### Import (Requirement 1-5)

**Endpoints** (ใน `datasets/router.py`, ต้องมี `project_id` และ `guard.project(project_id, EDIT)`):

```
POST /api/datasets/upload-images?filename=x.zip&project_id=N&name=...   body = zip (stream) -> 202 UploadOut
POST /api/datasets/import-images   {project_id, name, root, path}        -> 202 UploadOut
GET  /api/files/folders            (โฟลเดอร์ใต้ files_roots, ต้อง can_edit_somewhere)   -> [{root, path}]
GET  /api/datasets/{id}/versions/{v}/image?path=<rel>&size=thumb|full  (READ) -> image/jpeg|original
```

- upload-images ใช้ `upload.save_stream` เดิม (จำกัดขนาดด้วย `image_max_archive_bytes`, ตรวจพื้นที่ดิสก์ 2 เท่าเหมือน CSV) นามสกุลต้องเป็น `.zip` มิฉะนั้น 415 `dataset.unsupported_type` สร้าง dataset ด้วย `create_upload(kind="image", ...)` แล้ว enqueue `ingest_images {version_id, source: {"kind":"zip","path":<raw_path>}}`
- import-images ตรวจ path ด้วย `resolve_inside` รุ่นที่รับโฟลเดอร์ (เพิ่ม `resolve_folder` ใน `connectors/files.py` ใช้ตรรกะ resolve-then-compare เดิม) แล้ว enqueue `ingest_images {version_id, source: {"kind":"folder","root":i,"path":p}}`
- `GET .../image` หา `<version_dir>/images/<path>` ด้วย resolve แล้วตรวจว่าอยู่ใต้ `images/` เปิดด้วย Pillow ย่อ `thumb` ด้านยาวสุด 256 เป็น JPEG ตอบ `Cache-Control: private, max-age=3600`

**Job `ingest_images`** (`vision/ingest.py`):

1. รวบรวมรายการ entry จากต้นทาง (zip: `archive.iter_entries`, folder: เดินด้วย `os.scandir` ไม่ตาม symlink)
2. `layout.parse_layout(paths)` ได้ `Layout(kind, label_of: dict[path,label|None], skipped: Counter)` หรือ `LayoutError(code, params)`
3. อ่านทีละไฟล์: `images.inspect(stream)` ตรวจด้วย `Image.open` + `verify()` แล้วเปิดใหม่เพื่ออ่านขนาด (กัน decompression bomb ด้วย `Image.MAX_IMAGE_PIXELS = image_max_pixels` และจับ `DecompressionBombError`) ไฟล์ที่ผ่านถูกเขียนเป็น `images/<class_index>/<n>.<ext>` (หรือ `images/_/<n>.<ext>` เมื่อไม่มี label) นับ skipped ตามเหตุผล
4. หลังรอบแรก ตรวจกฎขั้นต่ำ (`too_few_classes`, `class_too_small`, `no_images`) ถ้าไม่ผ่านให้ลบ `images/` ทั้งหมดแล้ว `mark_failed`
5. เขียน Manifest เป็น Parquet ผ่าน DuckDB/pandas เป็นชุดละ 50,000 แถว (หน่วยความจำไม่โตตามจำนวนภาพ) `mark_ready(... columns=[path,label,width,height,bytes] ...)` ใส่ `warnings` เป็นสรุป skipped
6. enqueue `profile_dataset` (job เดิม) — `profile_job.run_profile` ตรวจ `kind` ของ dataset: ถ้าเป็น image เรียก `vision.profile.compute_image_profile` อ่านจาก Manifest ด้วย DuckDB
7. ทุกจุดเรียก `ctx.progress`/`ctx.check_cancel`; เมื่อ error หรือ cancel ลบ `images/` และ `data.parquet` ของ version นั้น และลบไฟล์ zip ชั่วคราว (`finally`)

**ฟังก์ชันบริสุทธิ์ `layout.parse_layout`**: ตัดโฟลเดอร์ห่อชั้นเดียวออก (ข้อ 3.4), ข้ามชื่อที่ขึ้นต้น `.`, `__MACOSX`, นามสกุลไม่รองรับ; ถ้าเหลือไฟล์ทั้งหมดที่ราก → `flat`; ทั้งหมดอยู่ลึกกว่าหนึ่งระดับต้องนับ label = โฟลเดอร์ระดับแรกเท่านั้น (โฟลเดอร์ย่อยซ้อนในคลาสถือเป็นไฟล์ของคลาสนั้นและใช้ชื่อระดับแรก); ผสมราก+โฟลเดอร์ → `image.mixed_layout`

**Safe zip (`archive.py`)**: ใช้ `zipfile.ZipFile` กับไฟล์บนดิสก์ ต่อ entry:
- ปฏิเสธ (นับเป็น `unsafe_path`): ชื่อเริ่มด้วย `/` หรือ `\`, มี `:` ตำแหน่งที่สอง (drive), ส่วนใดเป็น `..`, ถูกตั้งเป็น symlink (`external_attr >> 16` ตรวจ `S_ISLNK`), มี NUL
- ตรวจ `ZipInfo.file_size` สะสมกับ `image_max_uncompressed_bytes` และตรวจระหว่างอ่านด้วย (ไม่เชื่อค่าที่ประกาศ): อ่านเป็นก้อน 1 MiB และนับจริง
- จำนวน entry เกิน `image_max_files` → `image.too_many_files`
- zip เข้ารหัส (`flag_bits & 0x1`) → `image.archive_invalid`
- ไม่ใช้ `extract`/`extractall` เขียนผ่านชื่อที่ระบบตั้งเอง

### Dataset kind และ profile

- migration `0009_image_datasets.py`: `datasets.kind VARCHAR(16) NOT NULL DEFAULT 'table'` + CHECK (`table`,`image`)
- `DatasetService.create_upload(..., kind="table")` และ `DatasetOut/DatasetDetail` เพิ่ม `kind`
- โปรไฟล์ภาพเก็บใน `dataset_versions.profile` (JSON, ไม่ต้องเพิ่มคอลัมน์):
  `{"kind":"image","images":N,"labeled":bool,"classes":[{"label","count"}],"width":{"min","max","mean","median"},"height":{...},"formats":{"jpeg":n,...},"skipped":{"unsupported":n,"corrupt":n,"unsafe_path":n,"too_large":n,"hidden":n}}`
  endpoint profile เดิมคืน schema ของตาราง ต้องตรวจ `ProfileOut` ว่ารับ dict แบบอื่นได้ ถ้าไม่ได้ให้เพิ่ม `ImageProfileOut` และเลือกตาม `kind` (งานใน task 2.8)
- `POST .../prepare*` ตรวจ `kind` ก่อน → 409 `dataset.not_for_images`
- housekeeping: ลบ dataset ลบทั้ง `datasets/<id>/` (รวม `images/`) ตรวจว่าโค้ดเดิมลบทั้งโฟลเดอร์ ไม่ใช่เฉพาะ `data.parquet`

### Training (Requirement 6-8, 16)

**Catalog** (`vision/catalog.py`): `ModelDef`-คล้ายของตาราง แต่ builder คืน `torch.nn.Module`:

| id | ที่มา | pretrained |
|---|---|---|
| `mobilenet_v2` | `torchvision.models.mobilenet_v2` | `MobileNet_V2_Weights.IMAGENET1K_V1` |
| `resnet18` | `torchvision.models.resnet18` | `ResNet18_Weights.IMAGENET1K_V1` |
| `resnet50` | `torchvision.models.resnet50` | `ResNet50_Weights.IMAGENET1K_V2` |
| `efficientnet_b0` | `torchvision.models.efficientnet_b0` | `EfficientNet_B0_Weights.IMAGENET1K_V1` |
| `custom_cnn` | เขียนเอง (ชั้น conv 32-64-128, dropout) | ไม่ใช้ |

ทุกตัว: สร้างด้วย `weights=None` แล้วโหลด state dict จากไฟล์ เปลี่ยนชั้นสุดท้ายเป็น `num_classes` โหมด `head_only` ตั้ง `requires_grad=False` ทุกชั้นยกเว้นชั้นสุดท้าย (ชื่อชั้นสุดท้ายของแต่ละตัวนิยามใน catalog) พารามิเตอร์ใช้ `ParamSpec`/`validate_params` เดิม (`training/params.py`) เพิ่มชนิด `bool` ถ้ายังไม่มี (ตรวจในโค้ด) `/api/training/models?task=image_classification` คืน `describe_catalog` ของภาพ ค่าเริ่มต้นอ่านจากส่วน `image:` ของ `config/models.yaml` (ปรับโครงให้ตรงกับ `ParamSpec`: ของเดิมเป็นค่าสำหรับ Keras เช่น `filters`, `trainable`)

**Weights** (`vision/weights.py`): `weights_path(settings, model_id) -> Path` = `pretrained/torch/<model_id>.pth`; `load_pretrained(model, path)` ใช้ `torch.load(path, map_location="cpu", weights_only=True)`; ไม่พบไฟล์ → `TrainError("training.pretrained_missing", {"model": id, "command": "python scripts/download_pretrained.py image-torch"})` `scripts/download_pretrained.py` เพิ่มกลุ่ม `image-torch`: URL มาจาก `weights.url` ของ torchvision (ตรวจตอนลงมือ) ตรวจ hash ตามชื่อไฟล์ (torchvision ใส่ 8 หลักแรกของ SHA-256 ไว้ในชื่อ) ก่อนย้ายเข้า `pretrained/torch/` ไม่ดาวน์โหลดตอนเทรน

**Run creation** (`POST /api/runs`): แตกกิ่งตาม `datasets.kind` ใน `training/router.py`:
- dataset ชนิด image + `model` ในแคตตาล็อกภาพ → ตรวจ `labeled` (มิฉะนั้น 422 `training.dataset_unlabeled`) → `target = "label"`, `features = []`, `task = "image_classification"` → `experiment_for(dataset_id, "label", name)` → `create_run` → enqueue `train_image {run_id}` (project จาก dataset)
- ชนิด/โมเดลไม่ตรงกัน → 409 `training.model_not_for_dataset`
- ตรวจ `import torch` ได้ (`runtime.require_torch`) ตอนสร้าง run: ไม่ได้ → 503? ใช้ 422 `training.library_missing` (ไม่ใช่ error ผู้ใช้ แต่เป็นสถานะติดตั้ง) ให้ตรงกับกลุ่ม `training.*` เดิม

> ต้องตรวจในโค้ดว่า `runs.task` มี CHECK constraint หรือ enum ที่ต้องเพิ่มค่า `image_classification` หรือไม่ (task 1.2)

**Train job** (`vision/train_job.py`): ลอกโครงจาก `training/train_job.py`: โหลด run และ version, ตรวจ `ready`, สร้าง `ImageSpec` (dataclass: `manifest_path`, `images_dir`, `classes`, `model_id`, `params`, `test_size`, `validation_split`, `seed`, `device`, `workers`, `out_dir`, `pretrained_path|None`), เรียก `runner.run_in_process(spec, cancel, report, log, module="mltp.vision.child")` (ปรับ `runner.py` ให้รับชื่อโมดูลและชนิด spec ผ่านพารามิเตอร์ โดยโปรโตคอล progress/ผลลัพธ์/`error.json` เดิมไม่เปลี่ยน) แล้ว `mark_succeeded`

**Child** (`vision/child.py` → `train.run_image_training`):
1. `split.stratified_split(labels, test_size, val_size, seed)` คืน index ชุด train/val/test
2. `data.ImageFolderDataset(manifest rows, images_dir, transform)`; transform เทรน: `Resize((S,S))`, ถ้า `augment`: `RandomHorizontalFlip`, `RandomRotation(10)`, `ColorJitter(0.1,0.1,0.1)`; ประเมิน: `Resize((S,S))` เท่านั้น; ทุกชุด `ToTensor` + `Normalize(ImageNet mean/std)`; แปลงภาพเป็น RGB เสมอ (รองรับ L, P, RGBA, CMYK)
3. `DataLoader(batch_size, shuffle=train, num_workers=workers, pin_memory=cuda)`
4. อุปกรณ์: `device="cuda"` ถ้า `choose_device` อนุญาตและ `torch.cuda.is_available()`; เปิด AMP (`torch.autocast`) บน CUDA; ถ้าเกิด `RuntimeError` จาก CUDA ก่อน epoch แรกจบ → สร้างโมเดลใหม่บน CPU, `gpu_fallback = True`
5. `AdamW` กับ `CrossEntropyLoss` ต่อ epoch: เทรน → ตรวจ validation → บันทึก `history`; เก็บ state dict ของ epoch ที่ val accuracy ดีที่สุด; `patience` หยุดเร็ว; ส่ง `report(fraction, stage)` ทุก batch (fraction = (epoch + batch/total)/epochs) และ `log` ทุก epoch
6. หลังจบ: โหลดน้ำหนักที่ดีที่สุด ประเมินบน test, สร้าง `y_true`, `y_pred`, `proba` แล้วเรียก `evaluate.classification_report` เดิม ได้ metrics/report; เพิ่ม `report["history"]`; `train_score` = train accuracy ของ epoch ที่ดีที่สุด
7. `bundle.save_image_bundle` เขียน `model.pt` แล้วคืน `{metrics, report, data, model:{id, params, device, gpu_fallback, file, sha256, bytes, versions}, timings}` ให้ `mark_succeeded` เดิม (รูปแบบเดียวกับ tabular)

การยกเลิก: ตัวแม่ฆ่า process ลูกทั้งต้น (`kill_tree`) เหมือนเดิม (ไม่ต้องตรวจ cancel ในลูป) ปล่อยหน่วยความจำ GPU เมื่อ process จบ (ข้อ 16.3)

### Bundle และความปลอดภัย (Requirement 9)

`vision/bundle.py`:
```python
FORMAT_VERSION = 1
def save_image_bundle(path, *, arch, classes, img_size, mean, std, state_dict, params) -> tuple[str, int]  # (sha256, bytes)
def load_image_bundle(path, expected_sha256) -> ImageBundle                                          # ตรวจ sha ก่อน torch.load(weights_only=True)
```
เนื้อไฟล์: `{"format": 1, "arch": str, "classes": list[str], "img_size": int, "mean": list[float], "std": list[float], "num_classes": int, "state_dict": {name: tensor}}` โหลดแล้วตรวจ `arch` ใน catalog และ `len(classes) == num_classes` สร้างโมเดลด้วย `weights=None` แล้ว `load_state_dict(strict=True)` ใช้ `file_sha256` เดิมจาก `training/bundle.py`

### Serving (Requirement 10-11)

- `serving/predict.py`: `open_model` เลือก loader ตาม `run["task"]` (`image_classification` → `load_image_bundle`, อื่น → `load_bundle`) ผ่าน `ModelCache` เดิม (key เป็น path+sha เหมือนเดิม) ขนาด cache คงที่เพื่อไม่ถือโมเดลภาพขนาดใหญ่หลายตัวบน GPU: ภาพถูกประเมินบน CPU ในรอบนี้ (ทำนายทีละภาพ) เว้นแต่ตั้งค่า GPU เปิดและมี CUDA — ตัดสินตอนทำ task 4.1 ตามเวลาที่วัดได้
- `GET /api/models/{run_id}` คืน `kind` (`table|image`), `classes`, `img_size` เพิ่ม (schema เดิมมี `features` ว่างสำหรับภาพ)
- `POST /api/models/{run_id}/predict-image?top_k=3` body = ไฟล์ภาพดิบ (`Content-Type: image/*` หรือ octet-stream), `guard.run(READ)` จำกัดขนาดด้วย `predict_image_max_bytes` (ตรวจ `Content-Length` และนับระหว่างอ่าน) ถอดรหัสด้วย Pillow, ใช้ transform ประเมินของ bundle, softmax, top-k เรียงมากไปน้อย ตอบ `{"top": [{"label","probability"}], "classes": N}`
- `POST /api/models/{run_id}/predict-batch` เดิมรับ `dataset_id` — เมื่อ run เป็นภาพ dataset ต้องเป็น `kind = image` (labeled หรือ flat) enqueue `batch_predict_images` (`vision/predict_job.py`) อ่าน Manifest ทีละชุด `predict_chunk_rows` ภาพ (ค่าเริ่มต้นเล็กกว่าตาราง: 256) ทำนายเป็น batch เขียน part Parquet แล้วรวมเป็น `predictions/<job_id>.<csv|parquet>` คอลัมน์: `path`, (`label` เดิมถ้ามี), `prediction`, `probability`, `probability_<class>`; ภาพอ่านไม่ได้ → แถวมี `prediction` ว่างและ `error`
- `GET /api/predictions/{job_id}/download` เดิมตรวจ `job.type == "batch_predict"` ขยายให้รับ `batch_predict_images` ด้วย

### GPU และระบบ

- `training/system` (`SystemOut`) เพิ่ม `torch: {version, cuda, devices:[{name, memory_mb}]} | null` (`null` เมื่อไม่ได้ติดตั้ง) ใช้ `importlib.metadata.version("torch")` และเรียก `torch.cuda` เฉพาะเมื่อ import ได้ (ใน process แม่ใช้แค่ metadata และ `nvidia-smi` เดิมเพื่อไม่ให้ worker/API ถือ CUDA context ค้าง; ตรวจ `torch.cuda.is_available()` ใน process ลูกเท่านั้น และแจ้งผ่าน log ของ run)
- `choose_device` เดิมใช้ต่อ (`nvidia-smi`) ส่วน `child` ยืนยันด้วย `torch.cuda.is_available()` อีกชั้น

### Frontend

- `lib/api/datasets.ts`: `uploadImages(file, {projectId, name})`, `importImageFolder({projectId, name, root, path})`, `listImageFolders()`, `imageUrl(datasetId, version, path, size)`; `Dataset.kind`
- `lib/api/training.ts`: ชนิด run เพิ่ม `task = 'image_classification'`; `createRun` ใช้ `features` ว่างได้; `predictImage(runId, blob, topK)`
- หน้า `/datasets`: ปุ่มนำเข้าเลือก 3 ทาง (CSV, ภาพ zip, โฟลเดอร์บนเซิร์ฟเวอร์) ใช้ตัวแสดงความคืบหน้าเดิม (`uploads.svelte.ts`)
- `/datasets/[id]` เมื่อ `kind=image`: component ใหม่ `ImageProfile` (ตารางคลาส + แถบจำนวน, สถิติขนาด), `ImageGallery` (grid thumbnail แบ่งหน้า ใช้ rows endpoint ของ Manifest แล้วโหลดภาพผ่าน `imageUrl`), ซ่อนปุ่ม prepare; ตาราง Manifest ใช้ explorer เดิม
- `/datasets/[id]/train`: ถ้าเป็นภาพ ใช้ `/training/models?task=image_classification` สร้างฟอร์มจาก `ParamField` เดิม ไม่มีช่อง target/features ตัวเลือกอุปกรณ์ และข้อความเตือน CPU ช้า
- หน้า run: เมื่อ `task = image_classification` แสดง metrics/matrix/per-class เดิม + แผนภูมิ `history` (component ใหม่ `HistoryChart`)
- `/experiments/[id]/runs/[run]/predict`: ถ้าเป็นภาพ แสดงพื้นที่วางไฟล์/เลือกไฟล์ ดูตัวอย่างภาพ ผลเป็นแถบความน่าจะเป็น top-k; ฟอร์ม batch เลือก dataset ภาพ
- ปุ่มแก้ไขซ่อนสำหรับ viewer ด้วย `canEdit()` เดิม
- i18n: คีย์ใหม่ใน `th/en/zh` ด้วยจำนวนเท่ากัน (มี test บังคับ)

### Settings

| ตัวแปร | ค่าเริ่มต้น | ความหมาย |
|---|---|---|
| `MLTP_IMAGE_MAX_ARCHIVE_BYTES` | 4 GiB | ขนาด zip สูงสุด |
| `MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES` | 20 GiB | ขนาดรวมหลังแตกที่ยอมรับ |
| `MLTP_IMAGE_MAX_FILES` | 200000 | จำนวน entry สูงสุด |
| `MLTP_IMAGE_MAX_PIXELS` | 50,000,000 | พิกเซลสูงสุดต่อภาพ |
| `MLTP_PREDICT_IMAGE_MAX_BYTES` | 10 MiB | ภาพเดียวที่ทำนายได้ |
| `MLTP_IMAGE_WORKERS` | 2 | process โหลดภาพตอนเทรน (0 = ใน process เดียว) |

### Packaging (Requirement 14)

- `backend/pyproject.toml`: `[project.optional-dependencies] vision = ["torch>=2.4", "torchvision>=0.19", "pillow>=10"]`; dev ต้องติดตั้ง `pillow` (ใช้สร้างภาพใน test) และ mypy override สำหรับ `torch`/`torchvision` ถ้าจำเป็น เวอร์ชันที่ตรึงจริงให้ตรวจตอนลงมือ (task 1.1) ว่ารองรับ Python 3.11 และ CUDA ของเครื่อง
- Dockerfile: `ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu` ติดตั้ง extra `vision` จาก index นั้น (CPU build เป็นค่าเริ่มต้น); `docker-compose.gpu.yml` ตั้ง build arg เป็น index ของ CUDA ที่เลือก และมีคำอธิบายใน README (ผู้ใช้ทดสอบ Docker เอง)
- Windows dev: README บอกวิธีติดตั้ง torch รุ่น CUDA ด้วย index ที่ตรงกับไดรเวอร์ แล้ว `pip install -e ".[vision]"`

## Data Models

```
datasets             + kind VARCHAR(16) NOT NULL DEFAULT 'table'  CHECK (kind IN ('table','image'))
dataset_versions     (ไม่เปลี่ยนโครงสร้าง)
                     parquet_path -> Manifest, columns -> [path,label,width,height,bytes],
                     rows -> จำนวนภาพ, profile -> JSON ของภาพ (ดูข้างบน)
runs                 (ไม่เปลี่ยนโครงสร้าง) task = 'image_classification', target = 'label', features = []
                     report -> {..., "history": [{epoch, train_loss, val_loss, train_acc, val_acc}]}
                     data_info -> {images_total, images_train, images_val, images_test, classes:[{label,count}],
                                   img_size, epochs_run, sampled:false, ...}
                     model_info -> {id, params, device, gpu_fallback, file:"model.pt", sha256, bytes, versions}
files                datasets/<id>/v<n>/images/<class_index>/<n>.<ext>, datasets/<id>/v<n>/data.parquet
                     runs/<run_id>/model.pt, predictions/<job_id>.<csv|parquet>, pretrained/torch/<model>.pth
```

Migration `0009_image_datasets.py` ใช้ `batch_alter_table` (SQLite) ย้อนกลับได้ ฐานข้อมูลเดิมได้ `kind='table'` ทุกแถว

## Error Handling

| สถานการณ์ | Status | รหัส |
|---|---|---|
| zip ใหญ่เกิน | 413 | `image.archive_too_large` |
| zip เสีย/มีรหัส | job fail | `image.archive_invalid` |
| entry เกิน / ขนาดหลังแตกเกิน | job fail | `image.too_many_files`, `image.too_large_uncompressed` |
| ไม่มีภาพที่ใช้ได้ | job fail | `image.no_images` |
| โครงสร้างผสม | job fail | `image.mixed_layout` |
| คลาสไม่ถึง 2 / คลาสเล็กเกิน | job fail | `image.too_few_classes`, `image.class_too_small` (`{label}`) |
| path โฟลเดอร์ไม่อนุญาต | 422 | `connector.path_not_allowed` (รหัสเดิม) |
| prepare บนชุดภาพ | 409 | `dataset.not_for_images` |
| โมเดล/ชนิด dataset ไม่ตรงกัน | 409 | `training.model_not_for_dataset` |
| dataset ไม่มี label | 422 | `training.dataset_unlabeled` |
| ไม่มีน้ำหนัก pretrained | 422 (สร้าง run) / run fail | `training.pretrained_missing` (`{model, command}`) |
| ไม่ได้ติดตั้ง torch | 422 | `training.library_missing` |
| ไฟล์โมเดลเสีย/ถูกแก้ | 409 | `training.model_corrupt` (รหัสเดิม) |
| ภาพทำนายใหญ่เกิน | 413 | `image.too_large` |
| ภาพทำนายอ่านไม่ได้ | 422 | `image.unreadable` |

ทุก error ใช้ `ApiError(status, code, params)` รูปแบบ `{code, params}` เดิม และมีคำแปลใน `th/en/zh`

## Testing Strategy

- **Property-based (Hypothesis)**: P1-P5 ด้านล่าง `max_examples` อย่างน้อย 100 ต่อ property ติด tag `# Feature: image-classification, Property N: ...`
- **Unit**: layout (ตัวอย่างโครงสร้างจริง), `images.inspect` (ภาพ L/P/RGBA, ภาพเสีย, ภาพใหญ่เกินพิกเซล), catalog/params, weights (ไฟล์ขาด, hash ไม่ตรง), bundle (ตรวจ arch/classes), profile
- **Integration** (`TestClient` + worker จริง ตามแบบ `test_datasets_api.py`): นำเข้า zip และโฟลเดอร์, ข้อผิดพลาดแต่ละรหัส, เทรนจริงบน CPU ด้วยชุดภาพสังเคราะห์ขนาดเล็ก (สร้างด้วย Pillow: 2-3 คลาสสีต่างกัน ภาพละ 32x32, 1-2 epoch, `custom_cnn`, `pretrained=false`) จนได้ metrics และ `model.pt`, ทำนายภาพเดียวและทั้ง dataset, cancel, ลบ, access matrix สำหรับ endpoint ใหม่ทุกตัว (owner/editor/viewer/คนนอก)
- test ที่ต้องใช้ torch ใช้ `pytest.importorskip("torch")` เพื่อให้ชุดทดสอบรันได้เมื่อไม่ได้ติดตั้ง extra
- **Frontend (vitest)**: ตัวเลือกนำเข้า, หน้า dataset ภาพ (class table, gallery, ไม่มีปุ่ม prepare), ฟอร์มเทรนภาพ, แผนภูมิ history, หน้า predict (drop ไฟล์ → แถบความน่าจะเป็น), viewer ไม่เห็นปุ่มแก้ไข, i18n key เท่ากัน
- **ผู้ใช้ทดสอบเอง**: เทรนบน GPU จริง, ภาพชุดใหญ่, Docker build (CPU และ GPU), หน้าตาในเบราว์เซอร์

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system, essentially a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: การแตก zip ปลอดภัยและไม่เสียไฟล์ที่ดี

*For any* รายการ entry ที่สุ่ม (ชื่อมี `..`, path เริ่มด้วย `/` หรือ `\`, drive letter, ชื่อซ้อนลึก, ชื่อภาษาไทย/จีน, entry ที่ถูกตั้งเป็น symlink, ไฟล์ขนาด 0 ถึงหลายก้อน), การอ่านโดย `archive` แล้วเขียนไปยังโฟลเดอร์ปลายทาง SHALL เขียนไฟล์เฉพาะภายใต้โฟลเดอร์นั้น (ไม่มีไฟล์ใหม่ใดนอกโฟลเดอร์), เขียนทุกไฟล์ที่มีชื่อปลอดภัยและเป็นภาพที่รองรับ, ไม่เขียน entry ที่ไม่ปลอดภัยเลย และจำนวนที่ข้ามแต่ละเหตุผลเท่ากับจำนวนที่คาดจากโมเดลอ้างอิงที่เขียนแยกในเทสต์

**Validates: Requirements 4.1, 4.2, 4.7, 1.4**

### Property 2: layout เป็น label ถูกต้องและไม่ผสม

*For any* ชุด path ที่สุ่ม (ชื่อคลาสหลายภาษา, ความลึกต่างๆ, ไฟล์ซ่อน, `__MACOSX`, นามสกุลที่รองรับและไม่รองรับ, โฟลเดอร์ห่อชั้นเดียว), `parse_layout` SHALL ให้ label ของแต่ละภาพเท่ากับโฟลเดอร์ระดับแรก (หลังตัดโฟลเดอร์ห่อ) หรือ null ทั้งชุดเมื่ออยู่ที่รากทั้งหมด, ให้ error `image.mixed_layout` เมื่อมีทั้งสองแบบ, ไม่ให้ label ใดมีตัวคั่น path หรือว่าง, และจำนวนภาพที่รับรวมกับจำนวนที่ข้ามเท่ากับจำนวน path ที่ใส่เข้าไปเสมอ

**Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.9**

### Property 3: การแบ่งชุดไม่ทับซ้อนและครบทุกคลาส

*For any* จำนวนภาพต่อคลาส (ทุกคลาสมีอย่างน้อย 2 ภาพ, จำนวนคลาส 2 ถึง 30, `test_size` และ `val_size` ในช่วงที่อนุญาต) และ seed, `stratified_split` SHALL แบ่ง index เป็น train, validation, test ที่ไม่ซ้อนกันและรวมกันได้ครบทุก index ทุกคลาสมีภาพใน train และ test สัดส่วนของแต่ละคลาสในแต่ละชุดต่างจากสัดส่วนที่ขอไม่เกิน 1 ภาพ และการเรียกซ้ำด้วย seed เดิมและข้อมูลเดิมให้ผลเหมือนเดิมทุกประการ

**Validates: Requirements 7.3**

### Property 4: การเตรียมภาพให้ tensor ที่ใช้ได้เสมอ

*For any* ภาพที่ถูกต้องที่สุ่มขนาด 1x1 ถึง 600x600 และโหมดสี (`L`, `RGB`, `RGBA`, `P`, `CMYK`) และ `img_size` ที่อนุญาต, transform สำหรับประเมิน SHALL ให้ tensor รูปร่าง `(3, S, S)` ชนิด float32 ที่ทุกค่าเป็นจำนวนจำกัด (ไม่ใช่ NaN หรืออนันต์) และเรียกซ้ำกับภาพเดิมได้ผลเดิม

**Validates: Requirements 7.4, 10.3**

### Property 5: ผลทำนายเป็นความน่าจะเป็นที่เรียงถูกต้อง

*For any* เวกเตอร์ logits ที่สุ่ม (จำนวนคลาส 2 ถึง 200, ค่าตั้งแต่ -50 ถึง 50, รวมกรณีค่าเท่ากันทั้งหมด) และ `top_k` ที่ 1 ถึงมากกว่าจำนวนคลาส, ผลของฟังก์ชันทำนาย SHALL มีความน่าจะเป็นทุกตัวอยู่ระหว่าง 0 ถึง 1, ผลรวมของความน่าจะเป็นทั้งหมด (ก่อนตัด top-k) อยู่ในช่วง 1 ± 0.000001, รายการ top เรียงจากมากไปน้อย, จำนวนรายการเท่ากับ `min(top_k, จำนวนคลาส)` และ label ทุกตัวอยู่ในรายการคลาส

**Validates: Requirements 10.1, 10.2**

### Property 6: ไฟล์โมเดลที่ถูกแก้ไขถูกปฏิเสธก่อนอ่าน

*For any* bundle ขนาดเล็กที่สุ่ม (สถาปัตยกรรม `custom_cnn` ขนาดเล็ก, จำนวนคลาส 2 ถึง 10) ที่บันทึกแล้ว การแก้ไขหนึ่งไบต์ที่ตำแหน่งใดก็ได้, ตัดไฟล์ให้สั้นลง หรือต่อไบต์ท้ายไฟล์ SHALL ทำให้ `load_image_bundle` ปฏิเสธด้วย `training.model_corrupt` โดยยังไม่ได้เรียก `torch.load` และไฟล์ที่ไม่ถูกแก้ SHALL โหลดได้และให้ผลทำนายเท่ากับก่อนบันทึก

**Validates: Requirements 9.1, 9.2, 9.3**
