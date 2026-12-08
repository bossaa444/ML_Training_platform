# Requirements: ML Training Platform (Web App, v1 Tabular)

## บทนำ

ปรับโปรเจคจากแอป Streamlit เป็น web app ที่ใช้งานจริงสำหรับงาน data science และ ML training กับข้อมูลจำนวนมาก
แยก backend และ frontend ผู้ใช้ 4-5 คนบนเซิร์ฟเวอร์ทั่วไป v1 รองรับข้อมูลตาราง (classification และ regression) เท่านั้น
ส่วนข้อความ, ภาพ, เสียง, สัญญาณ และ YOLO ทำในรอบถัดไป

### ปัญหาของระบบเดิม
- อ่านไฟล์ทั้งไฟล์เข้า RAM (`pd.read_csv` ใน `tabular_model.py`) และติดเพดานอัปโหลด 200MB ของ Streamlit
- เทรนใน script thread ของหน้าเว็บ UI ค้างระหว่างเทรน และงานหายเมื่อ refresh
- โมเดลเก็บใน `st.session_state` ไม่มีประวัติการทดลองหรือคิวงาน
- รับไฟล์ `.pkl` จากผู้ใช้แล้ว unpickle ซึ่งรันโค้ดใดๆ บน server ได้
- ข้อความ 3 ภาษาเขียนเป็น dict แทรกในโค้ด และไฟล์ยาวเกิน 1,400 บรรทัด

### สมมติฐานและข้อตกลงกับผู้ใช้
- ใช้ SvelteKit เป็น frontend (ผู้ใช้ให้ผู้พัฒนาเลือก โดยต้องกินสเปกน้อย สวย ไม่ซับซ้อน ยืดหยุ่น)
- เก็บ login แบบง่ายไว้ (บัญชีทุกคนเท่ากัน ไม่มี role) ผู้ใช้ตอบ "ตัด login" แล้วตามด้วย "เก็บไว้" จึงถือคำตอบล่าสุด
  Task 12 แยกอิสระ ข้ามได้ถ้าผู้ใช้เปลี่ยนใจ
- ผู้ใช้ไม่ใช้ Cursor จึงลบ `.cursor/`
- GPU ยังไม่แน่ใจ ต้องรันบน CPU ได้และใช้ GPU เมื่อตรวจเจอ
- ไม่มีไลบรารีอ้างอิงหรือเครื่องมือต้นแบบเพิ่มเติมจากผู้ใช้

## Requirements

### Requirement 1: อัปโหลดและนำเข้าข้อมูลขนาดใหญ่

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการอัปโหลด CSV ขนาดหลาย GB โดยระบบไม่ล่ม เพื่อใช้ข้อมูลจริงได้

#### Acceptance Criteria
1. WHEN ผู้ใช้อัปโหลดไฟล์ CSV THEN ระบบ SHALL เขียนไฟล์ลงดิสก์เป็นท่อนๆ โดยไม่โหลดทั้งไฟล์เข้า RAM
2. WHEN ขนาดไฟล์เกินค่าสูงสุดที่ตั้งใน config THEN ระบบ SHALL ปฏิเสธพร้อมรหัส error ที่ frontend แปลได้
3. WHEN อัปโหลดสำเร็จ THEN ระบบ SHALL สร้างงาน ingest ที่แปลง CSV เป็น Parquet ในเบื้องหลัง และเก็บ schema, จำนวนแถว และขนาดไฟล์
4. WHEN ไฟล์เป็น UTF-8 หรือ cp874 THEN ระบบ SHALL อ่านภาษาไทยได้ถูกต้อง
5. IF CSV เสียหรือชนิดคอลัมน์ผิดปกติ THEN ระบบ SHALL แจ้ง error ที่อ่านเข้าใจได้ และไม่สร้าง dataset ครึ่งๆ กลางๆ
6. WHILE ingest ไฟล์ 1 ล้านแถว THEN ระบบ SHALL ใช้ RAM ไม่เกินเพดานที่กำหนด

### Requirement 2: สำรวจข้อมูล (explorer และ profile)

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการดูและเข้าใจข้อมูลก้อนใหญ่ทันที เพื่อตัดสินใจก่อนเทรน

#### Acceptance Criteria
1. WHEN ผู้ใช้เปิด dataset THEN ระบบ SHALL แสดงตารางแบบแบ่งหน้า เรียงและกรองได้ โดยไม่โหลดทั้งไฟล์
2. WHEN ผู้ใช้สั่ง profile THEN ระบบ SHALL คำนวณชนิดข้อมูล ค่าว่าง จำนวนค่าไม่ซ้ำ min/max/mean histogram ค่าที่พบบ่อย และ correlation เป็นงานเบื้องหลัง
3. IF ค่ากรองหรือชื่อคอลัมน์ที่ส่งมาไม่ถูกต้อง THEN ระบบ SHALL ปฏิเสธ และ SHALL NOT ต่อสตริง SQL จากค่าผู้ใช้
4. WHEN dataset มี 1 ล้านแถว THEN ระบบ SHALL ตอบการเปิดหน้าตารางภายในเวลาที่กำหนดใน task

### Requirement 3: เตรียมข้อมูลด้วย recipe

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการทำความสะอาดข้อมูลโดยไม่เขียนโค้ด และกลับไปใช้ข้อมูลเดิมได้

#### Acceptance Criteria
1. WHEN ผู้ใช้เพิ่มขั้นตอน (ลบคอลัมน์, เปลี่ยนชนิด, เติมค่าว่าง, กรอง, ลบแถวซ้ำ, สูตรแบบจำกัด) THEN ระบบ SHALL แสดง preview ของผลทีละขั้น
2. WHEN ผู้ใช้บันทึก THEN ระบบ SHALL สร้าง dataset version ใหม่ผ่านงานเบื้องหลัง และ SHALL NOT ทับ version เดิม
3. WHEN ใช้ recipe เดิมกับข้อมูลเดิม THEN ระบบ SHALL ให้ผลเหมือนเดิมทุกครั้ง

### Requirement 4: คิวงานเบื้องหลังและ progress realtime

**User Story:** ในฐานะผู้ใช้ ฉันต้องการสั่งงานยาวแล้วปิดแท็บได้ เพื่อไม่ต้องรอหน้าจอ

#### Acceptance Criteria
1. WHEN มีงานใหม่ THEN ระบบ SHALL เก็บใน `jobs` และให้ worker แยก process ดึงไปรัน โดยไม่มีสอง worker ดึงงานเดียวกัน
2. WHILE งานรัน THEN ระบบ SHALL ส่ง progress และ log ผ่าน SSE `/api/jobs/{id}/events`
3. WHEN ผู้ใช้ปิดแท็บหรือ refresh THEN งานที่รันอยู่ SHALL ทำต่อได้ และผู้ใช้เปิดดูสถานะภายหลังได้
4. WHEN ผู้ใช้ยกเลิกงาน THEN ระบบ SHALL หยุดงานและตั้งสถานะ cancelled
5. WHEN worker เริ่มใหม่ THEN ระบบ SHALL ตั้งงานที่ค้างอยู่เป็น failed
6. ระบบ SHALL ให้ตั้งจำนวนงานที่รันพร้อมกันได้ (ค่าเริ่มต้น 1)

### Requirement 5: เทรนโมเดลตาราง

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการเลือกโมเดลและเทรนจากหน้าเว็บ แล้วดูผลลัพธ์ได้ครบ

#### Acceptance Criteria
1. WHEN ผู้ใช้เลือก dataset version, คอลัมน์เป้าหมาย, โมเดล, test size และ seed THEN ระบบ SHALL สร้างงานเทรนและบันทึกเป็น run ใน experiment
2. ระบบ SHALL เดาชนิดปัญหา (classification หรือ regression) จากคอลัมน์เป้าหมาย และให้ผู้ใช้แก้ได้
3. ระบบ SHALL รองรับโมเดลจาก scikit-learn, XGBoost, LightGBM และ CatBoost รวมถึง MLP ของ scikit-learn แทนโมเดล Keras
4. WHEN ตรวจพบ GPU THEN ระบบ SHALL ใช้ GPU กับโมเดลที่รองรับ และ WHEN ไม่พบ GPU THEN ระบบ SHALL ทำงานบน CPU ได้
5. IF ข้อมูลเกินงบ RAM THEN ระบบ SHALL สุ่มตัวอย่างแบบ stratified ก่อนเทรน และ SHALL บันทึกและแสดงให้ผู้ใช้เห็นว่าใช้ตัวอย่าง
6. WHEN ใช้ seed เดิมกับข้อมูลเดิม THEN ระบบ SHALL ให้ผลเดิม
7. ระบบ SHALL แสดง metrics, confusion matrix, feature importance, residual และ ROC ตามชนิดปัญหา

### Requirement 6: เปรียบเทียบและใช้งานโมเดล

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการเทียบการทดลองแล้วนำโมเดลที่ดีที่สุดไปใช้

#### Acceptance Criteria
1. ระบบ SHALL แสดงรายการ run ที่กรองและเรียงได้ และเทียบหลาย run ได้
2. ระบบ SHALL เก็บโมเดลเป็น joblib พร้อม hash และ metadata และ SHALL โหลดเฉพาะไฟล์ที่ hash ตรงกัน
3. ระบบ SHALL NOT unpickle ไฟล์ที่ผู้ใช้อัปโหลด
4. WHEN ผู้ใช้สั่ง batch predict THEN ระบบ SHALL ทำเป็นงานเบื้องหลังและให้ดาวน์โหลดผลเป็น CSV หรือ Parquet
5. ระบบ SHALL มี `POST /api/models/{id}/predict` แบบ JSON
6. IF คอลัมน์ของข้อมูล predict ไม่ตรงกับตอนเทรน THEN ระบบ SHALL แจ้ง error ที่ชัดเจน

### Requirement 7: Connectors

**User Story:** ในฐานะผู้ใช้ ฉันต้องการดึงข้อมูลจากฐานข้อมูล, REST API และไฟล์บน server

#### Acceptance Criteria
1. ระบบ SHALL รองรับ PostgreSQL, MySQL, SQL Server และ SQLite โดยทดสอบการเชื่อมต่อได้ และรันได้เฉพาะ SELECT แบบอ่านอย่างเดียว
2. ระบบ SHALL ดึงข้อมูลจาก REST API แบบ JSON ที่แบ่งหน้าได้ รองรับ header สำหรับ auth และแปลง JSON ซ้อนให้แบน
3. ระบบ SHALL อ่านไฟล์ CSV, Parquet, Excel และ JSON บน server เฉพาะจากโฟลเดอร์ที่ admin กำหนด และ SHALL กัน path traversal
4. ระบบ SHALL เข้ารหัส credential ด้วย key จาก env และ SHALL NOT แสดง credential ใน log หรือ response
5. WHEN ดึงข้อมูลสำเร็จ THEN ระบบ SHALL สร้าง dataset version ใหม่ และให้ refresh ได้

### Requirement 8: Login และสถานะระบบ

**User Story:** ในฐานะ admin ฉันต้องการกันคนนอกและรู้ว่าใครรันอะไร

#### Acceptance Criteria
1. ระบบ SHALL มีบัญชีผู้ใช้ที่ทุกคนมีสิทธิ์เท่ากัน (ไม่มี role) และสร้างบัญชีแรกตอนติดตั้ง
2. ระบบ SHALL เก็บรหัสผ่านด้วย Argon2 และใช้ session cookie แบบ HttpOnly และ SameSite
3. ระบบ SHALL จำกัดจำนวนครั้งที่ login ผิด
4. ระบบ SHALL ต้องการ login ทุก endpoint ยกเว้น `/api/health`
5. ระบบ SHALL บันทึกชื่อผู้ใช้ใน job และ run
6. ระบบ SHALL มีหน้า System แสดง CPU, RAM, GPU, ดิสก์ และคิวงาน

### Requirement 9: UI สามภาษาและการออกแบบ

**User Story:** ในฐานะผู้ใช้ ฉันต้องการ UI ที่สวย ชัด และใช้งานได้ในภาษาของฉัน

#### Acceptance Criteria
1. ระบบ SHALL รองรับไทย, อังกฤษ และจีน โดยเก็บข้อความใน `frontend/src/lib/i18n/*.json` เท่านั้น
2. ระบบ SHALL จำภาษาที่ผู้ใช้เลือก และรองรับธีมสว่างและมืด
3. ระบบ SHALL ส่ง error จาก backend เป็นรหัส (เช่น `dataset.csv_invalid`) แล้วให้ frontend แปล
4. UI SHALL ออกแบบด้วย /impeccable โดยเริ่มจาก PRODUCT.md และ DESIGN.md รัน `impeccable detect --json --changed` หลังแก้ UI และผ่าน critique และ audit ก่อนปิดงาน
5. ทุกไฟล์ภาษา SHALL มี key ครบเท่ากัน (มีเทสตรวจ)

### Requirement 10: ติดตั้งและดูแลระบบ

**User Story:** ในฐานะ admin ฉันต้องการติดตั้งด้วยคำสั่งเดียวและดูแลได้ง่าย

#### Acceptance Criteria
1. ระบบ SHALL ติดตั้งได้ด้วย `docker compose -f deploy/docker-compose.yml up` โดยใช้ image เดียวแบบ multi-stage และ Python 3.11
2. ระบบ SHALL มี override สำหรับเครื่องที่มี GPU
3. ระบบ SHALL เก็บข้อมูลรันไทม์ใน `data/` ผ่าน volume และ SHALL ไม่ commit เข้า git
4. ระบบ SHALL ให้ลบ dataset และโมเดล แสดงการใช้ดิสก์ และ backup SQLite ได้
5. ระบบ SHALL บันทึก log แบบมีโครงสร้าง
6. ระบบ SHALL ผ่านการทดสอบโหลดด้วยข้อมูล 5-10 ล้านแถวและผู้ใช้ 5 คนพร้อมกัน โดยไม่เกินเพดาน RAM

### Requirement 11: โครงสร้างโปรเจคและคุณภาพโค้ด

**User Story:** ในฐานะนักพัฒนา ฉันต้องการโครงสร้างที่สะอาดและตรวจอัตโนมัติ เพื่อเพิ่มโมดูลใหม่ได้ง่าย

#### Acceptance Criteria
1. ระบบ SHALL แยก `backend/`, `frontend/`, `config/`, `deploy/`, `docs/`, `samples/`, `scripts/` และ `legacy/` ตามที่ระบุใน design.md
2. โค้ดแต่ละฟีเจอร์ SHALL อยู่ในโฟลเดอร์ของตัวเอง (`router.py`, `service.py`, `schemas.py`, `models.py`) และ import ทางเดียว
3. `training/` SHALL NOT รู้จัก HTTP เพื่อให้ worker เรียกใช้ได้ตรงๆ
4. ไฟล์โค้ดแต่ละไฟล์ SHOULD ไม่เกินประมาณ 400 บรรทัด
5. ทุก task SHALL ผ่าน ruff, mypy, pytest, eslint, prettier, svelte-check และ vitest ก่อนนับว่าเสร็จ
6. `.gitignore` SHALL NOT ซ่อนไฟล์ของ frontend (`*.json`, `lib/`) และ SHALL ignore `data/`, `pretrained/`, `graphify-out/`
7. โมเดล pretrained SHALL NOT ถูก track ใน git และโหลดผ่าน `scripts/download_pretrained.py`

## นอกขอบเขต v1
ข้อความ, ภาพ, เสียง, สัญญาณ, YOLO, การเทรนแบบ external memory, ระบบ role และสิทธิ์รายโปรเจค
