# Requirements Document

## Introduction

v1 ของ ML Training Platform รองรับข้อมูลตารางเท่านั้น (requirements.md ของ `ml-platform-web` ระบุภาพไว้ในหัวข้อนอกขอบเขต v1) spec นี้เพิ่ม **การจำแนกภาพ (image classification)**: นำเข้าชุดภาพที่แยกโฟลเดอร์ตามชื่อคลาส เทรนด้วย PyTorch แบบ transfer learning ดูผล แล้วทำนายภาพใหม่

การตัดสินใจจากผู้ใช้:
- ขอบเขตรอบนี้คือจำแนกภาพเท่านั้น (ไม่รวมตรวจจับวัตถุ/YOLO)
- ใช้ PyTorch และ torchvision (ไม่ใช้ TensorFlow น้ำหนัก `.h5` เดิมใช้ไม่ได้ ต้องโหลดน้ำหนัก ImageNet ของ PyTorch ใหม่)
- รับข้อมูลได้สองทาง: อัปโหลด zip และชี้โฟลเดอร์บนเซิร์ฟเวอร์ (โฟลเดอร์ที่อนุญาตใน `MLTP_FILES_DIRS`)
- เครื่องใช้งานมี GPU แต่ต้องรันบน CPU ได้ด้วย
- ทำนายภาพใหม่ได้ทั้งทีละภาพและทั้งโฟลเดอร์ ไม่ทำ Grad-CAM

หลักการ: ใช้ของเดิมให้มากที่สุด ได้แก่ dataset และ version, คิวงานและ worker, experiment และ run, ระบบโปรเจคและสิทธิ์, หน้าผลการเทรน และ i18n 3 ภาษา

นอกขอบเขต: ตรวจจับวัตถุ (YOLO), segmentation, multi-label, Grad-CAM, เครื่องมือติดป้ายหรือแก้ label ในหน้าเว็บ, ตัดสินใจ augmentation เองแบบละเอียด, หลาย GPU, TensorFlow, refresh ภาพจากโฟลเดอร์แบบ connector (นำเข้าใหม่ได้เป็น dataset ใหม่)

## Glossary

- **Platform**: backend (FastAPI) และ worker ของ ML Training Platform
- **Web_App**: frontend SvelteKit
- **Image_Dataset**: dataset ที่ `kind` เป็น `image` แต่ละ version เก็บไฟล์ภาพที่ผ่านการตรวจแล้วและ Manifest
- **Manifest**: ตาราง Parquet ของ Image_Dataset หนึ่ง version มีคอลัมน์ `path`, `label`, `width`, `height`, `bytes`
- **Class**: ชื่อโฟลเดอร์ระดับแรกที่ภาพอยู่ เป็น label ของภาพนั้น
- **Labeled_Layout**: ภาพทุกไฟล์อยู่ในโฟลเดอร์คลาส (`cat/1.jpg`)
- **Flat_Layout**: ภาพทุกไฟล์อยู่ที่ราก ไม่มีโฟลเดอร์คลาส (ใช้ทำนายอย่างเดียว)
- **Source_Archive**: ไฟล์ zip ที่ผู้ใช้อัปโหลด
- **Source_Folder**: โฟลเดอร์บนเซิร์ฟเวอร์ภายใต้ `MLTP_FILES_DIRS`
- **Supported_Image**: ไฟล์นามสกุล `.jpg`, `.jpeg`, `.png`, `.bmp` หรือ `.webp` ที่ Pillow อ่านได้
- **Image_Model**: โมเดลจำแนกภาพ (`mobilenet_v2`, `resnet18`, `resnet50`, `efficientnet_b0`, `custom_cnn`)
- **Image_Run**: run ที่ `task` เป็น `image_classification`
- **Transfer_Learning**: เริ่มจากน้ำหนัก ImageNet โหมด `head_only` ฝึกเฉพาะชั้นสุดท้าย โหมด `fine_tune` ฝึกทั้งโครงข่าย
- **Image_Bundle**: ไฟล์โมเดลภาพ `model.pt` ที่เก็บ state dict และข้อมูลที่ใช้ทำนาย (ชื่อโครงสร้าง, คลาส, ขนาดภาพ, ค่า normalize) โดยไม่ใช้ pickle
- **Pretrained_Weights**: น้ำหนัก ImageNet ที่โหลดไว้ใน `pretrained/torch/` ด้วย `scripts/download_pretrained.py`
- **Project_Role**, **Edit_Action**, **Read_Action**: ตามนิยามใน spec `roles-projects`

## Requirements

### Requirement 1: นำเข้าชุดภาพจาก zip

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการอัปโหลด zip ของรูปที่แยกโฟลเดอร์ตามคลาส เพื่อสร้างชุดข้อมูลสำหรับเทรน

#### Acceptance Criteria

1. WHEN a User uploads a Source_Archive with a `project_id` in which the User holds an Edit_Action right, THE Platform SHALL write the file to disk in chunks without loading it into memory and SHALL enqueue an `ingest_images` job.
2. IF the Source_Archive is larger than `MLTP_IMAGE_MAX_ARCHIVE_BYTES`, THEN THE Platform SHALL refuse it with status 413 and code `image.archive_too_large`.
3. IF the uploaded file is not a readable zip or is encrypted, THEN THE Platform SHALL fail the import with code `image.archive_invalid` and SHALL NOT create a dataset version that appears ready.
4. WHEN the import job succeeds, THE Platform SHALL create an Image_Dataset version with status `ready`, a Manifest, and the accepted images copied under the version's own folder in the data directory.
5. WHEN the import job fails or is cancelled, THE Platform SHALL remove every file it wrote for that version.
6. WHILE the import job runs, THE Platform SHALL report progress and a log line per stage so the Web_App can show it.

### Requirement 2: นำเข้าชุดภาพจากโฟลเดอร์บนเซิร์ฟเวอร์

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการชี้โฟลเดอร์ภาพที่อยู่บนเซิร์ฟเวอร์ เพื่อไม่ต้องอัปโหลดไฟล์ใหญ่ซ้ำ

#### Acceptance Criteria

1. THE Platform SHALL list the folders under every allowed root of `MLTP_FILES_DIRS` so a User can pick one.
2. WHEN a User imports a Source_Folder, THE Platform SHALL require a `project_id` in which the User holds an Edit_Action right and SHALL enqueue an `ingest_images` job.
3. IF the chosen path is outside every allowed root, contains a parent reference, is absolute, or resolves through a symbolic link to a place outside the root, THEN THE Platform SHALL refuse it with code `connector.path_not_allowed`.
4. THE Platform SHALL copy the accepted images into the version's own folder and SHALL NOT modify, move or delete anything in the Source_Folder.
5. WHEN the Source_Folder is changed or removed after the import, THE Platform SHALL keep the imported dataset version unchanged.

### Requirement 3: โครงสร้างโฟลเดอร์และ label

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการให้ชื่อโฟลเดอร์เป็นชื่อคลาส เพื่อไม่ต้องทำไฟล์ label แยก

#### Acceptance Criteria

1. WHEN every accepted image sits at depth one inside a folder (Labeled_Layout), THE Platform SHALL use the folder name as the label of each image in that folder.
2. WHEN every accepted image sits in the root (Flat_Layout), THE Platform SHALL store the dataset as unlabeled with a null label and SHALL allow it to be used for prediction only.
3. IF the accepted images mix the root and class folders, THEN THE Platform SHALL fail the import with code `image.mixed_layout`.
4. WHEN all entries share one extra wrapping folder (for example `dataset/cat/1.jpg`), THE Platform SHALL ignore that wrapping folder when it is the only top-level entry.
5. THE Platform SHALL accept class names in any language (including Thai and Chinese) and SHALL refuse a class name that is empty after trimming or longer than 100 characters by skipping its files and counting them as skipped.
6. IF a Labeled_Layout has fewer than 2 classes, THEN THE Platform SHALL fail the import with code `image.too_few_classes`.
7. IF a Labeled_Layout has a class with fewer than 2 accepted images, THEN THE Platform SHALL fail the import with code `image.class_too_small` and SHALL name the class in the error parameters.
8. IF no Supported_Image is found, THEN THE Platform SHALL fail the import with code `image.no_images`.
9. THE Platform SHALL ignore hidden entries (names that start with `.`), `__MACOSX` folders and non-image files and SHALL count them as skipped in the dataset warnings.

### Requirement 4: ความปลอดภัยของไฟล์ที่นำเข้า

**User Story:** ในฐานะผู้ดูแลระบบ ฉันต้องการให้ zip หรือภาพที่ไม่ดีทำร้ายเซิร์ฟเวอร์ไม่ได้

#### Acceptance Criteria

1. THE Platform SHALL write every extracted file only inside the version's own folder and SHALL skip any entry whose name is absolute, contains `..`, has a drive letter, uses backslashes to escape, or is a symbolic link.
2. THE Platform SHALL name the stored files by its own sequence (for example `<class_index>/<n>.<ext>`) and SHALL NOT use the uploaded file name as the stored name.
3. IF the total uncompressed size of accepted entries would exceed `MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES`, THEN THE Platform SHALL stop and fail the import with code `image.too_large_uncompressed`.
4. IF the number of entries exceeds `MLTP_IMAGE_MAX_FILES`, THEN THE Platform SHALL stop and fail the import with code `image.too_many_files`.
5. IF an image is larger than `MLTP_IMAGE_MAX_PIXELS` pixels, THEN THE Platform SHALL skip it and count it as skipped without decoding it fully.
6. IF Pillow cannot decode an image, THEN THE Platform SHALL skip that image and count it as corrupt, and SHALL fail the import only when no usable image remains.
7. THE Platform SHALL record in the dataset warnings how many files were skipped, with a count per reason (`unsupported`, `unsafe_path`, `corrupt`, `too_large`, `hidden`).

### Requirement 5: สำรวจชุดภาพ

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการเห็นจำนวนภาพต่อคลาสและตัวอย่างภาพ เพื่อตรวจว่าข้อมูลถูกต้องก่อนเทรน

#### Acceptance Criteria

1. THE Platform SHALL give every dataset a `kind` of `table` or `image`, and every dataset made before this feature SHALL have the kind `table`.
2. WHEN an Image_Dataset version becomes ready, THE Platform SHALL compute a profile with the image count, the count per class, the width and height statistics (minimum, maximum, mean, median), the count per file format, and the skipped counts.
3. THE Platform SHALL return the Manifest rows through the existing rows endpoint with the same paging, sort and filter behavior as for tables.
4. WHEN a User asks for one image of a version, THE Platform SHALL return it resized so its longest side is at most 256 pixels as JPEG, and SHALL return the original on request, and SHALL refuse any path that is not inside that version's image folder.
5. IF a User tries to prepare (apply a recipe to) an Image_Dataset, THEN THE Platform SHALL refuse with status 409 and code `dataset.not_for_images`.
6. IF a User asks for tabular training on an Image_Dataset or image training on a table dataset, THEN THE Platform SHALL refuse with status 409 and code `training.model_not_for_dataset`.

### Requirement 6: โมเดลภาพและพารามิเตอร์

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการเลือกโมเดลและตั้งค่าพื้นฐานได้ โดยไม่ต้องเขียนโค้ด

#### Acceptance Criteria

1. THE Platform SHALL offer the Image_Models `mobilenet_v2`, `resnet18`, `resnet50`, `efficientnet_b0` and `custom_cnn` through the existing model list endpoint with `task` equal to `image_classification`.
2. THE Platform SHALL describe each parameter with its type, default, minimum and maximum, and SHALL refuse a value outside its limits or a parameter that is not defined, with the same error codes as the tabular models.
3. THE Platform SHALL define at least these parameters: `img_size` (64 to 512, default 224), `batch_size` (1 to 256, default 32), `epochs` (1 to 100, default 10), `learning_rate`, `mode` (`head_only` or `fine_tune`, default `head_only`), `pretrained` (default true), `augment` (default true), and `patience` for early stopping.
4. WHERE `config/models.yaml` has an `image:` section, THE Platform SHALL use its values as defaults when they are within the parameter limits.
5. WHEN `pretrained` is true and the Pretrained_Weights for the chosen model are missing, THE Platform SHALL refuse the run with code `training.pretrained_missing` and SHALL name the model and the command that downloads it.
6. THE Platform SHALL load Pretrained_Weights without running pickled code.
7. WHERE `custom_cnn` is chosen, THE Platform SHALL train from random weights and SHALL NOT need Pretrained_Weights.

### Requirement 7: การเทรน

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการสั่งเทรนจากหน้าเว็บ และเห็นความคืบหน้า ยกเลิกได้ เหมือนการเทรนตาราง

#### Acceptance Criteria

1. WHEN a User with an Edit_Action right queues an image run, THE Platform SHALL create or reuse one experiment for the dataset with the target `label`, create a run with `task` equal to `image_classification`, and enqueue a `train_image` job in the dataset's project.
2. IF the dataset is unlabeled, THEN THE Platform SHALL refuse the run with code `training.dataset_unlabeled`.
3. THE Platform SHALL split the images into train, validation and test sets, stratified by class, without overlap, with the same split for the same seed and dataset version, and with every class present in both train and test.
4. THE Platform SHALL read images from disk in batches and SHALL NOT hold the whole dataset in memory.
5. WHILE the job runs, THE Platform SHALL report progress and the stage per epoch and per batch, and SHALL log the loss and accuracy of each epoch.
6. WHEN a User cancels the job, THE Platform SHALL stop the training within a bounded time, remove the partial model file and mark the run cancelled.
7. WHEN the device is `auto` and a CUDA GPU is usable, THE Platform SHALL train on the GPU, and otherwise on the CPU.
8. IF a GPU error happens before the first epoch finishes, THEN THE Platform SHALL retry on the CPU and SHALL record `gpu_fallback` in the model info.
9. WHEN `patience` is set and the validation accuracy does not improve for that many epochs, THE Platform SHALL stop early and SHALL keep the weights of the best epoch.
10. IF the PyTorch libraries are not installed, THEN THE Platform SHALL refuse the run with code `training.library_missing` and SHALL keep tabular training working.
11. THE Platform SHALL accept an optional `use_gpu` setting per run and SHALL honor the server setting that turns the GPU off.

### Requirement 8: ผลการเทรน

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการดูว่าโมเดลดีแค่ไหน และตรวจว่าเรียนรู้ได้จริง

#### Acceptance Criteria

1. WHEN an image run succeeds, THE Platform SHALL store the test metrics `accuracy`, `balanced_accuracy`, `precision_macro`, `recall_macro`, `f1_macro` and `f1_weighted`, and `train_score`.
2. THE Platform SHALL store a report with the per-class precision, recall, F1 and support, the confusion matrix when there are at most 50 classes, and the ROC curves in the same shape as the tabular classification report.
3. THE Platform SHALL store the history of each epoch with the training loss, validation loss, training accuracy and validation accuracy.
4. THE Platform SHALL store the data information: the image count per split, the class names and counts, `img_size`, and the number of epochs actually run.
5. THE Platform SHALL store the model information: the model id, the parameters used, the device, `gpu_fallback`, the file name, the SHA-256 and the size.
6. THE Platform SHALL show runs of image experiments in the existing experiment list, run list and compare page with the same sorting by metric.

### Requirement 9: ความถูกต้องของไฟล์โมเดล

**User Story:** ในฐานะผู้ดูแลระบบ ฉันต้องการให้ไฟล์โมเดลที่ถูกแก้ไขรันโค้ดบนเซิร์ฟเวอร์ไม่ได้

#### Acceptance Criteria

1. THE Platform SHALL save an Image_Bundle as `runs/<run_id>/model.pt` holding only tensors and plain values (no pickled objects) and SHALL store its SHA-256 beside the run.
2. WHEN the Platform loads an Image_Bundle, THE Platform SHALL verify the file against the stored SHA-256 before reading it, and SHALL read it in a mode that refuses pickled objects.
3. IF the file is missing or its SHA-256 differs, THEN THE Platform SHALL refuse with code `training.model_corrupt` and SHALL NOT load it.
4. IF the bundle holds an architecture name that is not in the catalog or a number of classes that does not match its class list, THEN THE Platform SHALL refuse to load it with code `training.model_corrupt`.

### Requirement 10: ทำนายภาพเดียว

**User Story:** ในฐานะผู้ใช้ ฉันต้องการลากภาพมาวางแล้วเห็นว่าโมเดลทายว่าอะไร

#### Acceptance Criteria

1. WHEN a User with a Read_Action right on the run sends one image, THE Platform SHALL return the top `k` classes (default 3, at most the number of classes) with their probabilities in descending order.
2. THE Platform SHALL return probabilities that are between 0 and 1 and add up to 1 within a tolerance of 0.000001.
3. THE Platform SHALL apply the same resize and normalization as in training, without augmentation.
4. IF the image is larger than `MLTP_PREDICT_IMAGE_MAX_BYTES`, THEN THE Platform SHALL refuse it with status 413 and code `image.too_large`.
5. IF the file is not a Supported_Image or cannot be decoded, THEN THE Platform SHALL refuse it with status 422 and code `image.unreadable`.
6. IF the run is not an image run or has not succeeded, THEN THE Platform SHALL refuse with code `training.model_unavailable`.
7. THE Platform SHALL keep a recently used model loaded and verified by its SHA-256 so repeated predictions do not reload it.

### Requirement 11: ทำนายทั้งโฟลเดอร์

**User Story:** ในฐานะนักวิเคราะห์ ฉันต้องการทำนายภาพจำนวนมากและรับไฟล์ผลลัพธ์

#### Acceptance Criteria

1. WHEN a User with an Edit_Action right on the run's project starts a batch prediction with an Image_Dataset version (labeled or flat) as the input, THE Platform SHALL enqueue a job in the project and SHALL return 202.
2. THE Platform SHALL process the images in batches of bounded memory and SHALL write a result file in CSV or Parquet with the columns `path`, `prediction`, `probability` and one `probability_<class>` per class, and the original `label` when the input has one.
3. WHEN the job succeeds, THE Platform SHALL serve the result through the existing predictions download endpoint to a User with a Read_Action right on the job.
4. IF an image in the input cannot be read at prediction time, THEN THE Platform SHALL write the row with an empty prediction and an error note, and SHALL continue with the other images.
5. WHILE the job runs, THE Platform SHALL report progress and SHALL stop when the User cancels it.

### Requirement 12: โปรเจคและสิทธิ์

**User Story:** ในฐานะ owner ของโปรเจค ฉันต้องการให้ภาพและโมเดลภาพอยู่ภายใต้สิทธิ์เดียวกับข้อมูลอื่น

#### Acceptance Criteria

1. THE Platform SHALL assign every Image_Dataset, import job, training job and prediction job to a project and SHALL apply the same permission rules as for table datasets.
2. WHILE a User holds the `viewer` Project_Role, THE Platform SHALL allow reading the profile, the Manifest, the images, the runs and the model information, and SHALL allow predicting one image and downloading the model, and SHALL refuse import, training, batch prediction and deletion with 403 `auth.forbidden`.
3. IF a User who is not a member of the project requests an image, a dataset or a run of that project, THEN THE Platform SHALL respond with the same status and code as for a resource that does not exist.

### Requirement 13: ลบและเก็บกวาด

**User Story:** ในฐานะผู้ใช้ ฉันต้องการลบชุดภาพและโมเดลโดยไม่ทิ้งไฟล์ค้างบนดิสก์

#### Acceptance Criteria

1. WHEN a User deletes an Image_Dataset, THE Platform SHALL remove its versions, its image files, its experiments, its runs and their model files.
2. WHEN a User deletes an image run, THE Platform SHALL remove its model file and its prediction files.
3. IF an import, a training or a prediction job that uses the dataset is queued or running, THEN THE Platform SHALL refuse the deletion with status 409.
4. WHEN the worker starts, THE Platform SHALL mark an import left in `processing` by a stopped worker as failed and SHALL remove its partial files, as it does for tables.

### Requirement 14: การติดตั้งและการใช้ GPU

**User Story:** ในฐานะผู้ดูแลระบบ ฉันต้องการเลือกติดตั้งส่วนภาพ และใช้ GPU ได้เมื่อมี

#### Acceptance Criteria

1. THE Platform SHALL declare PyTorch, torchvision and Pillow as an optional extra named `vision` and SHALL start and serve tabular features when the extra is not installed.
2. WHERE the extra is not installed, THE Platform SHALL show in the system information that image training is unavailable and SHALL refuse image runs and image predictions with code `training.library_missing`.
3. THE Platform SHALL report in the training system information the PyTorch version, whether CUDA is usable, and the name and memory of each GPU.
4. THE Platform SHALL provide `scripts/download_pretrained.py` with a group for the PyTorch weights, SHALL verify each downloaded file against the hash published for it, and SHALL report the status of each file with `--list`.
5. THE Docker image SHALL install the CPU build of PyTorch by default and SHALL document how to install the CUDA build and how to use the GPU compose file.
6. THE README SHALL describe the import layout, the limits, the settings and the commands to install the `vision` extra and the weights.

### Requirement 15: หน้าจอ

**User Story:** ในฐานะผู้ใช้ ฉันต้องการทำงานกับภาพผ่านหน้าเว็บเดียวกับตาราง

#### Acceptance Criteria

1. THE Web_App SHALL let a User choose, on the datasets page, whether to import a table (CSV), images from a zip, or images from a folder on the server, and SHALL show the import progress.
2. WHEN a dataset is an Image_Dataset, THE Web_App SHALL show on its page the class counts, the size statistics, a paged gallery of thumbnails with the class label, and the Manifest table, and SHALL hide the prepare action.
3. WHEN a User starts training on an Image_Dataset, THE Web_App SHALL show the image models and their parameters from the model list endpoint, the device choice, and a note that CPU training is slow.
4. THE Web_App SHALL show an image run with its metrics, the confusion matrix, the per-class table and a chart of the loss and accuracy per epoch.
5. THE Web_App SHALL let a User drop one image on the predict page of an image run and see the top classes with their probabilities, and start a batch prediction on an Image_Dataset.
6. WHILE the current User holds the `viewer` Project_Role, THE Web_App SHALL hide the controls of every Edit_Action for images.
7. THE Web_App SHALL provide every new text in Thai, English and Chinese with the same keys in each language, and SHALL show the translated message for every new error code.

### Requirement 16: ขีดจำกัดทรัพยากร

**User Story:** ในฐานะผู้ดูแลระบบ ฉันต้องการกำหนดเพดานเพื่อให้ผู้ใช้ 4-5 คนใช้เครื่องร่วมกันได้

#### Acceptance Criteria

1. THE Platform SHALL provide the settings `MLTP_IMAGE_MAX_ARCHIVE_BYTES`, `MLTP_IMAGE_MAX_UNCOMPRESSED_BYTES`, `MLTP_IMAGE_MAX_FILES`, `MLTP_IMAGE_MAX_PIXELS`, `MLTP_PREDICT_IMAGE_MAX_BYTES` and `MLTP_IMAGE_WORKERS` (data loader processes), each with a safe default.
2. THE Platform SHALL run image training and prediction jobs under the same limit of concurrent jobs as other jobs (`MLTP_MAX_CONCURRENT_JOBS`).
3. THE Platform SHALL train each run in a separate process that is stopped and cleaned up when the run ends, fails or is cancelled, so GPU memory is released.
4. WHILE importing 10,000 images, THE Platform SHALL hold only one image at a time in memory.
