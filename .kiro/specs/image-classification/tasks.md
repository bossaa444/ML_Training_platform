# Implementation Plan: image-classification

## Overview

เพิ่มการจำแนกภาพ (PyTorch, transfer learning) บนโครงสร้างเดิม ทำจากฐานขึ้นไป: dependency และตาราง → นำเข้าชุดภาพ → เทรน → ทำนาย → ลบและสิทธิ์ → หน้าจอ → Docker และเอกสาร

กติกาการทำงาน (จาก `.kiro/steering/work-limits.md`): เขียนโค้ดและ test แล้วรัน ruff, mypy, pytest (backend) และ lint, svelte-check, vitest (frontend) เองและแก้ให้ผ่านในงานเดียวกัน ถ้าสิ่งเดียวกันลองเกิน 3 รอบ ให้หยุดและรายงาน ไม่รัน Docker หรือเปิดเบราว์เซอร์เอง (ผู้ใช้ทดสอบ) test ที่ต้องใช้ torch ใช้ `pytest.importorskip("torch")`

## Tasks

- [ ] 1. พื้นฐาน
  - [x] 1.1 dependency และ settings
    - เพิ่ม extra `vision` (torch, torchvision, pillow) ใน `backend/pyproject.toml`, เพิ่ม `pillow` ใน dev, mypy override สำหรับ `torch`/`torchvision` ถ้าจำเป็น ตรวจเวอร์ชันที่รองรับ Python 3.11 และ CUDA ของเครื่องจากเอกสารทางการก่อนตรึง (ค้นเว็บ)
    - เพิ่ม settings `image_max_archive_bytes`, `image_max_uncompressed_bytes`, `image_max_files`, `image_max_pixels`, `predict_image_max_bytes`, `image_workers` (env `MLTP_*` ตาม design)
    - สร้าง `mltp/vision/__init__.py` และ `vision/runtime.py` (`require_torch()` ที่ raise `TrainError("training.library_missing")`, `torch_info()` อ่านจาก `importlib.metadata`)
    - ติดตั้ง extra ในเครื่อง dev ให้ผู้ใช้ถ้ายังไม่มี (ถ้า pip ติดตั้ง CUDA build ไม่ได้อัตโนมัติ ให้ใช้ CPU build เพื่อทดสอบ แล้วรายงานคำสั่งสำหรับ CUDA build)
    - _Requirements: 14.1, 14.2, 16.1_
  - [x] 1.2 migration 0009 และชนิดของ dataset
    - migration `0009_image_datasets.py`: `datasets.kind` (CHECK `table`/`image`, ค่าเดิม `table`), อัปเดต `datasets/tables.py`
    - `DatasetService.create_upload(..., kind="table")`, `kind` ใน `DatasetOut`/`DatasetDetail`/รายการ
    - ตรวจว่า `runs.task` หรือ schema ใดมี CHECK/enum ที่ต้องเพิ่ม `image_classification` (อ่านโค้ดและ migration 0005) และแก้ถ้าจำเป็น
    - _Requirements: 5.1_
  - [x] 1.3 test ของ migration 0009
    - ฐานข้อมูลที่ revision 0008 มี dataset อยู่แล้ว → 0009 ได้ `kind='table'` ทุกแถว, downgrade แล้ว upgrade ซ้ำได้
    - _Requirements: 5.1_

- [ ] 2. นำเข้าชุดภาพ
  - [x] 2.1 `vision/layout.py` (`parse_layout`)
    - ฟังก์ชันบริสุทธิ์ตาม design: label จากโฟลเดอร์ระดับแรก, ตัดโฟลเดอร์ห่อ, flat layout, ข้ามไฟล์ซ่อน/`__MACOSX`/ไม่รองรับ, `image.mixed_layout`, กฎคลาสขั้นต่ำ (`too_few_classes`, `class_too_small`, `no_images` ผ่านฟังก์ชันตรวจแยก `check_minimums`)
    - _Requirements: 3.1-3.9_
  - [x] 2.2 property test ของ layout
    - **Property 2: layout เป็น label ถูกต้องและไม่ผสม**
    - **Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.9**
  - [x] 2.3 `vision/archive.py` (อ่าน zip อย่างปลอดภัย)
    - iterator ของ entry พร้อมการปฏิเสธชื่อ/ symlink / เข้ารหัส, ตรวจจำนวนและขนาดสะสม (นับจริงตอนอ่าน), ฟังก์ชันตั้งชื่อไฟล์ปลายทางเองและเขียนเฉพาะใต้โฟลเดอร์ปลายทาง
    - _Requirements: 1.3, 4.1, 4.2, 4.3, 4.4_
  - [x] 2.4 property test และ unit test ของ archive
    - **Property 1: การแตก zip ปลอดภัยและไม่เสียไฟล์ที่ดี**
    - **Validates: Requirements 4.1, 4.2, 4.7, 1.4**
    - unit: zip เสีย, zip เข้ารหัส, zip bomb (entry ประกาศเล็กแต่จริงใหญ่), เกินจำนวนไฟล์
  - [x] 2.5 `vision/images.py` (ตรวจภาพด้วย Pillow)
    - `inspect(fileobj, max_pixels)` คืน `(format, width, height)` หรือเหตุผลที่ข้าม (`corrupt`, `too_large`, `unsupported`), ตั้ง `MAX_IMAGE_PIXELS` แบบปลอดภัยต่อ thread/process, จับ `DecompressionBombError`
    - unit test: ภาพโหมด L/P/RGBA/CMYK, ภาพเสีย, ไฟล์ข้อความนามสกุล `.jpg`, ภาพเกินพิกเซล
    - _Requirements: 4.5, 4.6_
  - [x] 2.6 job `ingest_images`
    - `vision/ingest.py` ตาม design (zip และ folder, คัดลอกด้วยชื่อที่ตั้งเอง, Manifest Parquet แบบเป็นชุด, `mark_ready`, enqueue profile, ล้างไฟล์เมื่อผิดพลาดหรือยกเลิก, progress และ log), ลงทะเบียนใน `jobs/registry.py`
    - `connectors/files.py`: `resolve_folder` ที่ใช้ resolve-then-compare เดิม + `list_folders`
    - _Requirements: 1.4, 1.5, 1.6, 2.3, 2.4, 2.5, 3.x, 4.x_
  - [x] 2.7 endpoint นำเข้า
    - `POST /api/datasets/upload-images`, `POST /api/datasets/import-images`, `GET /api/files/folders`, ใช้ `guard.project(..., EDIT)` และ `project_id` บังคับ (422 `project.required`)
    - _Requirements: 1.1, 1.2, 2.1, 2.2, 2.3, 12.1_
  - [x] 2.8 profile ภาพ, endpoint ภาพ และการกั้น prepare
    - `vision/profile.py` + `profile_job` แตกกิ่งตาม `kind`; ตรวจ/ปรับ schema ของ profile endpoint ให้รับโปรไฟล์ภาพ
    - `GET /api/datasets/{id}/versions/{v}/image?path&size` (READ, ย่อด้วย Pillow, ตรวจ path ภายใต้ `images/`)
    - prepare/preview/save บนชุดภาพ → 409 `dataset.not_for_images`
    - _Requirements: 5.2, 5.3, 5.4, 5.5_
  - [x] 2.9 test ของการนำเข้า (integration)
    - zip ที่ถูกต้อง (labeled และ flat), ทุกรหัส error (`archive_invalid`, `mixed_layout`, `too_few_classes`, `class_too_small`, `no_images`, `too_many_files`, `archive_too_large`), นำเข้าโฟลเดอร์ (และ path นอก root ถูกปฏิเสธ), ยกเลิกแล้วไม่มีไฟล์ค้าง, ต้นทางถูกลบหลังนำเข้าแล้ว version ยังอยู่, endpoint ภาพ (thumb และ path ไม่อนุญาต), prepare ถูกปฏิเสธ
    - _Requirements: 1.x, 2.x, 3.x, 4.x, 5.x_

- [ ] 3. การเทรน
  - [x] 3.1 `vision/split.py` (`stratified_split`)
    - ฟังก์ชันบริสุทธิ์: train/val/test ที่ไม่ทับซ้อน ทุกคลาสอยู่ใน train และ test, ผลคงที่ตาม seed
    - _Requirements: 7.3_
  - [x] 3.2 property test ของ split
    - **Property 3: การแบ่งชุดไม่ทับซ้อนและครบทุกคลาส**
    - **Validates: Requirements 7.3**
  - [x] 3.3 `vision/data.py` (Dataset และ transform)
    - `ImageFolderDataset` (อ่านภาพทีละไฟล์ แปลงเป็น RGB), transform เทรน (มี augment ตามพารามิเตอร์) และประเมิน, mean/std ของ ImageNet, `build_loader`
    - _Requirements: 7.4, 10.3_
  - [x] 3.4 property test ของ transform
    - **Property 4: การเตรียมภาพให้ tensor ที่ใช้ได้เสมอ**
    - **Validates: Requirements 7.4, 10.3**
  - [x] 3.5 `vision/catalog.py` และพารามิเตอร์
    - โมเดล 5 ตัวตาม design, ชั้นสุดท้ายและโหมด `head_only`/`fine_tune`, ใช้ `ParamSpec` เดิม (เพิ่มชนิด bool ถ้ายังไม่มี), ปรับส่วน `image:` ของ `config/models.yaml` ให้ตรงกับ `ParamSpec` และมี loader ที่ปฏิเสธค่านอกช่วง, `GET /api/training/models?task=image_classification`
    - unit test ของ catalog/params (รหัส error ชุดเดียวกับตาราง)
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.7_
  - [x] 3.6 น้ำหนัก pretrained
    - `vision/weights.py` (`weights_path`, `load_pretrained` ด้วย `weights_only=True`, `training.pretrained_missing`), เพิ่มกลุ่ม `image-torch` ใน `scripts/download_pretrained.py` (URL และ hash ตาม torchvision, ตรวจ hash ก่อนย้ายเข้า `pretrained/torch/`, แสดงใน `--list`)
    - unit test: ไฟล์ขาด, hash ไม่ตรงถูกปฏิเสธ, ไฟล์ที่มีวัตถุ pickle ถูกปฏิเสธ
    - _Requirements: 6.5, 6.6, 14.4_
  - [x] 3.7 วงเทรนและ process ลูก
    - `vision/train.py`, `vision/child.py`, `ImageSpec`; ปรับ `training/runner.py` ให้รับโมดูลของ child; AMP บน CUDA; `gpu_fallback`; early stopping เก็บ epoch ที่ดีที่สุด; progress ต่อ batch และ log ต่อ epoch; สร้าง report ด้วย `evaluate.classification_report` + `history`
    - _Requirements: 7.4, 7.5, 7.7, 7.8, 7.9, 8.1-8.5, 16.3_
  - [x] 3.8 `vision/bundle.py`
    - `save_image_bundle` / `load_image_bundle` ตาม design (ตรวจ sha ก่อน, `weights_only=True`, ตรวจ arch/classes)
    - _Requirements: 9.1-9.4_
  - [x] 3.9 property test ของ bundle
    - **Property 6: ไฟล์โมเดลที่ถูกแก้ไขถูกปฏิเสธก่อนอ่าน**
    - **Validates: Requirements 9.1, 9.2, 9.3**
  - [x] 3.10 job `train_image` และการสร้าง run
    - `vision/train_job.py` ลงทะเบียนใน registry; แตกกิ่งใน `POST /api/runs` ตาม `datasets.kind` (`training.model_not_for_dataset`, `training.dataset_unlabeled`, `training.library_missing`, `training.pretrained_missing`); ข้อมูล torch/CUDA ใน `/api/training/system`; ปรับ housekeeping ถ้า path ของไฟล์ต่างกัน
    - _Requirements: 5.6, 6.5, 7.1, 7.2, 7.6, 7.10, 7.11, 14.3_
  - [x] 3.11 integration test การเทรน
    - ชุดภาพสังเคราะห์ (Pillow, 3 คลาสสีต่างกัน, ภาพละ 32x32) เทรน `custom_cnn` บน CPU 2 epoch ผ่าน API+worker: ได้ metrics ครบ, `report.history`, `model.pt` และ sha, ผลเทียบซ้ำด้วย seed เดิมได้ split เดิม; ยกเลิกแล้วไม่มี `model.pt`; ชุด unlabeled และชนิดไม่ตรงถูกปฏิเสธ; ไม่มีไฟล์น้ำหนักเมื่อ `pretrained=true` ได้ `training.pretrained_missing`; (ถ้ามีไฟล์น้ำหนักบนเครื่อง) เทรน `resnet18` แบบ `head_only` 1 epoch
    - _Requirements: 7.x, 8.x_

- [ ] 4. ทำนาย
  - [x] 4.1 serving รองรับโมเดลภาพ
    - `open_model` เลือก loader ตาม `task` ผ่าน `ModelCache` เดิม; `ModelOut` เพิ่ม `kind`, `classes`, `img_size`; ตัดสินใจอุปกรณ์ทำนายตามที่วัดได้
    - _Requirements: 10.6, 10.7_
  - [x] 4.2 `vision/predict.py` และ endpoint ภาพเดียว
    - `predict_image(bundle, image_bytes, top_k)`, `POST /api/models/{run_id}/predict-image` (`guard.run(READ)`, จำกัดขนาด, `image.too_large`, `image.unreadable`)
    - _Requirements: 10.1-10.5_
  - [x] 4.3 property test ของผลทำนาย
    - **Property 5: ผลทำนายเป็นความน่าจะเป็นที่เรียงถูกต้อง**
    - **Validates: Requirements 10.1, 10.2**
  - [x] 4.4 batch predict สำหรับชุดภาพ
    - `vision/predict_job.py` (`batch_predict_images`), ขยาย `POST /api/models/{run_id}/predict-batch` ให้รับ dataset ภาพ, ขยาย `GET /api/predictions/{job_id}/download` ให้รับชนิด job ใหม่, แถวที่อ่านไม่ได้เป็น error ไม่ล้มทั้งงาน, progress/cancel
    - _Requirements: 11.1-11.5_
  - [x] 4.5 test การทำนาย (integration)
    - ภาพเดียว (top-k, ภาพเสีย, ภาพใหญ่), batch บน dataset labeled และ flat, ไฟล์ผลมีคอลัมน์ตามกำหนด, ผลบน dataset เดียวกับที่เทรนได้ใกล้เคียงกับ metrics, viewer ทำนายภาพเดียวได้แต่ batch ได้ 403
    - _Requirements: 10.x, 11.x, 12.2_

- [ ] 5. ลบ สิทธิ์ และเก็บกวาด
  - [x] 5.1 housekeeping และ worker restart
    - ลบ dataset ภาพลบ `datasets/<id>/` ทั้งหมด (รวม `images/`), ลบ run ลบ `model.pt` และไฟล์ทำนาย, ปฏิเสธเมื่อมี job ค้าง (409), จัดการ import ที่ค้าง `processing` หลัง worker ตาย (ล้างไฟล์บางส่วน)
    - _Requirements: 13.1-13.4_
  - [x] 5.2 test สิทธิ์และการลบ
    - เพิ่ม endpoint ใหม่ทุกตัวเข้าตาราง owner/editor/viewer/คนนอก (ใน `test_access_matrix.py` หรือไฟล์คู่กัน), test ลบ dataset/run ภาพ และ test import ค้าง
    - _Requirements: 12.1-12.3, 13.1-13.4_

- [x] 6. Checkpoint backend
  - รัน ruff, mypy และ pytest ทั้งชุดให้ผ่าน แก้ที่พัง ถามผู้ใช้ถ้ามีคำถาม

- [ ] 7. Frontend
  - [ ] 7.1 API client, ชนิด และ i18n
    - `lib/api/datasets.ts`/`training.ts`/`serving.ts`: ฟังก์ชันตาม design, `Dataset.kind`, `predictImage`; คีย์ใหม่ใน `th/en/zh` (ข้อความหน้าจอ + รหัส error ใหม่ทุกตัว)
    - _Requirements: 15.1, 15.7_
  - [ ] 7.2 หน้า datasets: นำเข้า 3 ทาง
    - ตัวเลือก CSV / zip ภาพ / โฟลเดอร์บนเซิร์ฟเวอร์ (เลือกจาก `GET /api/files/folders`), ใช้ตัวแสดงความคืบหน้าเดิม, ซ่อนสำหรับ viewer
    - _Requirements: 15.1, 15.6_
  - [ ] 7.3 หน้า dataset ภาพ
    - `ImageProfile`, `ImageGallery` (แบ่งหน้า, thumbnail ผ่าน `imageUrl`), ตาราง Manifest ด้วย explorer เดิม, ซ่อนปุ่ม prepare
    - _Requirements: 15.2_
  - [ ] 7.4 ฟอร์มเทรนภาพ
    - โหลดโมเดลภาพจาก `/training/models?task=image_classification`, ฟอร์มพารามิเตอร์ด้วย `ParamField`, ตัวเลือกอุปกรณ์, ข้อความเตือน CPU ช้า, แสดง `training.pretrained_missing` พร้อมคำสั่ง
    - _Requirements: 15.3_
  - [ ] 7.5 หน้าผล run ภาพ
    - `HistoryChart` ของ loss และ accuracy ต่อ epoch ใช้ร่วมกับ metrics/matrix/per-class เดิม, หน้า compare แสดง run ภาพได้
    - _Requirements: 8.6, 15.4_
  - [ ] 7.6 หน้า predict ภาพ
    - วาง/เลือกไฟล์, ตัวอย่างภาพ, แถบความน่าจะเป็น top-k, ฟอร์ม batch เลือก dataset ภาพและรูปแบบผลลัพธ์, ลิงก์ดาวน์โหลดผล
    - _Requirements: 15.5_
  - [ ] 7.7 vitest
    - ตัวเลือกนำเข้า, หน้า dataset ภาพ (class table, gallery, ไม่มีปุ่ม prepare), ฟอร์มเทรนภาพ, แผนภูมิ history, หน้า predict (วางไฟล์ → แถบความน่าจะเป็น), viewer ไม่เห็นปุ่มแก้ไข, ข้อความ error ใหม่, ปรับ test เดิมที่กระทบ
    - รัน prettier, lint, svelte-check, vitest ทั้งชุด และ build
    - _Requirements: 15.1-15.7_

- [ ] 8. Docker และเอกสาร
  - [ ] 8.1 Dockerfile และ compose
    - `ARG TORCH_INDEX` (ค่าเริ่มต้น CPU), ติดตั้ง extra `vision`, `docker-compose.gpu.yml` ตั้ง index ของ CUDA และคำอธิบาย (ไม่รัน Docker เอง ผู้ใช้ทดสอบ)
    - _Requirements: 14.5_
  - [ ] 8.2 README และ architecture
    - ส่วนชุดภาพ: โครงสร้างโฟลเดอร์/zip, ขีดจำกัดและ settings, วิธีติดตั้ง extra และน้ำหนัก, ใช้ GPU, ขั้นตอนในหน้าเว็บ, ข้อจำกัด (ไม่มี Grad-CAM/YOLO); อัปเดต `docs/architecture.md` และบรรทัด "v1 รองรับข้อมูลตารางเท่านั้น"
    - _Requirements: 14.6_

- [ ] 9. Checkpoint สุดท้าย
  - รัน backend และ frontend checks ทั้งชุดให้ผ่าน แล้วส่งมอบให้ผู้ใช้ทดสอบเอง: เทรนบน GPU จริงกับชุดภาพจริง, นำเข้า zip และโฟลเดอร์ขนาดใหญ่, ทำนายภาพ, Docker build ทั้ง CPU และ GPU, หน้าตาในเบราว์เซอร์ (สามบัญชี role)

## Notes

- ไม่มี task ที่เป็น optional เพราะส่วนความปลอดภัยของไฟล์ (zip, โมเดล) ต้องมี test ครบ
- Property test ใช้ Hypothesis อย่างน้อย 100 ตัวอย่างต่อ property ติด tag `# Feature: image-classification, Property N`
- test ที่ใช้ torch ใช้ `pytest.importorskip("torch")` เพื่อให้ชุดทดสอบทั้งหมดรันได้เมื่อไม่ได้ติดตั้ง extra
- ก่อนอัปเกรดฐานข้อมูลจริง สำรองด้วย `python -m mltp.housekeeping.backup`

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "2.1", "2.3", "2.5", "3.1", "3.3", "3.5"] },
    { "id": 2, "tasks": ["1.3", "2.2", "2.4", "3.2", "3.4", "3.6", "3.8"] },
    { "id": 3, "tasks": ["2.6", "3.7", "3.9"] },
    { "id": 4, "tasks": ["2.7", "3.10"] },
    { "id": 5, "tasks": ["2.8", "3.11", "4.1"] },
    { "id": 6, "tasks": ["2.9", "4.2", "4.4"] },
    { "id": 7, "tasks": ["4.3", "4.5", "5.1"] },
    { "id": 8, "tasks": ["5.2"] },
    { "id": 9, "tasks": ["6"] },
    { "id": 10, "tasks": ["7.1", "8.1"] },
    { "id": 11, "tasks": ["7.2", "7.3", "7.4"] },
    { "id": 12, "tasks": ["7.5", "7.6"] },
    { "id": 13, "tasks": ["7.7", "8.2"] },
    { "id": 14, "tasks": ["9"] }
  ]
}
```
