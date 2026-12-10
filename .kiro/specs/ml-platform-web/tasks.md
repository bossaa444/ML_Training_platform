# Implementation Plan: ML Training Platform (Web App, v1 Tabular)

หมายเหตุ Impeccable: ไม่มี design hook อัตโนมัติสำหรับ Kiro หลังแก้ไฟล์ UI ทุกครั้งให้รัน `.kiro/skills/impeccable/scripts/impeccable.cmd detect --json --changed` เอง\n\nEnvironment notes: Windows + PowerShell (บล็อกสคริปต์ `.ps1` ให้ใช้ `cmd /c`), Node อยู่ที่
`E:\nocodb-mysql\nodejs.22.22.2_LTS\` ไม่อยู่ใน PATH, Python 3.11.8, output ของ terminal มักหาย ให้ redirect ลงไฟล์ log แล้วอ่านไฟล์

- [x] 1. จัดโครงสร้างโปรเจคและแก้ `.gitignore` (เสร็จ, branch `refactor/structure`, ยังไม่ commit)
  - [x] 1.1 สร้าง branch `refactor/structure`
  - [x] 1.2 ย้ายแอปเดิมไป `legacy/streamlit/` (app, modules, utils, model_guide, .streamlit, requirements, Dockerfile, compose, .env.example) ด้วย `git mv`
  - [x] 1.3 ย้ายตัวอย่างไป `samples/{images,audio,signal}` และคู่มือไป `docs/guides/`
  - [x] 1.4 เลิก track โมเดล pretrained แล้วย้ายไป `pretrained/{image,yolo}`
  - [x] 1.5 เขียน `.gitignore`, `.dockerignore`, `.editorconfig`, `.pre-commit-config.yaml` ใหม่
  - [x] 1.6 คัดลอก `config/models.yaml` สำหรับระบบใหม่ และแก้ path pretrained ใน `legacy/streamlit/modules/{object_detection,image_model}.py`
  - [x] 1.7 เขียน `scripts/download_pretrained.py` (แก้ bug ของ argparse แล้ว แต่ยังไม่ได้ทดสอบรันซ้ำ)
  - [x] 1.8 ทดสอบ `python scripts/download_pretrained.py --list`
  - [x] 1.9 ลบ `package.json`, `package-lock.json`, `node_modules/` ที่ root หลังยืนยันว่า launcher `impeccable.cmd engine-probe` ทำงานได้เอง (ยืนยันแล้ว: engine อยู่ที่ `~/.impeccable/bin/0.1.36/`)
  - [x] 1.10 ลบ `.cursor/` (พบว่า hook ของ Impeccable ต่อสายไว้ที่ `.cursor` ที่เดียว Kiro ไม่มี hook อัตโนมัติ ดูหมายเหตุด้านล่าง)
  - [x] 1.11 เขียน `docs/architecture.md` (โครงสร้างและ conventions) และอัปเดต `README.md`
  - [x] 1.12 ลบ `scripts/_task1_move.ps1` (สคริปต์ชั่วคราว)
  - [x] 1.13 ตรวจ path config ของ legacy (ชี้ `legacy/streamlit/config/` ถูกต้องอยู่แล้ว ไม่ต้องแก้)
  - [x] 1.14 rebuild graphify ด้วย `graphify update . --force` (2,064 nodes, 127 communities)
  - [x] 1.15 ตรวจ: `streamlit run legacy/streamlit/app.py` เปิดได้ (ถ้ามี dependency) และ `git check-ignore` ยืนยัน `frontend/src/lib/x.ts`, `frontend/package.json` ไม่ถูก ignore แต่ `data/x`, `pretrained/x` ถูก ignore
  - _Requirements: 11.1, 11.6, 11.7_

- [ ] 2. โครงโปรเจคใหม่ + ระบบทดสอบ + Docker
  - [x] 2.1 สร้าง FastAPI app factory, `pydantic-settings`, `/api/health`, pytest, ruff, mypy (ผ่านแล้ว: ruff, format, mypy 8 ไฟล์, pytest 7 เทส)
  - [x] 2.2 ให้ FastAPI เสิร์ฟไฟล์ build ของ frontend พร้อม fallback ไป `index.html` และกัน path traversal
  - [x] 2.3 สร้าง SvelteKit (kit 3.x, svelte 5) + TS + adapter-static + vitest + eslint + prettier + svelte-check
    - หมายเหตุ: SvelteKit 3 ลบ `$lib` ให้ใช้ `#lib` (กำหนดใน `imports` ของ package.json) และเก็บ config ไว้ใน `vite.config.ts` ไม่มี `svelte.config.js`
  - [x] 2.4 รัน format, lint, check, test, build ของ frontend ให้ผ่าน (prettier+eslint, svelte-check 0 error, vitest 3/3, build สำเร็จ)
  - [x] 2.4b ทดสอบรวม: FastAPI เสิร์ฟ `frontend/build` จริง (`/`, route ฝั่ง client, asset, `/api/health`, `/api/*` 404 ถูกต้อง)
  - [x] 2.5 เขียน `deploy/Dockerfile` (multi-stage: node:22-slim build แล้ว python:3.11-slim), `docker-compose.yml`, `docker-compose.gpu.yml`, `.env.example`
  - [x] 2.6 เพิ่ม `scripts/dev.ps1` และ `dev.sh`
  - [ ] 2.7 ทดสอบ build image และ `docker compose up` แล้วเปิด `/api/health` กับหน้าเว็บ (เลื่อนไปทำรวมตอน Task 13 ตามที่ผู้ใช้สั่ง ตอนนี้ `docker compose config` ผ่านแล้ว)
  - [x] 2.8 ลบ log และสคริปต์ชั่วคราว (`scripts/_*`, `*_check*.log`, `frontend_create.log`) แล้ว commit
  - Tests: pytest สำหรับ health, vitest สำหรับ component แสดงสถานะ
  - Demo: `docker compose -f deploy/docker-compose.yml up` แล้วหน้าเว็บแสดงว่า API พร้อมใช้งาน
  - _Requirements: 10.1, 10.2, 10.3, 11.5_

- [ ] 3. /impeccable init + design direction + app shell 3 ภาษา
  - [x] 3.1 `/impeccable init`: เขียน `PRODUCT.md` จาก requirements และคำตอบของผู้ใช้ (ผู้ใช้ = ทีมพัฒนาและทีมข้อมูลในโรงงาน, ตำแหน่ง = ทางเลือกสำหรับทีมที่ใช้ซอฟต์แวร์สำเร็จรูปไม่ได้) doctor ไม่มี finding
  - [x] 3.2 shape app shell: สัมภาษณ์ผู้ใช้ (Operate mode) แล้วยืนยัน brief
  - [x] 3.3 กำหนดโลกภาพผ่าน `concept-seed`: ผู้ใช้เลือกทิศทาง "รหัสสีสายไฟ" บันทึก direction contract ที่ `.impeccable/surfaces/`
  - [x] 3.4 สร้าง `tokens.css`, app shell (เมนูซ้ายย่อได้ + แถบบน), i18n 3 ภาษา (th/en/zh) พร้อมเทส key ครบเท่ากัน, ธีมสว่าง/มืด, ฟอนต์ Noto Sans (ไทย/จีน/ละติน) รวมในแอป, route ว่าง 5 หน้า, คอมโพเนนต์ IdBand และหน้า `/design`
  - [x] 3.5 ตรวจ: lint, svelte-check 0 error, vitest 28/28, build, `impeccable detect` ไม่พบ finding, contrast ผ่านทั้งสองธีม (คำนวณ), ถ่ายภาพจริง 1440x900 และ 1024x768 (แก้บั๊กชื่อยาวล้นคอลัมน์ที่พบจากภาพ)
  - [x] 3.6 เขียน `DESIGN.md` + `.impeccable/design.json` จากโค้ดจริง
  - [ ] 3.7 ยังไม่ได้ตรวจ: ธีมมืดแบบเห็นภาพ, เมนูตอนย่อ, ภาษาอังกฤษ/จีนแบบเห็นภาพ, การใช้งานด้วยแป้นพิมพ์ และ finish reviewer (Kiro ไม่มี subagent `impeccable-finish-reviewer`) ให้ทำ `/impeccable critique` และ `audit` ตอน Task 13
  - [ ] 3.8 รอผู้ใช้ตัดสินใจ: ย่อ DESIGN.md (9.5 KB เหลือ 4 KB) ด้วย `impeccable design-compact --write`
  - (หมายเหตุ) หน้า `/design` เป็นหน้าตัวอย่างของระบบดีไซน์ ไม่อยู่ในเมนู ควรซ่อนหรือจำกัดเฉพาะโหมดพัฒนาก่อนส่งมอบ (Task 13)
  - (รายละเอียดเดิม) รัน `impeccable context` แล้วทำ `/impeccable init` โดยใช้ requirements เป็นหลักฐาน ถามผู้ใช้เฉพาะเรื่องที่ขาด (ผู้ใช้หลัก, จุดต่างของผลิตภัณฑ์, ข้อจำกัด)
  - `/impeccable shape` app shell (เมนูด้านข้าง, header, ตัวเลือกภาษา, ธีมสว่าง/มืด) และสร้าง `tokens.css`
  - ทำ i18n จาก JSON โดยใช้ข้อความจาก `legacy/streamlit/utils/languages.py` และใส่ route ว่างสำหรับ Datasets, Experiments, Connectors, Jobs, System
  - Tests: key ครบทั้ง 3 ภาษา, จำภาษาใน localStorage
  - Demo: สลับภาษาและธีมได้ ไม่มี finding ค้างจาก design hook
  - _Requirements: 9.1, 9.2, 9.4, 9.5_

- [ ] 4. ระบบคิวงานเบื้องหลัง + progress realtime
  - [x] 4.1 backend: ตาราง `jobs` + Alembic (อยู่ใน `src/mltp/migrations/` เพื่อให้ติดไปกับ Docker image), `JobService` (claim แบบ atomic ด้วย UPDATE เดียว, cancel, recover_stale), worker แยก process, SSE, API `/api/jobs`
  - [x] 4.2 ตรวจ backend: ruff, mypy 24 ไฟล์, pytest 45/45 (รวมเทส 8 thread แย่งงาน 40 งานไม่ซ้ำ, จำกัด 2 งานพร้อมกัน, ยกเลิกกลางงาน, กู้งานค้าง, ลำดับ SSE)
  - [x] 4.3 frontend: API client, ตัวนับงานบนแถบบน (poll ทุก 5 วิ หยุดเมื่อซ่อนแท็บ), หน้า Jobs (ตาราง + แผงรายละเอียด + log สด), StatusBadge/ProgressBar, ข้อความ 3 ภาษา
  - [x] 4.4 ตรวจ frontend: lint, svelte-check 0/0, vitest 64/64, build, `impeccable detect` ไม่พบ finding
  - [x] 4.5 ทดสอบ e2e ด้วย process จริง (API + worker แยกกัน ไม่มี mock): งานรอคิวเมื่อไม่มี worker, ปิด SSE ตอนงานทำไป 33% งานยังรันต่อจนสำเร็จ, ฆ่า worker กลางงานแล้ว worker ใหม่ตั้งงานเป็น failed (`job.worker_restarted`) และคิวที่เหลือทำต่อ, ยกเลิกงานรอคิวและงานที่รันอยู่
  - [x] 4.6 deploy: เพิ่ม service `worker` ใน `docker-compose.yml` (image เดียวกัน, volume `data/` ร่วมกัน) และย้ายการจอง GPU ไปที่ worker (ยังไม่ได้ทดสอบ รอ Task 13)
  - [x] 4.7 ถ่ายภาพหน้า Jobs จริงทุกสถานะ (1440x900, 1024x768) จาก API + worker จริง พบและแก้ 3 จุด: หัวคอลัมน์เวลาไม่ชิดขวาตามตัวเลข, งานที่ยกเลิกตอนรอคิวแสดงแถบ 0% ทั้งที่ไม่เคยเริ่ม (แก้แล้ว ตรวจจากภาพ), แผงรายละเอียดอยู่ใต้ตารางที่จอแคบ (เพิ่มการเลื่อนเข้าจอเมื่อเลือกแถว ยังไม่ได้ตรวจจริงเพราะภาพนิ่งและ jsdom แสดงการเลื่อนไม่ได้)
  - [ ] 4.8 ยังไม่ได้ตรวจ: หน้า Jobs ในธีมมืด/ภาษาอังกฤษ/จีน แบบเห็นภาพ, แผงรายละเอียดที่มี log ยาว, การเลื่อนแผงที่จอแคบ, ใช้งานด้วยแป้นพิมพ์ (ทำใน `/impeccable critique` + `audit` ตอน Task 13)
  - (หมายเหตุ) worker รันงานด้วย thread ไม่ใช่ process: ยกเลิกได้เฉพาะที่ handler เรียก `ctx.progress()`/`ctx.sleep()` งานฝึกโมเดลใน Task 8 ต้องเรียกเช็คยกเลิกเป็นระยะ หรือแยก subprocess เอง
  - (หมายเหตุ) `recover_stale` สมมติว่ามี worker ตัวเดียว (ระบุไว้ใน compose แล้ว)
  - ตาราง `jobs` ผ่าน Alembic, worker แยก process ดึงงานแบบ atomic, ตั้งจำนวนงานพร้อมกันได้ (ค่าเริ่มต้น 1)
  - ยกเลิกงานได้, กู้งานค้างตอน worker เริ่มใหม่, SSE `/api/jobs/{id}/events`, หน้า Jobs (shape ก่อน), งานตัวอย่าง `sleep`
  - Tests: ไม่ดึงงานซ้ำ, ยกเลิกได้, กู้งานค้างได้, ลำดับ event ของ SSE ถูกต้อง
  - Demo: progress วิ่ง ปิดแท็บแล้วเปิดใหม่งานยังรันต่อ และยกเลิกได้
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

- [ ] 5. อัปโหลด CSV แบบ streaming เป็น Parquet
  - [x] 5.1 backend: `POST /api/datasets/upload` รับไฟล์เป็น request body เขียนลงดิสก์เป็นท่อน (หน่วยความจำคงที่), ตรวจนามสกุล/ขนาดสูงสุด/ที่ว่างดิสก์/เนื้อหาไม่ใช่ข้อความ, งาน `ingest_csv` ผ่านคิว, ตาราง `datasets` + `dataset_versions` (migration 0002), `GET /api/datasets[/{id}]`
  - [x] 5.2 encoding: ตรวจและแปลง UTF-8/UTF-8-BOM/UTF-16/cp874 (ไทย)/GB18030 (จีน)/Latin-1 เองแบบเป็นท่อน เพราะ DuckDB อ่าน cp874 กับ GB18030 ต้องโหลดส่วนเสริมจากอินเทอร์เน็ต; ผู้ใช้เลือก encoding เองได้ถ้าเดาผิด
  - [x] 5.3 DuckDB สู่ Parquet (zstd) พร้อมเพดาน RAM และ progress จริงผ่าน `query_progress`; ยกเลิกกลางทางได้ (`interrupt`); ถ้าเดาชนิดล้มจะลองใหม่แบบทุกคอลัมน์เป็นข้อความและแจ้งผู้ใช้
  - [x] 5.4 ตรวจ: ruff, mypy 34 ไฟล์, pytest 117/117 (รวมรับไฟล์ 200 MB ด้วยหน่วยความจำ < 16 MB, แปลง 1.5 ล้านแถวใต้เพดาน 256 MB, ยกเลิกกลางแปลง, ไทย/จีน/UTF-16, ไฟล์ผิดรูป, งานตายแล้วสถานะไม่ค้าง)
  - (พบจากการตรวจ) DuckDB 2.0 ไม่ล้มกับไฟล์ที่แถวมีจำนวนฟิลด์ไม่เท่ากัน แต่อ่านเป็นคอลัมน์เดียวชื่อ `a,b,c` แล้วรายงานว่าสำเร็จ ข้อมูลเสียความหมาย จึงเพิ่มกฎปฏิเสธผลที่เป็นคอลัมน์เดียวที่ชื่อมีตัวคั่น (ไม่บังคับตัวคั่น `,` เพราะจะทำให้ไฟล์ `;` / tab ซึ่งพบมากในโรงงานพัง)
  - (พบจากการ e2e หน้าเว็บ) ไฟล์ที่ 2 แถวแรกมีจำนวนฟิลด์ไม่เท่ากัน ทำให้ sniffer ของ DuckDB ทิ้งแถวเงียบ ๆ (ได้ 1 แถวจาก 3) จึงเพิ่มกฎ: ถ้าแถวที่อ่านได้น้อยกว่าครึ่งของจำนวนบรรทัดข้อมูล ให้ปฏิเสธเป็น `dataset.csv_invalid` (เป็น heuristic ไม่ใช่การรับประกันว่าไม่มีแถวหาย)
  - [x] 5.5 ทดสอบ e2e process จริงกับ CSV 5 ล้านแถว (351 MB นำเข้า 2.4 วินาที, RAM API 82→86 MB, worker สูงสุด 200 MB)
  - [x] 5.6 frontend: หน้ารายการ dataset + อัปโหลด (UploadQueue ทีละไฟล์, ลากวาง, ตัวเลือก encoding, ยกเลิก, แปลข้อผิดพลาด) ตรวจ: format/lint/svelte-check/build สะอาด, vitest 119/119, detect `[]`, e2e process จริงอัปโหลด 4 ไฟล์ (UTF-8, cp874 ไทย, ไฟล์ผิดรูป, 400,000 แถว) แล้วดูภาพ 1440 และ 1024 px
  - ยังไม่ได้ตรวจ: สถานะกำลังอัปโหลดและแถบ progress ในเบราว์เซอร์จริง (ครอบคลุมด้วย unit test เท่านั้น), ธีมมืด, ภาษาอังกฤษ/จีนบนหน้านี้, ไฟล์ระดับสิบ GB
  - อัปโหลดเป็นท่อน, จำกัดขนาด, ตรวจนามสกุลและเนื้อหา
  - งาน ingest ใช้ DuckDB `read_csv` เขียน Parquet พร้อม schema และจำนวนแถว
  - ตาราง `datasets` และ `dataset_versions`, หน้ารายการ dataset และหน้าอัปโหลด
  - Tests: CSV 1 ล้านแถวใช้ RAM ต่ำกว่าเพดาน, encoding ไทย (UTF-8, cp874), CSV เสียได้ error ที่อ่านเข้าใจ
  - Demo: อัปโหลด CSV ใหญ่ เห็น progress แล้ว dataset ขึ้นในรายการ
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6_

- [x] 6. Dataset explorer (preview, profile, charts)
  - [x] 6.1 backend: `GET /api/datasets/{id}/versions/{v}/rows` (แบ่งหน้า, เรียง, กรองแบบ JSON ที่ตรวจกับรายชื่อคอลัมน์ ค่าส่งเป็น parameter ชนิดคอลัมน์ผ่าน CAST, เพดาน 500 แถว/หน้า, timeout 20 วินาที) และ migration 0003 เก็บ profile
  - [x] 6.2 backend: งาน `profile_dataset` (นับ/ว่าง/distinct/min/max/mean/std/quartile, histogram 20 ช่อง, ค่าที่พบบ่อย, correlation สูงสุด 30 คอลัมน์ตัวเลข) ต่อคิวเองหลังนำเข้าเสร็จ; `POST .../profile` สั่งคำนวณใหม่ได้; ไม่เกิน 5 ล้านแถวคำนวณแบบ exact เกินนั้นเป็นค่าประมาณและแจ้งในหน้า
  - [x] 6.3 frontend: หน้า `/datasets/[id]` แท็บ "ข้อมูล" (ตาราง virtual scroll, เรียงที่หัวคอลัมน์, ตัวกรองหลายเงื่อนไข) และ "สรุปคอลัมน์" (ตารางคอลัมน์ + แผงรายละเอียด + correlation); กราฟเป็น SVG/HTML เอง ไม่ใช้ ECharts (ดูหมายเหตุ)
  - (หมายเหตุ) ไม่ใช้ ECharts ใน task นี้: histogram, แท่งค่าที่พบบ่อยและ heatmap เป็น SVG/HTML ธรรมดา เบากว่ามากและทำงานออฟไลน์; ถ้า task เทรนต้องใช้กราฟเส้น (loss curve) ค่อยตัดสินใจเรื่อง ECharts ตอนนั้น
  - (หมายเหตุ) ทดสอบ profile เทียบกับโมดูล `statistics` ของ Python แทน pandas เพราะ backend ไม่มี pandas เป็น dependency
  - (พบจากการ e2e 1 ล้านแถว) task 5 ตั้ง `preserve_insertion_order=false` ทำให้ Parquet สลับลำดับแถวไม่ตรงกับ CSV (แถวแรกกลายเป็น id 116995) ซึ่งทำลายลำดับเวลาของ log โรงงาน จึงแก้เป็น true และเพิ่มเทสต์ตรวจลำดับ
  - preview แบบแบ่งหน้า เรียงและกรองได้ด้วย DuckDB ที่ใช้ parameter
  - งาน profile (ชนิด, ค่าว่าง, distinct, min/max/mean, histogram, ค่าที่พบบ่อย, correlation)
  - ตาราง virtual scroll, แผงสรุปคอลัมน์, ECharts (shape ก่อน)
  - Tests: profile ตรงกับ pandas บนข้อมูลเล็ก, ปฏิเสธค่ากรองอันตราย, ตอบทันเวลาบนข้อมูล 1 ล้านแถว
  - Demo: เลื่อนดูข้อมูล 1 ล้านแถวได้ลื่น กรองเรียงได้ และดูกราฟการกระจายได้
  - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [x] 7. Data preparation recipes
  - [x] 7.1 backend: recipe เป็น JSON (6 ขั้นตอน: ลบคอลัมน์, เปลี่ยนชนิด, เติมค่าว่าง [ค่า/mean/median/แถวก่อนหน้า], กรอง, ลบแถวซ้ำ, สูตร) คอมไพล์เป็น SQL แบบ CTE ต่อกัน ชื่อคอลัมน์ถูก quote ค่าทั้งหมดเป็น parameter; ภาษาสูตรเขียนเอง (ตัวเลข, ข้อความ, `[ชื่อคอลัมน์]`, `+ - * / %`, ABS/ROUND/LOWER/UPPER/TRIM/LENGTH/CONCAT) แปลงเป็น SQL เองไม่ส่งข้อความสูตรให้ฐานข้อมูล
  - [x] 7.2 backend: `POST .../prepare/preview` (ผลหลังขั้นตอนที่ n, จำนวนแถว, คอลัมน์ก่อนแต่ละขั้นตอน, ขั้นตอนแรกที่ผิดพร้อมเหตุผล), `POST .../prepare` สร้าง dataset version ใหม่ผ่านงาน `apply_recipe` (ไม่แตะ version เดิม, ยกเลิกได้, ล้มเหลวแล้วไม่ทิ้งไฟล์), `GET /api/datasets/recipes` สำหรับคัดลอก recipe ไปใช้กับ dataset อื่น; migration 0004 (`source_version`, `recipe`)
  - [x] 7.3 frontend: หน้า `/datasets/[id]/prepare` (ซ้าย: รายการขั้นตอนเพิ่ม/แก้/สลับ/ลบ/คัดลอกจาก dataset อื่น, ขวา: ตัวอย่างผลหลังขั้นตอนที่เลือก 100 แถว, ปุ่มบันทึกเป็นเวอร์ชันใหม่), หน้า dataset เลือกดูเวอร์ชันได้ (`?v=`) และมีปุ่ม "เตรียมข้อมูล"
  - [x] 7.4 ตรวจ: ruff, mypy 43 ไฟล์, pytest 256/256; format, lint, svelte-check, build, vitest 207/207, `detect` `[]`
  - [x] 7.5 e2e process จริง CSV 1,001,000 แถวที่สกปรก (ค่า "N/A", ค่าว่าง, แถวซ้ำ, ช่องว่างเกิน): preview ทุกขั้นตอน 0.1–0.8 วินาที, บันทึก v2 ใน 1.2 วินาที (900,337 แถว), v3 จาก recipe เดิมได้ตารางเหมือน v2 ทุกแถวและลำดับเดียวกัน, v1 ยังอยู่ครบ, RAM สูงสุด worker 382 MB, API 367 MB
  - (พบจากการทดสอบ) การเติมค่าเฉลี่ยด้วย `avg() OVER ()` ได้ทศนิยมหลักสุดท้ายต่างกันในแต่ละรัน (ขึ้นกับลำดับ thread) ซึ่งผิดข้อ 3.3 จึงเปลี่ยนเป็นรวมค่าตามลำดับแถว (`avg(x ORDER BY __rn)`) และมีเทสต์รัน 4 ครั้งบน 1 ล้านแถวต้องได้ค่าเดียวกัน
  - (หมายเหตุ) การแสดงตัวเลขทศนิยมในตารางตัดเหลือ 12 หลักนัยสำคัญเพื่อไม่ให้เห็น `127.56200000000001`; tooltip ยังเห็นค่าเต็ม
  - ยังไม่ได้ตรวจ: ปุ่มบันทึกและการเปลี่ยนหน้าไปเวอร์ชันใหม่ในเบราว์เซอร์จริง (ครอบคลุมด้วย unit test), ธีมมืด, อังกฤษ/จีน, เลื่อนลำดับขั้นตอนด้วยเมาส์จริง; ตัวกรอง "มีคำว่า" ไม่สนตัวพิมพ์เล็กใหญ่; เปลี่ยนชนิดที่แปลงไม่ได้จะกลายเป็นค่าว่างโดยไม่นับจำนวน (แจ้งในหน้าแก้ไขแล้ว)
  - ขั้นตอน: ลบคอลัมน์, เปลี่ยนชนิด, เติมค่าว่าง, กรอง, ลบแถวซ้ำ, สูตรแบบจำกัด แปลงเป็น SQL แบบ lazy
  - preview ทีละขั้น, บันทึกเป็น version ใหม่ผ่านงานเบื้องหลัง, recipe JSON นำไปใช้ซ้ำได้
  - Tests: แต่ละขั้นตอน, ผลเหมือนเดิมทุกครั้ง, ไม่ทับ version เดิม
  - Demo: แก้ข้อมูลแล้วเห็น preview และบันทึกได้ version 2
  - _Requirements: 3.1, 3.2, 3.3_

- [x] 8. แกนการเทรน (backend)
  - [x] 8.1 รายการโมเดล 17 ตัว (scikit-learn, XGBoost, LightGBM, CatBoost และ MLP ของ sklearn แทน Keras) พร้อมคำอธิบายพารามิเตอร์ ช่วงค่า และค่าเริ่มต้นจาก `config/models.yaml` (ค่าในไฟล์ที่ไม่รู้จักหรือเกินช่วงจะถูกข้าม ไม่เชื่อ); พารามิเตอร์ที่ผู้ใช้ส่งมาตรวจชนิดและช่วงก่อนเสมอ ไม่มีทางส่งอะไรอื่นเข้า constructor ของไลบรารี
  - [x] 8.2 `get_model_recommendation` ย้ายมาเป็นฟังก์ชันล้วน (ใช้ได้กับ regression ด้วย) และ `guess_task` เดาชนิดปัญหาจากคอลัมน์เป้าหมาย
  - [x] 8.3 pipeline: เติมค่าว่าง, scale เฉพาะโมเดลที่ต้องการ, one-hot (สูงสุด 30 ค่าต่อคอลัมน์), แยกวันที่เป็นปี/เดือน/วัน/วันในสัปดาห์/ชั่วโมง; คอลัมน์ว่างทั้งหมด, ค่าคงที่, และ ID-like ถูกตัดออกพร้อมบันทึกเหตุผล
  - [x] 8.4 ตรวจ GPU ผ่าน `nvidia-smi` (ไม่ต้องมีไลบรารี deep learning): XGBoost และ CatBoost ใช้ GPU เมื่อพบและผู้ใช้ไม่ปิด, ถ้า GPU ล้มจะเทรนซ้ำบน CPU อัตโนมัติและบันทึกไว้; LightGBM กับ sklearn ใช้ CPU
  - [x] 8.5 สุ่มตัวอย่าง stratified เมื่อประมาณว่าเกินงบ RAM (`MLTP_TRAIN_MEMORY_BUDGET_MB`, ประมาณจากจำนวนคอลัมน์หลังเข้ารหัสจริง) ใช้ hash ของเลขแถวกับ seed จึงได้แถวชุดเดิมเสมอ และบันทึกลง run ว่าใช้ตัวอย่าง
  - [x] 8.6 ผลลัพธ์: metrics, confusion matrix, ROC (สองคลาสหรือ one-vs-rest), feature importance รายคอลัมน์ (จากโมเดลเองหรือ permutation), residual และ histogram
  - [x] 8.7 ตาราง `experiments` และ `runs` (migration 0005), `POST /api/runs`, `GET /api/runs[/{id}]`, `GET /api/experiments[/{id}]`, `GET /api/training/{models,system}`, `POST /api/training/{recommend,suggest-task}`; run ใน dataset และ target เดียวกันอยู่ experiment เดียวกัน
  - [x] 8.8 ไฟล์โมเดลบันทึกด้วย joblib พร้อม SHA-256 เก็บในฐานข้อมูล และโหลดได้เมื่อ hash ตรงเท่านั้น (pickle ที่ถูกแก้หรือสลับไฟล์ไม่ถูกเปิดเลย); โมเดลตรวจคอลัมน์ที่ขาดและแจ้ง error ที่ระบุคอลัมน์
  - [x] 8.9 เทรนใน process แยก (`python -m mltp.training.child`): ยกเลิกได้จริงด้วยการ kill, โมเดลที่ใช้ RAM เกินล้มเฉพาะงาน, GPU ถูกคืนเมื่อจบ; รายงาน progress เป็นขั้น (load, split, fit, evaluate, save)
  - [x] 8.10 ตรวจ: ruff, mypy 63 ไฟล์, pytest 451 เทส (ทุกโมเดลเทรนได้ทั้ง classification และ regression, seed เดิมได้ผลเดิม, ไฟล์ที่ถูกแก้โหลดไม่ได้, ยกเลิกกลางเทรน)
  - [x] 8.11 e2e process จริงกับตาราง 1,000,000 แถว (ดู `docs`/รายงาน): LightGBM 10 วินาที accuracy 0.928, XGBoost บน GPU RTX 3050 จริง (`device=cuda`) 10 วินาที, seed เดิมได้ metrics และ report เหมือนกันทุกตัวเลข, ยกเลิกกลางเทรน 0.4 วินาทีและไม่มี process ค้าง
  - (พบจากการ e2e) งบ RAM เป็นค่าประมาณไม่ใช่เพดานแข็ง: process เทรนใช้ RAM สูงสุด 735 MB กับงบ 100 MB ตอนนี้ปรับตัวคูณและนับความกว้างตามคอลัมน์ที่เข้ารหัสจริงให้ใกล้ค่าที่วัดได้
  - ยังไม่ได้ตรวจ: CatBoost บน GPU จริง, Docker image (เพิ่ม `libgomp1` กับ `config/` แล้วแต่ยังไม่ได้ build), progress ระหว่างรอบของการ boost (ตอนนี้รายงานเป็นขั้น), ตารางที่มีหลายร้อยคอลัมน์ข้อความ
  - ย้ายรายชื่อโมเดล, hyperparameter, `get_model_recommendation` จาก legacy มาเป็นฟังก์ชันล้วน
  - sklearn `Pipeline` (imputing, scaling, encoding), ตรวจ GPU, สุ่มตัวอย่าง stratified เมื่อเกินงบ RAM
  - joblib + hash + metadata, ตาราง `experiments` และ `runs`, อ่านค่าเริ่มต้นจาก `config/models.yaml`, ใช้ sklearn MLP แทน Keras
  - Tests: ทุกโมเดลเทรนได้ (clf/reg), metrics ถูก, seed เดิมได้ผลเดิม, ไม่มี GPU ก็ทำงานได้, ไฟล์ที่ถูกแก้โหลดไม่ได้
  - Demo: สั่งเทรนผ่าน FastAPI docs แล้วได้ run พร้อม metrics
  - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5, 5.6, 6.2, 6.3_

- [x] 9. UI ตั้งค่าการเทรนและผลลัพธ์ (เสร็จ; ยังไม่ได้ตรวจด้วยตา: ธีมมืด, en/zh, หน้า run ขณะกำลังรัน/ล้มเหลว, ขนาดจอเล็กกว่า 1024)
  - ฟอร์ม (dataset version, เป้าหมาย, ชนิดปัญหา, โมเดลพร้อมคำแนะนำ, test size, seed, โหมดขั้นสูง)
  - progress/log realtime, หน้าผลลัพธ์ (metrics, confusion matrix, feature importance, residual, ROC) shape ก่อน
  - Tests: ตรวจค่าในฟอร์ม, component แสดงผล, e2e ตั้งแต่อัปโหลดจนเห็นผล
  - Demo: อัปโหลด เทรน แล้วเห็นผลลัพธ์
  - _Requirements: 5.1, 5.2, 5.7, 9.4_

- [x] 10. เปรียบเทียบการทดลอง + ใช้งานโมเดล (เสร็จ ยังไม่ commit; backend 12 เทสผ่าน, vitest ผ่าน, ทดสอบจริง 1.5 ล้านแถว: RAM ของ worker ไม่เกิน 278 MB, 16 วินาที; ยังไม่ได้ดูหน้าเว็บด้วยตา: compare, predict)
  - ตาราง run ที่กรอง/เรียงได้, เทียบหลาย run, ดาวน์โหลดโมเดล
  - งาน batch predict และ `POST /api/models/{id}/predict`
  - Tests: ผล predict ตรงกับตอนประเมิน, คอลัมน์ไม่ตรงได้ error ชัดเจน, batch ใหญ่ไม่เกินเพดาน RAM
  - Demo: เทียบ 3 run แล้ว predict ไฟล์ใหม่และดาวน์โหลดผลได้
  - _Requirements: 6.1, 6.4, 6.5, 6.6_

- [x] 11. Connectors (DB, REST API, server files) (เสร็จ; ข้ามเทส symlink 1 เทสบน Windows; ทดสอบฐานข้อมูลกับ SQLite เท่านั้น ยังไม่ได้ลอง PostgreSQL/MySQL/SQL Server จริง; ยังไม่ได้ลองฟอร์ม connector ในเบราว์เซอร์ขณะสร้างจริง ดูแค่หน้ารายการ)
  - ฐานข้อมูลผ่าน SQLAlchemy (ทดสอบเชื่อมต่อ, SELECT แบบอ่านอย่างเดียว, ดึงเป็นท่อนลง Parquet)
  - REST JSON (แบ่งหน้า, header auth, แปลงให้แบน), ไฟล์บน server จากโฟลเดอร์ allowlist และกัน path traversal
  - เข้ารหัส credential ด้วย key จาก env, ดึงแต่ละครั้งได้ dataset version ใหม่และ refresh ได้
  - Tests: SQLite ในเครื่อง, mock API server, path traversal, credential ไม่หลุดใน log หรือ response
  - Demo: query ฐานข้อมูลแล้วได้ dataset ที่สำรวจและเทรนต่อได้
  - _Requirements: 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 12. Login แบบง่าย + หน้าสถานะระบบ (เสร็จ; ดูหน้า login และหน้า System ด้วยตาแล้ว แต่ยังไม่ได้ทดลอง login ผ่านเบราว์เซอร์จริงตั้งแต่ต้นจนจบ ทดสอบผ่าน API และ vitest; การจำกัดต่อ IP นับ IP ของ proxy เมื่ออยู่หลัง proxy)
  - บัญชีทุกคนเท่ากัน, สร้างบัญชีแรกตอนติดตั้ง, Argon2, session cookie, จำกัดการ login ผิด
  - บันทึกผู้ใช้ใน jobs/runs, หน้า System ย้ายจาก `legacy/streamlit/utils/resource_monitor.py`
  - Tests: ทุก endpoint ต้อง login ยกเว้น health, session หมดอายุ, จำกัดการ login ผิด
  - Demo: login แล้วเห็นชื่อตัวเองใน run และเห็นสถานะเครื่องในหน้า System
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 8.6_

- [~] 13. พร้อมใช้งานจริง + ขัด UI (ทำแล้ว: ลบ dataset/experiment/run พร้อมไฟล์, backup SQLite, log JSON, README ใหม่, ทดสอบโหลด 5 ล้านแถว 5 ผู้ใช้ ผ่านโดยไม่มี error (หน้าตาราง median 0.39 วินาที p95 0.89, RAM รวมสูงสุด 3.1 GB ขณะเทรนและเปิดตารางพร้อมกัน); ยังไม่ได้ทำ: ทดสอบ `docker-compose.gpu.yml` (ทดสอบ docker compose ปกติแล้ว: build, รัน app+worker, login, อัปโหลด CSV ผ่าน; เจอและแก้บั๊ก `MLTP_SECRET_KEY` ว่าง), `/impeccable critique` และ `audit` แบบเต็ม (รันได้แค่ `detect` ได้ `[]` กับดูภาพหน้าจอเอง), ธีมมืดและ en/zh ด้วยตา, ทดสอบ 10 ล้านแถว)
  - ลบ dataset/โมเดลเก่า, แสดงการใช้ดิสก์, backup SQLite, log แบบมีโครงสร้าง, error ที่อ่านเข้าใจได้ทั้ง 3 ภาษา
  - `/impeccable critique`, `audit`, `polish` หน้าหลัก
  - ทดสอบโหลด 5-10 ล้านแถวกับผู้ใช้ 5 คน
  - เขียน README ใหม่ (ติดตั้ง, backup, config)
  - Tests: ทุกเทสผ่าน, ไม่เกินเพดาน RAM, ไม่มี finding ระดับสำคัญจาก audit
  - Demo: ติดตั้งบนเครื่องใหม่ด้วย docker compose แล้วใช้งานได้ครบทุกขั้น
  - _Requirements: 9.4, 10.4, 10.5, 10.6_

## รอบถัดไป (หลัง v1)
ข้อความ, ภาพ, เสียง/สัญญาณ, YOLO โดยใช้คิวงานและ dataset registry เดิม และเพิ่มการเทรนแบบ external memory
