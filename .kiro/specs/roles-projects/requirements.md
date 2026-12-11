# Requirements Document

## Introduction

v1 ของ ML Training Platform มีระบบ login แต่ทุกบัญชีเท่ากัน ทุกคนเห็นและแก้ทุกอย่างได้ (requirements.md ของ `ml-platform-web` ระบุ "ระบบ role และสิทธิ์รายโปรเจค" ไว้ในหัวข้อนอกขอบเขต v1) spec นี้เพิ่มสองชั้น:

1. **role ระดับระบบ** (admin หรือ member) ควบคุมการจัดการบัญชีผู้ใช้
2. **โปรเจค** ที่รวม dataset, connector และ experiment ไว้ด้วยกัน แต่ละโปรเจคมีสมาชิกพร้อม role ระดับโปรเจค (owner, editor, viewer) ที่กำหนดว่าใครเห็นและทำอะไรได้

ขอบเขต:
- ใช้กับผู้ใช้ 4-5 คนเหมือน v1 ไม่ต้องรองรับองค์กรใหญ่
- ข้อมูลเดิมทั้งหมดย้ายเข้าโปรเจค "Default" และบัญชีเดิมทุกบัญชีเป็น admin เพื่อไม่ให้ใครถูกล็อกออกหลังอัปเกรด

นอกขอบเขต: ย้าย dataset ข้ามโปรเจค, แชร์ทีละ resource, audit log, SSO/LDAP, API token, ลบบัญชีถาวร

## Glossary

- **Platform**: backend (FastAPI) และ worker ของ ML Training Platform
- **Web_App**: frontend SvelteKit ที่ผู้ใช้เปิดในเบราว์เซอร์
- **User**: บัญชีที่ล็อกอินได้ เก็บในตาราง `users`
- **Global_Role**: role ระดับระบบของ User มีค่า `admin` หรือ `member`
- **Admin**: User ที่ Global_Role เป็น `admin`
- **Active_User**: User ที่ไม่ถูกปิดใช้งาน
- **Project**: กลุ่มที่เป็นเจ้าของ dataset, connector, experiment และ job
- **Member**: User ที่ถูกเพิ่มเข้า Project
- **Project_Role**: role ของ Member ใน Project หนึ่ง มีค่า `owner`, `editor` หรือ `viewer` เรียงจากสูงไปต่ำ
- **Owned_Resource**: dataset, connector หรือ job ซึ่งเก็บ Project ของตัวเองโดยตรง
- **Derived_Resource**: dataset version, experiment, run, ไฟล์โมเดล และไฟล์ผลทำนาย ซึ่งได้ Project จาก dataset หรือ job ที่เป็นต้นทาง
- **Visible_Project**: Project ที่ User เป็น Member หรือทุก Project ถ้า User เป็น Admin
- **Read_Action**: การอ่านข้อมูลที่ไม่เปลี่ยนสถานะ ได้แก่ ดูรายการ, ดูแถว, ดู profile, ดู experiment และ run, ดูสถานะและ event ของ job, ดูข้อมูลโมเดล, ทำนายทีละแถว, ดาวน์โหลดโมเดล และดาวน์โหลดผลทำนาย
- **Edit_Action**: การสร้าง แก้ไข หรือลบ resource ได้แก่ อัปโหลด, prepare, รัน profile ใหม่, เทรน, ทำนายแบบ batch, ยกเลิก job, สร้าง ทดสอบ ดึงข้อมูล และลบ connector, ลบ dataset experiment และ run
- **Manage_Action**: การเปลี่ยนชื่อ Project, ลบ Project และจัดการ Member
- **Login_Mode**: ค่าตั้ง `MLTP_AUTH_ENABLED` ซึ่งเปิดหรือปิดระบบ login

## Requirements

### Requirement 1: role ระดับระบบ

**User Story:** ในฐานะผู้ดูแลระบบ ฉันต้องการให้มีแค่บางคนที่จัดการบัญชีได้ เพื่อไม่ให้ใครเพิ่มบัญชีหรือเปลี่ยนสิทธิ์เองได้

#### Acceptance Criteria

1. THE Platform SHALL store exactly one Global_Role for every User.
2. WHEN the first User is created through the setup endpoint, THE Platform SHALL give that User the `admin` Global_Role.
3. WHEN the role migration runs on an existing database, THE Platform SHALL give every existing User the `admin` Global_Role.
4. WHEN an Admin creates a User, THE Platform SHALL give the new User the Global_Role the Admin chose, or `member` when the Admin chose none.
5. WHEN an Admin changes the Global_Role of a User, THE Platform SHALL apply the new Global_Role to every later request of that User.
6. IF a User who is not an Admin calls a user management endpoint, THEN THE Platform SHALL refuse the request with status 403 and code `auth.forbidden`.
7. IF a change to a User would leave no Active_User with the `admin` Global_Role, THEN THE Platform SHALL refuse the change with status 409 and code `users.last_admin` and leave every User unchanged.

### Requirement 2: ปิดใช้งานบัญชี

**User Story:** ในฐานะ Admin ฉันต้องการปิดบัญชีของคนที่ออกไปแล้วโดยไม่ลบงานที่เขาสร้าง เพื่อให้ประวัติยังครบ

#### Acceptance Criteria

1. WHEN an Admin disables a User, THE Platform SHALL end every session of that User.
2. IF a disabled User tries to log in with the correct password, THEN THE Platform SHALL refuse with status 401 and code `auth.invalid_login`.
3. IF a request carries a session token of a disabled User, THEN THE Platform SHALL refuse it with status 401 and code `auth.required`.
4. WHEN an Admin enables a disabled User, THE Platform SHALL accept that User's next login with the correct password.
5. THE Platform SHALL keep the `created_by` value of every resource made by a disabled User.

### Requirement 3: โปรเจค

**User Story:** ในฐานะผู้ใช้ ฉันต้องการแยกงานเป็นโปรเจค เพื่อให้ข้อมูลของแต่ละงานไม่ปนกันและเลือกได้ว่าใครเห็น

#### Acceptance Criteria

1. WHEN a User creates a Project, THE Platform SHALL add that User to the Project with the `owner` Project_Role.
2. THE Platform SHALL accept a Project name of 1 to 80 characters after trimming spaces.
3. IF a Project name matches the name of another Project without regard to letter case, THEN THE Platform SHALL refuse it with status 409 and code `project.name_taken`.
4. WHEN the project migration runs on an existing database, THE Platform SHALL create a Project named `Default` and assign every existing dataset, connector and job to it.
5. WHEN the project migration runs on an existing database, THE Platform SHALL add every existing User to the `Default` Project with the `owner` Project_Role.
6. WHEN a User lists Projects, THE Platform SHALL return every Visible_Project of that User together with the User's Project_Role in each.
7. IF a User deletes a Project that still holds a dataset, a connector or a job that is queued or running, THEN THE Platform SHALL refuse with status 409 and code `project.not_empty`.
8. WHEN a User with a Manage_Action right deletes an empty Project, THE Platform SHALL remove the Project, its Members and its finished jobs.
9. WHEN the first User is created through the setup endpoint and no Project exists, THE Platform SHALL create a Project named `Default` with that User as its `owner` Member.

### Requirement 4: สมาชิกโปรเจค

**User Story:** ในฐานะ owner ของโปรเจค ฉันต้องการเพิ่มและเอาคนออก พร้อมกำหนดว่าแต่ละคนทำอะไรได้

#### Acceptance Criteria

1. THE Platform SHALL store exactly one Project_Role for every Member of a Project.
2. WHEN a User with a Manage_Action right adds an Active_User to a Project, THE Platform SHALL store that User as a Member with the chosen Project_Role.
3. IF a User with a Manage_Action right adds a User who is already a Member, THEN THE Platform SHALL refuse with status 409 and code `project.already_member`.
4. WHEN a User with a Manage_Action right changes the Project_Role of a Member, THE Platform SHALL apply the new Project_Role to every later request of that Member.
5. IF a change to the Members of a Project would leave the Project with no Member who has the `owner` Project_Role, THEN THE Platform SHALL refuse the change with status 409 and code `project.last_owner` and leave the Members unchanged.
6. WHEN a Member is removed from a Project, THE Platform SHALL keep every resource that Member made in the Project.
7. IF a User without a Manage_Action right on a Project calls a membership endpoint of that Project, THEN THE Platform SHALL refuse with status 403 and code `auth.forbidden`.

### Requirement 5: resource เป็นของโปรเจค

**User Story:** ในฐานะผู้ใช้ ฉันต้องการให้ทุก dataset, model และงานผูกกับโปรเจคเดียวชัดเจน เพื่อให้สิทธิ์ของโปรเจคครอบคลุมทุกอย่างที่เกี่ยวข้อง

#### Acceptance Criteria

1. THE Platform SHALL store exactly one Project for every Owned_Resource.
2. THE Platform SHALL resolve the Project of every Derived_Resource from the dataset or job it comes from.
3. WHEN a User uploads a dataset or creates a connector, THE Platform SHALL require a Project in which that User holds an Edit_Action right.
4. WHEN the Platform enqueues a job, THE Platform SHALL assign the job to the Project of the resource the job works on.
5. WHEN a job enqueues a follow-up job, THE Platform SHALL assign the follow-up job to the Project of the first job.
6. WHEN a connector fetch creates a dataset, THE Platform SHALL assign the dataset to the Project of the connector.

### Requirement 6: กฎการเข้าถึง

**User Story:** ในฐานะ owner ของโปรเจค ฉันต้องการให้ viewer ดูผลได้แต่แก้ไม่ได้ และให้คนนอกโปรเจคไม่รู้ด้วยซ้ำว่ามีข้อมูลนั้น

#### Acceptance Criteria

1. WHILE a User holds the `viewer` Project_Role in a Project, THE Platform SHALL allow every Read_Action on that Project's resources and refuse every Edit_Action and Manage_Action.
2. WHILE a User holds the `editor` Project_Role in a Project, THE Platform SHALL allow every Read_Action and Edit_Action on that Project's resources and refuse every Manage_Action.
3. WHILE a User holds the `owner` Project_Role in a Project, THE Platform SHALL allow every Read_Action, Edit_Action and Manage_Action on that Project.
4. WHILE a User is an Admin, THE Platform SHALL allow every Read_Action, Edit_Action and Manage_Action on every Project.
5. IF a User who is not a Member of a Project and not an Admin requests a resource of that Project, THEN THE Platform SHALL respond with the same status and code it gives for a resource that does not exist.
6. IF a Member requests an action that the Member's Project_Role does not allow, THEN THE Platform SHALL refuse with status 403 and code `auth.forbidden`.
7. WHEN a User lists datasets, connectors, experiments, runs, jobs or recipes, THE Platform SHALL return only items whose Project is a Visible_Project of that User.
8. WHEN a list request names a Project, THE Platform SHALL return only items of that Project.
9. WHEN a User requests the job summary, THE Platform SHALL count only jobs whose Project is a Visible_Project of that User.
10. IF a User who holds no Edit_Action right in any Project requests the list of server files, THEN THE Platform SHALL refuse with status 403 and code `auth.forbidden`.
11. THE Platform SHALL read the Global_Role, the disabled state and the Project_Role from the database on every request.

### Requirement 7: เมื่อปิดระบบ login

**User Story:** ในฐานะคนที่รันระบบคนเดียว ฉันต้องการปิด login แล้วยังใช้โปรเจคแยกงานได้

#### Acceptance Criteria

1. WHERE Login_Mode is off, THE Platform SHALL treat every request as a request from an Admin.
2. WHERE Login_Mode is off, THE Platform SHALL store a Project for every Owned_Resource.

### Requirement 8: หน้าจอ

**User Story:** ในฐานะผู้ใช้ ฉันต้องการสลับโปรเจคได้ง่ายและเห็นเฉพาะปุ่มที่ฉันกดได้จริง

#### Acceptance Criteria

1. THE Web_App SHALL show a project switcher that lists every Visible_Project of the current User.
2. WHEN the User picks a Project in the switcher, THE Web_App SHALL show only that Project's datasets, connectors, experiments and jobs on the list pages.
3. WHEN the User picks a Project in the switcher, THE Web_App SHALL remember the choice in the browser.
4. IF the remembered Project is no longer a Visible_Project, THEN THE Web_App SHALL select the first Visible_Project.
5. IF the current User has no Visible_Project, THEN THE Web_App SHALL show an empty state with a button that creates a Project.
6. WHILE the current User holds the `viewer` Project_Role in the selected Project, THE Web_App SHALL hide the controls of every Edit_Action.
7. WHERE the current User is an Admin, THE Web_App SHALL show a Users page to create Users, change their Global_Role, and disable or enable them.
8. WHERE the current User holds a Manage_Action right on the selected Project, THE Web_App SHALL show a project settings page to rename the Project, delete it, and add, change or remove Members.
9. WHEN the Platform responds with code `auth.forbidden`, `users.last_admin`, `project.name_taken`, `project.not_empty`, `project.already_member` or `project.last_owner`, THE Web_App SHALL show the translated message for that code.
10. THE Web_App SHALL provide every new text in Thai, English and Chinese with the same set of keys in each language.
