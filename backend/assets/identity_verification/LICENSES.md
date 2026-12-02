# Identity Verification Bundled Assets & Licenses

All verification models, OCR traineddata files, and browser assets in RentHub are bundled locally so verification runs completely offline without calling any external KYC, OCR, or face API.

| Component | Version / Snapshot | Path in Repository | License | Commercial Use | SHA-256 |
|---|---|---|---|---|---|
| OpenCV YuNet Face Detector | `2023mar` | `backend/assets/identity_verification/models/face_detection_yunet_2023mar.onnx` | **MIT License** (`opencv/opencv_zoo`, Shiqi Yu) | Permitted | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| OpenCV SFace Face Recognizer | `2021dec` | `backend/assets/identity_verification/models/face_recognition_sface_2021dec.onnx` | **Apache-2.0 License** (`opencv/opencv_zoo`, Yaoyao Zhong) | Permitted *(Note: benchmark on target demographics before enabling auto-approval)* | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |
| Tesseract OCR `eng` (`tessdata_fast`) | `tessdata_fast` | `backend/assets/identity_verification/tessdata/eng.traineddata` | **Apache-2.0 License** (`tesseract-ocr/tessdata_fast`) | Permitted | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` |
| Tesseract OCR `ben` (`tessdata_fast`) | `tessdata_fast` | `backend/assets/identity_verification/tessdata/ben.traineddata` | **Apache-2.0 License** (`tesseract-ocr/tessdata_fast`) | Permitted | `31163084c279aaebd376216f0c3d5c17ad4b5fee8db49dae79c20000b5de5964` |
| MediaPipe Face Mesh Runtime (`@mediapipe/face_mesh`) | `0.4.1633559619` | `frontend/public/mediapipe/face_mesh/` | **Apache-2.0 License** (`@mediapipe/face_mesh`) | Permitted | Local copy from `node_modules/@mediapipe/face_mesh` |

## Supported Bangladesh NID Document Formats (Document Screening)

Only the front side of the following Bangladesh NID card formats is supported for automated screening:
1. **`BD_NID_SMART_CARD_FRONT`** — Bangladesh Smart National ID Card (front side, CR80 landscape ratio, bilingual Bangla + English header/fields, 10-digit Smart NID or 13/17-digit NID number, left-side designated portrait photograph).
2. **`BD_NID_CLASSIC_FRONT`** — Bangladesh Classic Laminated National ID Card (front side, landscape ratio, Bangla/English official header + `নাম`/`Name`, `পিতা`/`মাতা`, `Date of Birth`/`জন্ম তারিখ`, 13- or 17-digit `ID NO`, left-side designated portrait photograph).

Back sides, passports, driving licenses, student IDs, web/app screenshots, and partial/unreadable captures are **not** supported and are rejected at the document screening step before opening the camera.
