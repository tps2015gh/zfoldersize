# อธิบาย YuNet และวิดีโอ YouTube แบบมือใหม่

**อัปเดตล่าสุด:** 2026-12-24 (เวลาไทย UTC+7) · **เวอร์ชันโปรเจกต์:** 1.1.0  
**เขียนโดย:** DeepSeek V4.1 Flash 1214 (`opencode-go` / `deepseek-v4.1-flash`)  
**English version:** [docs/YUNET_EXPLAINED.md](YUNET_EXPLAINED.md)

เอกสารนี้อธิบายสำหรับคนที่เพิ่งเริ่มเรียน computer vision / AI ว่า

1. วิดีโอ YouTube ที่อ้างถึงสอนอะไร
2. ไฟล์ `yunet.onnx` คืออะไร ทำอะไรได้
3. ทำไม YuNet ถึงดีและมีคนใช้กันเยอะ
4. ทำไมโปรเจกต์ `zfoldersize` (ฟีเจอร์ Image sort) เลือกใช้ YuNet

---

## 1) วิดีโอ YouTube ที่เกี่ยวข้อง

**ลิงก์:** https://www.youtube.com/watch?v=BvaqhwGFj48

| รายการ | ข้อมูล |
|---|---|
| ชื่อคลิป | **OPENCV & C++ TUTORIALS - 165 \| YuNet Face Detector \| Landmark Detection** |
| ช่อง | **Computer Vision Lab** — https://www.youtube.com/@computervisionlab2119 |
| หัวข้อ | การใช้ **YuNet Face Detector** ร่วมกับ **OpenCV (C++)** และการตรวจ **landmark** (จุดสำคัญบนใบหน้า) |
| ระดับ | tutorial / สาธิตการใช้งานจริงในซีรีส์ OpenCV & C++ ตอนที่ 165 |

### วิดีโอนี้สอนอะไร (สรุปแบบเข้าใจง่าย)

วิดีโอเป็นบทเรียนการใช้ตัวตรวจจับใบหน้า **YuNet** ผ่าน OpenCV โดยใช้ภาษา **C++**
เนื้อหาหลักที่ผู้เรียนจะได้เห็นคือ:

- โหลดโมเดล `yunet.onnx` เข้ากับ OpenCV (`cv2.FaceDetectorYN` ใน Python /
  `FaceDetectorYN` ใน C++)
- ป้อนรูปภาพหรือกล้องเข้าไปให้โมเดลตรวจใบหน้า
- อ่านผลลัพธ์: **กรอบสี่เหลี่ยมรอบใบหน้า (bounding box)**,
  **คะแนนความมั่นใจ (confidence score)** และ **landmark 5 จุด** ของใบหน้า
  (ตาซ้าย/ขวา, ปลายจมูก, มุมปากซ้าย/ขวา)
- วาดกรอบ/จุด landmark ลงบนภาพ และปรับค่า threshold ต่าง ๆ

**หมายเหตุสำหรับมือใหม่:** ในวิดีโอใช้ภาษา C++ แต่แนวคิดและชื่อฟังก์ชันเหมือนกับ
Python ที่โปรเจกต์นี้ใช้ (`cv2.FaceDetectorYN_create` / `cv2.FaceDetectorYN`)
ดังนั้นดูวิดีโอเพื่อเข้าใจหลักการและลำดับขั้นตอนได้เลย แล้วมาลองใช้เวอร์ชัน Python
ในโปรเจกต์นี้ได้ทันที

> ถ้าดูวิดีโอแล้วอยากเห็นโค้ด Python จริง ให้ดูหัวข้อ "โปรเจกต์นี้ใช้ YuNet ยังไง"
> ด้านล่างของไฟล์นี้

---

## 2) `yunet.onnx` คืออะไร

**YuNet** คือโมเดล AI ขนาดเล็กสำหรับ **ตรวจจับใบหน้า (face detection)**
ถูกพัฒนาโดย Shiqi Yu และทีม (paper: *YuNet: A tiny millisecond-level face
detector*, Wu, Peng & Yu, 2023)

ส่วน **`yunet.onnx`** คือ "ไฟล์น้ำหนักของโมเดล" (trained model weights) ที่แปลงมา
อยู่ในรูปแบบ **ONNX** (Open Neural Network Exchange) เพื่อให้โปรแกรมต่าง ๆ
เช่น OpenCV นำไปรันได้โดยไม่ต้องมีโค้ดฝึกโมเดล

ในโปรเจกต์นี้ไฟล์ `yunet.onnx` มีขนาดเพียง **232,589 bytes (~0.23 MB)**
และมีที่มาจาก OpenCV Zoo:

- แหล่งที่มา: https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- ไฟล์ต้นทาง: `face_detection_yunet_2023mar.onnx`
- สัญญาอนุญาต: **MIT License** © 2020 Shiqi Yu

### YuNet ทำอะไรได้

- หา **ตำแหน่งใบหน้า** ในภาพ/วิดีโอ/กล้อง แล้วคืนค่าเป็นกรอบสี่เหลี่ยม
- บอก **คะแนนความมั่นใจ** ว่าเป็นใบหน้าแค่ไหน (เช่น `0.92`)
- บอก **landmark 5 จุด** (ตาซ้าย, ตาขวา, ปลายจมูก, มุมปากซ้าย, มุมปากขวา)
- ตรวจใบหน้าหลายใบในภาพเดียวได้
- ตรวจจับใบหน้าที่มีขนาดประมาณ **10x10 ถึง 300x300 พิกเซล** (ตาม model card)
- ทำงานบน **CPU** ได้เร็วมาก (ระดับมิลลิวินาทีต่อภาพในภาพทั่วไป)

### YuNet ทำอะไรไม่ได้ (สำคัญมาก!)

- **ไม่ได้บอกว่าเป็นใคร** — ไม่มีการจดจำใบหน้า / identity recognition
- **ไม่ได้บอกอารมณ์** หรือเพศ/อายุ
- **ไม่ได้แยกประเภทภาพ** เช่น อาหาร/สัตว์/สถานที่ (งานนั้นเป็นของ CLIP ในโปรเจกต์นี้)
- ไม่ได้ "เข้าใจ" ภาพแบบ Generative AI และไม่สร้างข้อความ/เสียง

> คิดง่าย ๆ: YuNet = **"ตัวตรวจใบหน้า (face detector)"** ที่ตอบคำถามว่า
> *"ในภาพนี้มีหน้าคนอยู่ตรงไหน กี่หน้า มั่นใจแค่ไหน"* เท่านั้น

---

## 3) ทำไม YuNet ถึงดี และทำไมหลายคนใช้

### ข้อดีเด่น ๆ

1. **เล็กมาก** — โมเดลประมาณ 0.23 MB โหลดเร็ว เก็บง่าย ส่งต่อง่าย
2. **เร็ว** — ออกแบบมาให้ตรวจใบหน้าได้ระดับมิลลิวินาที บน CPU ธรรมดา
   ไม่ต้องมีการ์ดจอแรง ๆ
3. **แม่นในระดับดีมาก** — ใน WIDER Face validation set model card รายงาน
   AP ประมาณ **0.834 (easy), 0.824 (medium), 0.708 (hard)** ซึ่งเป็นค่าที่ดี
   สำหรับโมเดลขนาดจิ๋ว
4. **มากับ OpenCV** — ใช้ผ่าน `cv2.FaceDetectorYN` ได้ตรง ๆ ไม่ต้องประกอบ
   pipeline ยาว ๆ เอง (OpenCV เป็นไลบรารี computer vision ที่คนใช้กันทั่วโลก)
5. **ทำงานออฟไลน์ได้** — เมื่อมีไฟล์โมเดลแล้ว รันในเครื่องได้เลย ไม่ต้องส่งรูปขึ้น cloud
   เหมาะกับงานส่วนตัวและงานที่ต้องการความเป็นส่วนตัว
6. **สัญญาอนุญาต MIT** — ใช้ง่าย เข้ากับโปรเจกต์ MIT แบบนี้ได้
7. **ได้ landmark มาด้วย** — ไม่ได้มีแค่กรอบ แต่ได้จุดตา/จมูก/ปาก ช่วยงานจัดตำแหน่ง
   ใบหน้า, crop รูป, หรือทำ effect ได้
8. **มีชุมชนและเอกสารรองรับ** — อยู่ใน OpenCV Zoo, มี paper, มีเดโม Python/C++,
   และมีวิดีโอสอนอย่างคลิปด้านบน

### ทำไมคนจำนวนมากเลือกใช้

- **นักพัฒนาทั่วไป:** อยากได้ face detector ที่ "ใส่แล้วรันได้" ไม่ต้องเทรนโมเดลเอง
  และไม่กินทรัพยากรเครื่อง
- **งานแบบ real-time:** กล้องเว็บแคม, ระบบนับคน, ตรวจว่ามีคนอยู่ในเฟรม,
  เบลอใบหน้าในวิดีโอ ฯลฯ
- **งานเตรียมภาพ (preprocessing):** ตัดกรอบรูป portrait, จัดตำแหน่งใบหน้าก่อนส่งให้โมเดลอื่น,
  ทำ dataset สำหรับงาน recognition
- **งานออฟไลน์/ความเป็นส่วนตัว:** ประมวลผลในเครื่อง ไม่ต้องพึ่ง API ภายนอก
- **ผู้เริ่มต้น:** API ไม่ซับซ้อน มีตัวอย่างทั้ง Python และ C++ และใช้คู่กับ OpenCV
  ที่หลายคนมีอยู่แล้ว

---

## 4) ทำไมโปรเจกต์ `zfoldersize` ถึงใช้ YuNet

ฟีเจอร์ **Image sort (AI)** ของ `zfoldersize` มีเป้าหมายว่า:

> "แยกรูปเก่าที่ไม่ใช่คนไปเก็บเป็นหมวดหมู่บนดิสก์/SD card โดยที่ **รูปคนต้องถูกเก็บไว้ที่เดิม**"

การจะทำแบบนั้นได้ ต้องมีตัวตรวจว่า "รูปนี้มีคนไหม" ที่:

| ความต้องการของโปรเจกต์ | YuNet ตอบโจทย์อย่างไร |
|---|---|
| ต้องเก็บรูปคนไว้ให้ปลอดภัย (เน้นไม่พลาด) | ตรวจใบหน้าได้แม่นและเร็ว ใช้เป็นสัญญาณหลัก: เจอใบหน้า → `PERSON` → เก็บไว้ |
| ต้องทำงานออฟไลน์ ไม่ส่งรูปขึ้น cloud | รันบน CPU ในเครื่องได้เลย |
| ต้อง deterministic / อธิบายได้ | เป็นโมเดล inference ตรงไปตรงมา ไม่มี randomness; เก็บ `face_count`, `reason`, `top3` ไว้ใน manifest |
| ต้องไม่หนักเครื่อง | `yunet.onnx` แค่ ~0.23 MB เทียบกับโมเดล ONNX ที่ดาวน์โหลดทั้งหมด ~156 MB (~149 MiB) (CLIP vision + text + tokenizer) |
| ต้องใช้ของที่มีอยู่แล้ว/ติดตั้งง่าย | โปรเจกต์ใช้ OpenCV อยู่แล้วสำหรับอ่านภาพ เลยใช้ `cv2.FaceDetectorYN` ได้ทันที |
| ต้องเข้ากับสัญญาอนุญาต MIT | YuNet เป็น MIT |
| ต้องไม่ระบุตัวบุคคล (privacy) | YuNet เป็นแค่ face detection ไม่มีข้อมูล identity/ชื่อคน |

### ลำดับการตัดสินในโปรเจกต์นี้

โค้ดอยู่ใน `zfoldersize/imagesort.py`:

1. **YuNet ตรวจใบหน้า** ในภาพ (ย่อภาพไม่ให้ด้านยาวเกิน `--face-max-side` ค่าเริ่มต้น 960)
2. นับเฉพาะใบหน้าที่มีคะแนน ≥ `--face-score` (ค่าเริ่มต้น 0.5)
3. ถ้า `face_count > 0` → ป้าย **`PERSON`** → **เก็บไว้ที่โฟลเดอร์ต้นทางเสมอ**
4. ถ้าไม่เจอใบหน้า → ใช้ **CLIP ViT-B/32 quantized** ช่วยจัดหมวด
   (Food, Animals, Places, Vehicles, Objects, Docs/Screens, Other)
   และถ้า CLIP ให้อันดับ 1 เป็น `PERSON` ก็ยังเก็บไว้เช่นกัน
5. รูปที่อ่านไม่ได้ → `10_Unreadable` → เก็บไว้เสมอ

พูดง่าย ๆ: **YuNet เป็นด่านแรกที่ช่วยปกป้องรูปคน** ส่วน CLIP ช่วยจัดหมวดรูปอื่น
ที่ไม่ใช่คน

---

## 5) โปรเจกต์นี้ใช้ YuNet ยังไง (โค้ดจริงแบบย่อ)

ใน `zfoldersize/imagesort.py`:

```python
# 1) โหลดโมเดล YuNet ผ่าน OpenCV (ไม่ต้อง import torch/tensorflow)
self.det = cv2.FaceDetectorYN_create(
    str(yunet),          # path ของ models/yunet.onnx
    "",
    (self.face_max_side, self.face_max_side),
    max(0.1, self.face_score - 0.05),
    0.3,
    5000,
)

# 2) นับใบหน้าในภาพ
def _face_count(self, img):
    height, width = img.shape[:2]
    scale = min(1.0, self.face_max_side / float(max(height, width)))
    if scale < 1.0:
        small = cv2.resize(img, (int(width * scale), int(height * scale)))
    else:
        small = img
    self.det.setInputSize((small.shape[1], small.shape[0]))
    _ok, faces = self.det.detect(small)
    if faces is None or len(faces) == 0:
        return 0
    # คอลัมน์ที่ 14 (ดัชนี 14) คือคะแนนความมั่นใจของแต่ละหน้า
    return int((faces[:, 14] >= self.face_score).sum())
```

แล้วกฎตัดสินใน `decide_label()`:

```python
if face_count > 0:
    return "PERSON", f"face:{face_count}"
```

### วิธีใช้ผ่าน CLI

```powershell
# ตรวจความพร้อมก่อน
py -m zfoldersize imagesort check

# จำแนกรูป (ไม่ย้ายไฟล์)
py -m zfoldersize imagesort classify "D:\Photos" `
    --subfolders DCIM,Pictures -m manifest.jsonl -s summary.json

# ถ้าอยากให้ตรวจใบหน้าไวขึ้น/ละเอียดขึ้น ปรับได้:
#   --face-max-side 960   (ค่าเริ่มต้น: ยิ่งใหญ่ยิ่งช้าแต่จับใบหน้าเล็กได้ดีขึ้น)
#   --face-score 0.5      (ค่าเริ่มต้น: ยิ่งสูงยิ่งเข้มงวด / ยิ่งต่ำยิ่งจับได้เยอะขึ้น)
```

### วิธีใช้ผ่าน GUI

แท็บ **Image sort (AI)** → **Check setup** → **1. Classify (no moves)** →
**2. Dry-run archive** → **3. Apply archive…**

ดูรายละเอียดทั้งหมดใน [README_TH.md](../README_TH.md) และ
[docs/GUI_GUIDE_TH.md](GUI_GUIDE_TH.md)

---

## 6) คำศัพท์มือใหม่ (Glossary)

| คำ | ความหมายง่าย ๆ |
|---|---|
| **Model / โมเดล** | "สมอง" ที่ผ่านการฝึกมาแล้ว ใช้ทำนายผลจากข้อมูลใหม่ |
| **Weights / น้ำหนัก** | ตัวเลขภายในโมเดลที่ได้จากการฝึก; `yunet.onnx` เก็บสิ่งนี้ |
| **ONNX** | รูปแบบไฟล์โมเดลกลางที่โปรแกรมหลายภาษา/หลายเฟรมเวิร์กอ่านได้ |
| **Inference** | การเอาโมเดลที่ฝึกแล้วมารันกับภาพใหม่เพื่อทำนายผล (ไม่ใช่การฝึก) |
| **Face detection** | หาว่า "มีหน้าคนตรงไหน" (กรอบ + คะแนน) |
| **Face recognition / identity** | บอกว่า "หน้า זהคือใคร" — โปรเจกต์นี้ **ไม่ทำ** |
| **Bounding box** | กรอบสี่เหลี่ยมรอบใบหน้า (x, y, กว้าง, สูง) |
| **Landmark** | จุดอ้างอิงบนใบหน้า เช่น ตา จมูก ปาก (YuNet ให้ 5 จุด) |
| **Confidence score** | คะแนนความมั่นใจ 0–1 ว่าสิ่งที่ตรวจเจอเป็นใบหน้าจริง |
| **Threshold** | ค่าต่ำสุดที่จะยอมรับผล เช่น `--face-score 0.5` |
| **AP (Average Precision)** | ตัววัดความแม่นของการตรวจจับ ยิ่งสูงยิ่งดี |
| **Quantized** | โมเดลที่บีบขนาดตัวเลขลงเพื่อลดพื้นที่/เพิ่มความเร็ว (ใช้กับ CLIP ในโปรเจกต์นี้) |
| **CPUExecutionProvider** | การสั่ง ONNX Runtime ให้รันบน CPU ปกติ ไม่ต้องใช้ GPU |

---

## 7) ข้อจำกัดและคำถามที่พบบ่อย (FAQ)

**Q: YuNet พลาดใบหน้าบ้างไหม?**  
มีโอกาส เช่น ใบหน้าเล็กมาก อยู่ในที่มืด มุมด้านข้าง ถูกบัง หรือเบลอ
นี่คือเหตุผลที่โปรเจกต์นี้มี CLIP เป็นสัญญาณเสริม และให้ผู้ใช้ดู dry-run ก่อนย้ายไฟล์จริง

**Q: เจอใบหน้าบนโปสเตอร์/รูปวาด/จอภาพ แล้วจะเก็บรูปนั้นไว้ไหม?**  
อาจเก็บไว้ (จัดเป็น `PERSON`) ซึ่งเป็นด้านที่ปลอดภัยกว่า เพราะเป้าหมายคือไม่ย้ายรูปคนออกไปผิดที่
ถ้าเก็บมากขึ้นเล็กน้อย ผู้ใช้สามารถดู manifest/dry-run แล้วจัดการเองได้

**Q: ทำไมไม่ใช้ face recognition บอกชื่อคนในรูป?**  
เพราะโปรเจกต์นี้เป็นเครื่องมือจัดระเบียบรูปส่วนตัว ไม่ใช่ระบบระบุตัวตน
และเพื่อเลี่ยงปัญหาความเป็นส่วนตัว/ความยินยอม/ความผิดพลาดสูง

**Q: ทำไมใช้ YuNet ไม่ใช้ Haar Cascade แบบเก่า?**  
Haar เป็นวิธีคลาสสิกที่เบา แต่มักจะมีความแม่นต่ำกว่าในสภาพแสง/มุมที่หลากหลาย
และไม่ได้ landmark ในตัว; YuNet ทันสมัยกว่า แม่นกว่า และเล็กพอ ๆ กัน

**Q: ทำไมไม่ใช้ MediaPipe หรือ MTCNN?**  
เป็นทางเลือกที่ดีเช่นกัน แต่โปรเจกต์นี้ใช้ OpenCV + ONNX Runtime อยู่แล้วสำหรับอ่านภาพและ CLIP
YuNet จึงเสียบเข้ากับ stack เดิมได้ง่ายที่สุด ไม่เพิ่ม dependency ก้อนใหญ่ และมีสัญญาอนุญาต MIT

**Q: `face_detection_yunet_2023mar.onnx` ต่างจากตัวใหม่ ๆ ไหม?**  
เป็นรุ่นที่มี input shape คงที่ ใช้กับ OpenCV 4.x ได้เสถียรและเป็นไฟล์ที่โปรเจกต์นี้ตรวจ SHA-256 ไว้
ผู้สนใจสามารถอ่านรายละเอียดรุ่นใหม่ใน OpenCV Zoo ได้

**Q: ต้องเทรนโมเดลเองไหม?**  
ไม่ต้อง ไฟล์ `yunet.onnx` ถูกฝึกมาแล้ว ดาวน์โหลดผ่าน
`py -m zfoldersize imagesort download` และตรวจ SHA-256 อัตโนมัติ

**Q: ปลอดภัยไหมที่รูปจะถูกส่งออกไปที่อื่น?**  
ไม่มีการส่งรูปออกไปตอน classify/archive; ใช้อินเทอร์เน็ตแค่ตอนดาวน์โหลดโมเดลเท่านั้น

---

## 8) แหล่งเรียนรู้เพิ่มเติม

- วิดีโอ YouTube: **OPENCV & C++ TUTORIALS - 165 | YuNet Face Detector | Landmark Detection**  
  https://www.youtube.com/watch?v=BvaqhwGFj48
- OpenCV Zoo — YuNet model card & license:  
  https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- ต้นทางโมเดล/การฝึก (ShiqiYu/libfacedetection.train):  
  https://github.com/ShiqiYu/libfacedetection.train
- ไลบรารีต้นทาง: https://github.com/ShiqiYu/libfacedetection
- Paper: Wu, Peng & Yu (2023), *YuNet: A tiny millisecond-level face detector*,
  Machine Intelligence Research — https://link.springer.com/article/10.1007/s11633-023-1423-y
- เอกสาร OpenCV `FaceDetectorYN`:  
  https://docs.opencv.org/4.x/df/d20/classcv_1_1FaceDetectorYN.html

---

## สรุปสั้น ๆ

- **วิดีโอ YouTube:** สอนใช้ YuNet face detector + landmark detection ใน OpenCV (C++)
- **`yunet.onnx`:** โมเดลตรวจใบหน้าขนาดจิ๋ว ~0.23 MB (MIT) จาก OpenCV Zoo
- **ทำอะไร:** หากรอบใบหน้า + คะแนน + landmark 5 จุด ไม่บอกว่าเป็นใคร
- **ดียังไง:** เล็ก เร็ว แม่น ใช้ CPU ได้ ออฟไลน์ ใช้กับ OpenCV ง่าย
- **ทำไมโปรเจกต์นี้ใช้:** เพื่อเป็นด่านแรกที่เก็บรูปคน (`PERSON`) ไว้ให้ปลอดภัย
  ทำงานออฟไลน์ deterministic และเข้ากับ MIT/OpenCV stack ของโปรเจกต์

สัญญาอนุญาตของเอกสารนี้: MIT (ดู [LICENSE](../LICENSE))  
Third-party notices: [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)
