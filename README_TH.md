# zfoldersize

[![Tests](https://github.com/tps2015gh/zfoldersize/actions/workflows/tests.yml/badge.svg)](https://github.com/tps2015gh/zfoldersize/actions/workflows/tests.yml)
[![Release](https://img.shields.io/github/v/release/tps2015gh/zfoldersize)](https://github.com/tps2015gh/zfoldersize/releases)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English (README.md)](README.md) | **ภาษาไทย**

**Repository:** https://github.com/tps2015gh/zfoldersize  
**เวอร์ชัน:** 1.1.0 · **อัปเดตล่าสุด:** 2026-12-24 (เวลาไทย UTC+7)

**เอกสาร:** [คู่มือ GUI ภาษาไทย](docs/GUI_GUIDE_TH.md) · [GUI guide — English](docs/GUI_GUIDE.md) · [คู่มือมือใหม่: YuNet + วิดีโอ YouTube](docs/YUNET_EXPLAINED_TH.md) · [Beginner guide: YuNet + YouTube video](docs/YUNET_EXPLAINED.md) · [CI workflows](docs/CI_WORKFLOWS.md) · [AI notes](AI.md) · [ปรัชญาโปรเจกต์ (Soul)](Soul.MD) · [สถาปัตยกรรม (architech.md)](architech.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

เครื่องมือสำรวจขนาดโฟลเดอร์และดิสก์แบบใช้ง่าย — เหมือน `du` บน Linux
แต่มี GUI, HTML report แบบเจาะดูโฟลเดอร์ย่อยได้, ตัววางแผน **what-if**
สำหรับลบ/ย้ายอย่างปลอดภัย และ **ตัวแยกประเภทภาพถ่ายด้วย AI ในเครื่อง (ออปชัน)** เพิ่มมา

- 🔍 สแกนโฟลเดอร์ใดก็ได้ แล้วดูว่าโฟลเดอร์ย่อยไหนกินพื้นที่มากที่สุด
- 📄 สร้าง **ไฟล์ HTML เดียวแบบ self-contained** มี tree แบบขยาย/ยุบได้
- 🧪 **จำลอง** การลบ/ย้าย: ดูพื้นที่ดิสก์จริงและพื้นที่ว่างที่คาดว่าจะเหลือแบบสด ๆ
- 🗂️ วางแผน **ลบ** โฟลเดอร์ หรือ **ย้าย** โฟลเดอร์เข้ากลุ่มที่มีชื่อ (การย้าย *ต้อง* มี target)
- 📤 ส่งออกแผนเป็น **JSON**, **CSV** หรือ **PowerShell script** (ค่าเริ่มต้นเป็น dry-run)
- 🖼️ **Image sort (AI) — ออปชัน:** แยก **รูปคน (PERSON)** ที่เก็บไว้ที่เดิม ออกจากรูปเก่าที่ไม่ใช่คน แล้วย้ายรูปอื่นเข้าหมวดหมู่บนดิสก์/SD card — ทำงานในเครื่อง, deterministic, ใช้ CPU, ไม่มีข้อความ/เสียงจากโมเดล
- 🧩 ตัวหลักใช้ **Python standard library ล้วน** — ไม่ต้อง `pip install` (tkinter มากับ Python อยู่แล้ว) เฉพาะฟีเจอร์ Image sort ที่ต้องลงแพ็กเกจ/โมเดลเพิ่ม

---

## เริ่มต้นเร็ว

```bat
cd E:\zfoldersize
py main.py                 & rem เปิด GUI
py main.py "E:\Photos"     & rem เปิด GUI พร้อมใส่ root folder
```

หรือเปิด GUI โดยไม่ใส่อาร์กิวเมนต์:

```bat
py -m zfoldersize
```

ต้องใช้ **Python 3.9+** ที่มี tkinter (Python บน Windows/macOS/Linux มาพร้อมอยู่แล้ว)
ทดสอบกับ Python 3.12 บน Windows

### ขั้นตอนใช้งาน GUI (ตัวหลัก)

1. **Root folder** → *Browse…* → เลือกโฟลเดอร์ → **Scan** (`F5`)
2. ตาราง tree แสดงขนาด จำนวนไฟล์/โฟลเดอร์ และ % ของ root คลิกหัวคอลัมน์เพื่อเรียงลำดับ
   คลิกศรหน้าโฟลเดอร์เพื่อเจาะดูข้างใน คลิกขวา → *Open in File Explorer* / *Copy full path*
3. **ทำเครื่องหมายเพื่อจำลองแผน**:
   - คลิกขวา → **Mark for Delete** (หรือกด `Delete` เพื่อยกเลิกเครื่องหมาย)
   - คลิกขวา → **Mark for Move →** กลุ่มที่สร้างไว้ (สร้างกลุ่มที่แท็บ **Move groups**
     ต้องมีชื่อกลุ่มและ **target folder**; ถ้าไม่มี target ระบบจะปฏิเสธการย้าย)
4. ดู **Live disk dashboard**: พื้นที่ใช้จริงอัปเดตอัตโนมัติ พร้อมแถบพื้นที่ว่างที่คาดการณ์หลังทำตามแผน
   และแสดงผลราย volume (การย้ายจะคืนพื้นที่ drive ต้นทางเมื่อ target อยู่คนละ drive)
5. **ส่งออก**:
   - `Ctrl+H` → HTML report self-contained (เปิดในเบราว์เซอร์)
   - `Ctrl+S` → JSON plan manifest (เมนู File มี CSV และ PowerShell ด้วย)
6. ถ้าจะ **ทำจริง** ให้กด **Apply now…** ในแท็บ Plan (หรือ *File → Apply CURRENT plan now…*)
   ต้องยืนยันสองครั้ง และสามารถ export JSON ไป `apply` จาก CLI/PowerShell ได้
   การทำเครื่องหมายอย่างเดียวไม่ลบ/ย้ายไฟล์
7. **จัดรูปถ่าย (ออปชัน):** เปิดแท็บ **Image sort (AI)** แล้วทำตาม
   *Check setup → 1. Classify (no moves) → 2. Dry-run archive → 3. Apply archive…*
   ดูหัวข้อ [Image sort (AI)](#image-sort-ai--ออปชัน) ด้านล่าง

---

## Image sort (AI) — ออปชัน

ฟีเจอร์นี้อยู่ในแพ็กเกจเดียวกัน (`zfoldersize/imagesort.py`, คำสั่ง CLI `imagesort`,
แท็บ GUI **Image sort (AI)**) เหมาะกับงานจัดรูปจากมือถือ/แบ็คอัป:
**เก็บรูปที่มีคนไว้ใน Internal แล้วย้ายรูปเก่าที่ไม่ใช่คนไป SD card/archive ตามหมวดหมู่**

### ทำงานอย่างไร

1. **Classify (อ่านอย่างเดียว ไม่ย้ายไฟล์):** สแกน `.jpg`, `.jpeg`, `.png`, `.webp`
   ใต้โฟลเดอร์ต้นทาง (ข้าม `.thumbnails`, `.gs`, `.git` ฯลฯ) แล้วเขียน
   `manifest.jsonl` + `summary.json`
   - **YuNet ONNX** ตรวจใบหน้าในแต่ละรูป ถ้าพบใบหน้าเหนือเกณฑ์ → ป้าย **`PERSON`**
   - **CLIP ViT-B/32 quantized ONNX** เทียบคะแนนภาพกับข้อความของแต่ละหมวดแบบ zero-shot
     ถ้า CLIP จัดอันดับ 1 เป็น `PERSON` ก็เก็บรูปนั้นไว้เช่นกัน
   -  heuristic ชื่อไฟล์/โฟลเดอร์: รูปใน `Screenshots` หรือขึ้นต้นด้วย `Screenshot` → `07_Docs_Screens`
   - รูปที่เปิดไม่ได้ → `10_Unreadable`
2. **Archive dry run / apply:** ย้ายรูปที่ไม่ถูกเก็บไปที่
   `<destination>/<LABEL>/<relative path เดิม>` เช่น
   `PhotoArchive/04_Places/DCIM/Camera/IMG_001.jpg`
   - **`PERSON` และ `10_Unreadable` อยู่ในโฟลเดอร์ต้นทางเสมอ**
   - ค่าเริ่มต้นของ `archive` เป็น **dry run** จะไม่มีการย้ายไฟล์ถ้าไม่ใส่ `--apply`
   - **ไม่เขียนทับไฟล์ที่มีอยู่ในปลายทาง** (ข้ามและรายงานให้ทราบ)
   - ตรวจขนาดไฟล์เทียบกับ manifest ก่อน/หลังย้าย
   - path ใน manifest ที่เป็น absolute หรือมี `..` จะถูกปฏิเสธเป็น error
   - `--journal` เขียน JSONL ต่อไฟล์: moved / kept / skipped / missing / error

ทั้งหมดทำงานในเครื่องด้วย CPU และ deterministic (ไม่มี randomness, ไม่เรียก cloud
ตอน classify, ไม่มีข้อความหรือเสียง output) โมเดลดาวน์โหลดครั้งเดียวและตรวจ SHA-256

### ติดตั้ง (ครั้งเดียว)

ตัวหลักยังไม่ต้องลง dependency ใด ๆ ถ้าจะใช้ image sort ค่อยลงส่วนเพิ่ม:

```powershell
py -m pip install -r requirements-imagesort.txt
# หรือติดตั้งแบบ editable:
# py -m pip install -e ".[imagesort]"

# ดาวน์โหลดโมเดล ONNX ~156 MB (~149 MiB) (ตรวจขนาด + SHA-256) ลง ~/.zfoldersize/models:
py -m zfoldersize imagesort download
```

หรือกำหนดโฟลเดอร์โมเดลเอง:

```powershell
py -m zfoldersize imagesort download --models "D:\zfoldersize-models"
```

ใช้โมเดลเดิมด้วย `--models DIR` หรือตั้ง environment variable `ZFOLDERSIZE_MODELS`
โครงสร้างที่คาดหวัง:

```
models/
├── yunet.onnx
└── clip/
    ├── vision_model_quantized.onnx
    ├── text_model_quantized.onnx
    └── tokenizer.json
```

ตรวจความพร้อมได้ตลอด:

```powershell
py -m zfoldersize imagesort check --models "D:\zfoldersize-models"
```

`check` พิมพ์รายงาน JSON และ exit `1` ถ้าขาดแพ็กเกจ/โมเดล ใส่ `--fast`
เพื่อข้ามการตรวจ SHA-256 (ตรวจแค่ขนาดไฟล์)

### ลำดับคำสั่ง CLI

ให้ classify ก่อน ตรวจ summary แล้ว dry-run archive ค่อย apply:

```powershell
# 1) ตรวจแพ็กเกจ + โมเดล
py -m zfoldersize imagesort check

# 2) จำแนกรูป (ไม่ย้ายไฟล์) -> manifest.jsonl + summary.json
py -m zfoldersize imagesort classify "D:\Photos" `
    --subfolders DCIM,Pictures -m manifest.jsonl -s summary.json

# 3) ดูจำนวน/ขนาดต่อหมวด
py -m zfoldersize imagesort summary manifest.jsonl

# 4) ทดลองย้าย (dry run — ไม่มีไฟล์ถูกย้าย)
py -m zfoldersize imagesort archive manifest.jsonl `
    --source "D:\Photos" --dest "E:\PhotoArchive"

# 5) ตรวจตัวเลขแล้วย้ายจริง (ไม่ทับไฟล์เดิม)
py -m zfoldersize imagesort archive manifest.jsonl `
    --source "D:\Photos" --dest "E:\PhotoArchive" `
    --apply --journal journal.jsonl
```

`image-sort` และ `sort-images` เป็น alias ของ `imagesort`

ตัวเลือกที่สำคัญ:

| คำสั่ง / ตัวเลือก | ความหมาย |
|---|---|
| `classify SOURCE -m FILE -s FILE` | จำแนกรูปทุก `.jpg .jpeg .png .webp` ใต้ `SOURCE` (ข้าม `.thumbnails`, `.gs`, `.gs_fs0`, `.git`, `__pycache__`) |
| `--subfolders DCIM,Pictures` | จำกัดเฉพาะโฟลเดอร์ย่อยที่ระบุ (ค่าเริ่มต้น: ทั้งหมด) |
| `--models DIR` | โฟลเดอร์โมเดล (ค่าเริ่มต้น: `~/.zfoldersize/models` หรือ env `ZFOLDERSIZE_MODELS`) |
| `--face-max-side 960 --face-score 0.5` | ขนาดสูงสุดที่ YuNet ย่อภาพ และเกณฑ์ความมั่นใจของใบหน้า |
| `--batch 16` | batch ของ CLIP |
| `--categories FILE` | override prompt ของหมวดด้วย JSON (`label -> [prompts]`; ต้องมี `PERSON`) |
| `archive --keep LABEL,...` | ป้ายเพิ่มเติมที่ต้องการเก็บ; `PERSON` และ `10_Unreadable` เก็บเสมอ |
| `archive --journal FILE` | journal ต่อไฟล์ (moved / would_move / keep / skip_exists / missing_source / error) |
| `download --force` | ดาวน์โหลดใหม่แม้ไฟล์ใน cache จะผ่านการตรวจแล้ว |
| `-q` / `--quiet` | ไม่แสดง progress (`classify` และ `archive`; ไม่มีใน `check`/`download`/`summary`) |

`classify`, `summary`, `archive` พิมพ์ JSON ทาง stdout และข้อความสถานะทาง stderr

### ขั้นตอน GUI ของ image sort

เปิดแท็บ **Image sort (AI)**:

1. **Source folder** — โฟลเดอร์รูปที่จะจำแนก (เช่น สำเนา backup จากมือถือ `DCIM` / `Pictures` บน PC)
2. **Archive destination** — ปลายทางของรูปที่ไม่ใช่คน (คนละ drive หรือ SD card ได้)
   ต้องไม่ใช่โฟลเดอร์เดียวกับ source และต้องไม่อยู่ข้างในหรือเป็นโฟลเดอร์แม่ของ source
3. **Models folder** — ค่าเริ่มต้น `~/.zfoldersize/models` ถ้าเก็บไว้ที่อื่นกด Browse เลือก
4. **Manifest file** — ค่าเริ่มต้น `~/.zfoldersize/last-manifest.jsonl`
   ไฟล์ `.summary.json` และ `.journal.jsonl` จะถูกเขียนข้าง ๆ กัน
5. กด **Check setup** ระบบจะแสดงแพ็กเกจ/โมเดลที่ขาดพร้อมคำสั่งที่ต้องรัน
6. กด **1. Classify (no moves)** แท็บจะแสดงจำนวน/ขนาดต่อหมวด ไม่มีการย้ายไฟล์
7. กด **2. Dry-run archive** ดูว่าจะย้ายกี่ไฟล์, เก็บไว้กี่ไฟล์ (`PERSON` และ `10_Unreadable`),
   มีไฟล์เดิมในปลายทางกี่ไฟล์, missing/error เท่าไร — ขั้นนี้ไม่ย้ายอะไร
8. ถ้าตัวเลขถูกต้อง กด **3. Apply archive…** แล้วยืนยัน ปุ่ม Apply จะเปิดใช้ได้หลัง dry run
   ที่ตรงกับ manifest/source/destination ปัจจุบันเท่านั้น และถ้าแก้ช่อง manifest, source
   หรือ destination จะต้อง dry run ใหม่ก่อน ระบบจะย้ายไฟล์ เขียน journal และรีเฟรช disk dashboard

กฎความปลอดภัยทั้ง GUI และ CLI:

- Classify ไม่ย้าย/ลบอะไรเลย
- `PERSON` และ `10_Unreadable` อยู่โฟลเดอร์ต้นทางเสมอ
- GUI ต้อง dry run ก่อน apply; CLI ต้องใส่ `--apply`
- ไฟล์ที่มีอยู่ที่ปลายทางจะถูกข้าม ไม่เขียนทับ
- ปฏิเสธ manifest ที่มี path traversal หรือใช้ symlink/junction เพื่อออกนอก source/destination;
  archive ทำแค่ย้ายไฟล์ (ไม่ลบ) และไม่เขียนทับไฟล์เดิม (ใช้ hard link/Exclusive create)
- ถ้า manifest ไม่มี `size` หรือขนาดไม่ถูกต้องจะถือเป็น error ไม่ย้ายไฟล์นั้น;
  classify เขียน manifest/summary แบบ atomic (ไฟล์เดิมไม่เสียหายถ้ารันไม่สำเร็จ)
- เก็บ backup ต้นฉบับไว้จนกว่าจะตรวจผลแล้ว manifest/summary/journal ใช้ตรวจย้อนหลังได้

### หมวดหมู่เริ่มต้น

| ป้าย | เนื้อหาทั่วไป |
|---|---|
| `PERSON` | เซลฟี, รูปบุคคล, กลุ่มคน, ครอบครัว — ตรวจด้วย YuNet หรือ CLIP top-1; **เก็บเสมอ** |
| `01_Food` | อาหาร, เครื่องดื่ม, ผลไม้, ขนม |
| `02_Animals` | สัตว์เลี้ยงและสัตว์อื่น ๆ |
| `03_Nature_Plants` | ดอกไม้, ต้นไม้, ภูเขา, ทะเล, ท้องฟ้า |
| `04_Places` | ตึก, บ้าน, วัด, ห้อง, ถนน, ร้าน, แลนด์มาร์ก |
| `05_Vehicles` | รถยนต์, มอเตอร์ไซค์, จักรยาน, รถเมล์, เรือ, เครื่องบิน |
| `06_Objects` | อุปกรณ์, เฟอร์นิเจอร์, เสื้อผ้า, ของใช้ |
| `07_Docs_Screens` | ภาพหน้าจอ, เอกสาร, ใบเสร็จ, ข้อความ, แชท/โซเชียล, จอคอม |
| `09_Other` | รูปเบลอ/เบ็ดเตล็ด/ระบุไม่ได้ |
| `10_Unreadable` | เปิดไฟล์ไม่ได้ — **เก็บเสมอ** |

กฎการตัดสินตั้งใจให้เรียบง่ายและ deterministic: เจอใบหน้า → `PERSON`;
ชื่อไฟล์/โฟลเดอร์เป็น screenshot → `07_Docs_Screens`; นอกนั้นใช้ CLIP top-1
เปลี่ยน prompt ได้ด้วย `--categories file.json`

### โมเดล ความเป็นส่วนตัว และข้อจำกัด

- **มือใหม่?** อ่านคู่มือ [YuNet + วิดีโอ YouTube (ภาษาไทย)](docs/YUNET_EXPLAINED_TH.md)
  หรือ [English](docs/YUNET_EXPLAINED.md) อธิบายว่าวิดีโอ
  https://www.youtube.com/watch?v=BvaqhwGFj48 สอนอะไร, `yunet.onnx` ทำอะไรได้,
  ทำไมหลายคนใช้ และทำไมโปรเจกต์นี้เลือกใช้
- โมเดล **ไม่ได้ฝังมาใน repo**; คำสั่ง `imagesort download` ดึงจากต้นทางและตรวจขนาด + SHA-256
  ดูสัญญาอนุญาตที่ [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md):
  YuNet (OpenCV Zoo) MIT © 2020 Shiqi Yu; CLIP ViT-B/32 quantized ONNX +
  tokenizer (Xenova/clip-vit-base-patch32 ซึ่งแปลงจาก OpenAI CLIP) MIT © 2021 OpenAI
- การ classify ทำงานในเครื่อง; ใช้อินเทอร์เน็ตแค่ตอนดาวน์โหลดโมเดลครั้งเดียว
  ไม่มีการอัปโหลดรูปหรือ metadata
- CLIP zero-shot เป็นการเดาหมวดแบบหยาบ ๆ ป้าย โปสเตอร์ เอกสาร มุมแปลก หรือภาพเบลอ
  อาจผิดหมวดได้ การตรวจใบหน้าอาจพลาดใบหน้าเล็ก/มุมข้าง และอาจตรวจเจอใบหน้าบนโปสเตอร์/จอได้
  ควรดู summary และเก็บ manifest/journal ไว้
- ไม่ใช่ระบบจดจำใบหน้าหรือระบุตัวบุคคล ใช้เพื่อจัดระเบียบรูปส่วนตัวเท่านั้น
- สำหรับ Android/ADB: ควร copy รูปมา backup บน PC ก่อน แล้วรัน image sort บน PC
  ค่อย copy archive กลับไป SD card/มือถือตามต้องการ; อย่า format การ์ดหรือใช้ `pm clear` อัตโนมัติ

---

## Command line (ตัวหลัก)

```bat
rem สแกนและเขียนรายงาน
py -m zfoldersize scan "E:\Photos" -o report.html

rem สแกนและทำเครื่องหมาย 10 โฟลเดอร์ใหญ่สุดเพื่อลบ พร้อม export CSV
py -m zfoldersize scan "E:\Photos" --mark-largest 10 --action delete --csv plan.csv

rem เหมือนกันแต่ย้ายเข้ากลุ่ม (ต้องมี target)
py -m zfoldersize scan "E:\Photos" --mark-largest 10 --action move --group Archive --target "E:\Archive" --json plan.json

rem ตรวจว่าไฟล์/โฟลเดอร์ในแผนยังมีอยู่ไหม (exit 1 ถ้ามีตัวหาย)
py -m zfoldersize check plan.json

rem ดูตัวอย่างแผน (dry run ไม่แก้อะไร)
py -m zfoldersize apply plan.json

rem ทำจริง
py -m zfoldersize apply plan.json --execute
```

คำสั่ง image sort อยู่ในหัวข้อ [Image sort (AI)](#image-sort-ai--ออปชัน) ด้านบน

### นำเข้าแผนที่บันทึกไว้

ใน GUI: **File → Import plan (JSON / CSV)…** หรือปุ่ม **Import…** ในแท็บ Plan
รองรับทั้งสองรูปแบบ รายการที่นำเข้าจะแสดงในตาราง plan และ dashboard
แถว move จาก CSV จะถูกสร้าง group/target กลับให้อัตโนมัติ แล้วกด **Apply now…**
เพื่อย้าย/ลบจริงได้

CLI `apply` รองรับทั้งสองรูปแบบ:

```bat
py -m zfoldersize apply plan.csv        :: dry run
py -m zfoldersize apply plan.csv --execute
```

### Dry run check / preflight

หลัง import ระบบจะตรวจแผนอัตโนมัติ (หรือกด **Ctrl+D** / ปุ่ม **Dry run check**)
แท็บ **Check / dry run** รายงานต่อรายการ:

- โฟลเดอร์ต้นทางมีอยู่ / หายไป
- โฟลเดอร์ target เขียนได้/สร้างได้ และอยู่ drive เดียวกันหรือไม่
- ไฟล์ที่ถูกล็อก/ใช้งานอยู่, ไฟล์ read-only (จัดการอัตโนมัติ), ไฟล์ระบบ/ป้องกัน
- ถ้าปลายทางมีโฟลเดอร์อยู่แล้ว: แสดง **diff** — ไฟล์ที่ขาดที่ปลายทาง,
  ไฟล์ขนาดต่าง, และไฟล์ที่มีเฉพาะที่ปลายทาง

สรุปผลเป็น **READY** หรือ **NOT READY** พร้อมจำนวนปัญหาที่บล็อก การตรวจนี้ไม่แก้อะไร

### ล้างรายการในแผนและ MERGE moves

แท็บ **Check / dry run** มีปุ่ม:

- **Remove problem items** — ลบรายการที่มีปัญหาจากการตรวจ
- **Remove missing sources** — ลบเฉพาะรายการที่ต้นทางหายไป
- **Enable MERGE on existing destinations** — อนุญาตให้ย้ายแม้ปลายทางมีโฟลเดอร์อยู่แล้ว
  โหมด MERGE จะ copy เฉพาะไฟล์ที่ขาดหรือต่างกัน; ไฟล์ที่มีเฉพาะปลายทางจะ **เก็บไว้**
  ไม่ overwrite/ลบ และลบต้นทางเมื่อเสร็จ

เลือกแถวในแท็บ **Plan** แล้วใช้ **Set MERGE** / **Clear MERGE** ได้
ตาราง plan มีคอลัมน์ `Mode` (`normal` หรือ `MERGE`) และบันทึกใน JSON/CSV
จึง export/import กลับมาได้ครบ

### Live apply progress

เมื่อกด **Apply now…** การลบ/ย้ายจริงจะทำงานในเธรดพื้นหลัง status bar แสดง
`Applying i/n: path` พร้อม progress bar และทุก Action ถูกบันทึกในแท็บ **Check / dry run**
GUI ยังตอบสนองได้ระหว่างทำงาน

ดู help ทั้งหมด:

```bat
py -m zfoldersize --help
py -m zfoldersize scan --help
py -m zfoldersize imagesort --help
```

## วิธีลบ/ย้ายจริง

มี 3 วิธี ทั้งหมดถาวร (ไม่มี recycle bin / undo)

**1. ใน GUI (ง่ายสุด)**

ทำเครื่องหมายโฟลเดอร์ที่จะย้าย (ต้องมีกลุ่ม + target) แล้วกด **Apply now…**
ในแท็บ **Plan (what-if)** ยืนยันกล่องคำเตือน โฟลเดอร์จะถูกย้ายไป
`<target>\<ชื่อโฟลเดอร์เดิม>` และ dashboard จะรีเฟรช

**2. จาก command line (ตรวจสอบได้)**

```bat
py -m zfoldersize scan "E:\Photos" --mark-largest 10 --action move --group Archive --target "E:\Archive" --json plan.json

py -m zfoldersize apply plan.json        :: DRY RUN — พิมพ์สิ่งที่จะทำ ไม่แก้อะไร
py -m zfoldersize apply plan.json --execute   :: ย้าย/ลบจริง
```

**3. จาก PowerShell script ที่ export**

`.ps1` **ปลอดภัยโดยค่าเริ่มต้น**:

```powershell
.\plan.ps1                 # พิมพ์ [DRY RUN] DELETE ... / [DRY RUN] MOVE ...
.\plan.ps1 -Execute        # ทำตามแผนจริง
```

---

## HTML report

`report.html` ไม่มี dependency ภายนอก ประกอบด้วย:

- การ์ดสรุป (ขนาดรวม, จำนวนไฟล์, จำนวนโฟลเดอร์, ความจุ/ใช้/ว่างของดิสก์, พื้นที่ว่างที่คาดการณ์)
- ตาราง **what-if** ของทุกรายการลบ/ย้ายที่ทำเครื่องหมาย
- tree โฟลเดอร์แบบขยายได้ พร้อมแถบขนาด จำนวน และ % ของ root
- ช่องกรองชื่อสด ๆ พร้อมปุ่ม *Expand all* / *Collapse all*

เปิดด้วยการดับเบิลคลิกไฟล์ ใช้งานได้ออฟไลน์

---

## รูปแบบไฟล์แผน

**JSON manifest** (`zfoldersize-plan` v1) — แหล่งข้อมูลหลัก:

```json
{
  "format": "zfoldersize-plan",
  "version": 1,
  "created_at": "2026-12-14T12:00:00+07:00",
  "scan_root": "E:\\Photos",
  "groups": [{"name": "Archive", "target": "E:\\Archive", "note": ""}],
  "items": [
    {"path": "E:\\Photos\\2023-old", "action": "delete", "size": 123456789,
     "group": null, "target": null, "kind": "folder"},
    {"path": "E:\\Photos\\2022", "action": "move", "size": 987654321,
     "group": "Archive", "target": "E:\\Archive", "kind": "folder"}
  ],
  "summary": {"planned_bytes": 1111111110, "delete_count": 1, "move_count": 1},
  "disk": {"path": "E:\\", "total": 0, "used": 0, "free": 0},
  "scan_stats": {}
}
```

**CSV list** — `action,path,size_bytes,size_human,group,target,force_merge`
(UTF-8 with BOM เปิดใน Excel ได้ถูกต้อง) import กลับได้ครบ: แถว move เก็บ
group, target และค่า MERGE ดังนั้น JSON กับ CSV ใช้แทนกันได้

**PowerShell** — script ที่ตรวจสอบได้ พร้อมสวิตช์ dry-run ตามด้านบน

**Image sort manifest** — JSON Lines หนึ่งอ็อบเจกต์ต่อหนึ่งรูป:

```json
{"rel": "DCIM/Camera/IMG_001.jpg", "size": 2062272, "label": "PERSON",
 "reason": "face:1", "face_count": 1, "top3": [["PERSON", 0.312], ["04_Places", 0.221], ["06_Objects", 0.180]]}
```

---

## ข้อควรระวังด้านความปลอดภัย

- การทำเครื่องหมายใน GUI **เป็นการจำลองเท่านั้น** ไม่มีไฟล์ถูกแตะ
- ขนาดเป็น logical file size; hard link อาจถูกนับซ้ำ
- ไม่ตาม fast/junction/symbolic link โดยค่าเริ่มต้น (กัน loop) เปิดได้ด้วย `--follow-symlinks`
- `apply --execute` ลบถาวร (`shutil.rmtree` / `os.remove`) และย้าย (`shutil.move`)
  **ไม่มี undo** — ตรวจ dry-run ก่อนเสมอ
- Image sort `archive --apply` ย้ายไฟล์ถาวร (ไม่มี undo) และไม่เขียนทับไฟล์ที่มีอยู่ปลายทาง;
  `PERSON` และ `10_Unreadable` อยู่ต้นทางเสมอ
- การย้ายไป target บน drive เดียวกันไม่ทำให้พื้นที่ว่างเพิ่มขึ้น (GUI/report แจ้งไว้)
- ไฟล์ read-only (พบบ่อยใน `.git\objects` และโฟลเดอร์ backup) จัดการให้:
  ล้าง read-only flag ก่อนลบ/ย้าย แล้วลองใหม่ถ้าล้มเหลว
- อย่าแชร์โฟลเดอร์โมเดลหรือ backup เหมือนเป็นซอร์สโค้ด; รูปและ manifest มี path ส่วนตัว
  น้ำหนักโมเดล ONNX ถูก ignore ใน git และไม่อยู่ใน repo นี้

---

## โครงสร้างโปรเจกต์

```
zfoldersize/
├── main.py                  # ตัวเปิดโปรแกรม
├── zfoldersize/
│   ├── __init__.py
│   ├── __main__.py          # CLI (gui / scan / apply / check / imagesort)
│   ├── app.py               # tkinter GUI (รวมแท็บ Image sort)
│   ├── html_report.py       # สร้าง HTML แบบ self-contained
│   ├── imagesort.py         # ตัวแยกประเภทภาพ ONNX ในเครื่อง (import ได้ด้วย stdlib)
│   ├── model.py             # Node, DiskUsage, PlanItem, MoveGroup, Simulation
│   ├── planner.py           # แผน, ตรวจสอบ, export, execute
│   ├── scanner.py           # เอนจิน du แบบ recursive (thread-safe)
│   └── utils.py             # ฟังก์ชันจัดรูปแบบ
├── tests/
│   ├── test_all.py          # unittest ชุดหลัก (ไม่ต้องใช้ dependency ภายนอก)
│   └── test_imagesort.py    # เทสต์ logic/CLI ของ image sort (ไม่ต้องมีโมเดล/เน็ต)
├── docs/
│   ├── GUI_GUIDE.md         # ทุกปุ่ม/แท็บ ภาษาอังกฤษ
│   └── GUI_GUIDE_TH.md      # ทุกปุ่ม/แท็บ ภาษาไทย
├── .github/workflows/
│   └── tests.yml            # CI ตอน push/PR
├── requirements.txt         # stdlib only (ตัวหลัก)
├── requirements-imagesort.txt # dependency ออปชันสำหรับ image sort
├── pyproject.toml           # ติดตั้ง editable + extra [imagesort]
├── AI.md                    # เครดิตโมเดล AI, วันที่ และความเห็นต่อโปรเจกต์
├── Soul.MD                  # ปรัชญา/ความปลอดภัยของโปรเจกต์
├── architech.md             # สถาปัตยกรรมและ data flow
├── THIRD_PARTY_NOTICES.md   # สัญญาอนุญาตโมเดล/dependency
├── README.md                # README ภาษาอังกฤษ
├── README_TH.md             # README ภาษาไทย (ไฟล์นี้)
└── LICENSE                  # MIT
```

## Tests

```bat
py -m unittest discover -s tests -v
```

CI รันชุด stdlib-only บน Ubuntu และ Windows กับ Python 3.10/3.12 และตรวจ Python 3.9
ขั้นต่ำบน Windows ด้วย ไม่ต้องใช้โมเดลหรือเน็ตในเทสต์
image sort มีเทสต์เพิ่ม 40 รายการ (รวมทั้งหมด 61 เทสต์) ครอบคลุมกฎป้าย,
archive dry-run/apply, กฎการเก็บ, ไม่ overwrite, symlink/path traversal,
manifest ผิดรูปแบบ, การเขียน manifest แบบ atomic, การตรวจดาวน์โหลดโมเดล
และ exit code ของ CLI แนะนำให้ทดสอบ classify แบบ end-to-end ด้วยโมเดล ONNX จริง
กับรูปตัวอย่าง (ทดสอบในโฟลเดอร์ชั่วคราวแล้วระหว่างพัฒนา v1.1.0 และลบออกแล้ว)
ก่อนย้ายรูปจำนวนมาก

## ติดตั้งแบบออปชัน

```bat
py -m pip install -e .
zfoldersize gui

rem พร้อม dependency ของ image sort:
py -m pip install -e ".[imagesort]"
py -m zfoldersize imagesort download
```

---

## AI model & ความเห็นของผู้ช่วย

**อัปเดตล่าสุด:** 2026-12-24 (เวลาไทย UTC+7) · **เวอร์ชัน:** 1.1.0

- **โมเดล AI ที่ทำงานส่วนนี้:** **DeepSeek V4.1 Flash 1214**
  (`opencode-go` / `deepseek-v4.1-flash`)
- **สิ่งที่เพิ่มในเวอร์ชันนี้:** image sorter ในเครื่องแบบ deterministic
  (`zfoldersize/imagesort.py`), คำสั่ง CLI `imagesort` (check / download /
  classify / summary / archive), แท็บ GUI **Image sort (AI)** ที่มี check setup,
  classify, dry-run และ apply; รายการ dependency ออปชัน; เทสต์; third-party notices;
  เอกสารไทย/อังกฤษ; `AI.md`, `Soul.MD` และ `architech.md`
- **บันทึกเดิม (v1.0.0, 2026-12-14):** โปรเจกต์ดั้งเดิมสร้างด้วยความช่วยเหลือจาก
  **Hy4 flash** (`opencode-go`, model id `hy4-flash`) ใน OpenCode
  บันทึกเดิมและการออกแบบเดิมยังใช้ได้; image sorter เป็นฟีเจอร์ออปชันที่เพิ่มเข้ามา
  ตัวหลักยังเป็น stdlib-only

### ความเห็นตรง ๆ ต่อ repository / โปรเจกต์นี้

**สิ่งที่ชอบ:** การแยกหน้าที่สะอาดและใช้งานได้จริง `scanner.py` วัดขนาดอย่างเดียว,
`planner.py` วางแผนอย่างเดียว, `html_report.py` แค่แสดงผล, `imagesort.py` แค่จำแนก/archive รูป
และ `app.py` เป็นชั้นแสดงผล ความปลอดภัยเป็นค่าเริ่มต้นที่สำคัญ: การทำเครื่องหมายเป็นการจำลอง,
preflight อ่านอย่างเดียว, การย้ายต้องมีกลุ่ม + target, image sort เก็บ `PERSON` และรูปที่อ่านไม่ได้ไว้ที่เดิม,
dry-run ก่อน apply เสมอ, ไม่เขียนทับไฟล์เดิม และมี manifest/journal ให้ตรวจย้อนหลัง
การที่ตัวหลักไม่ต้องลง dependency เป็นข้อดีจริงสำหรับเครื่องมือที่คนเอาไปใช้บนคอมทำงาน

**ข้อจำกัดตามจริง:** ขนาดเป็น logical size, hard link/sparse/compressed อาจต่างจาก Explorer;
`apply --execute` และ image sort `--apply` ไม่มี undo/recycle bin; preflight ตรวจได้ไม่เกิน
5,000 รายการต่อโฟลเดอร์; GUI tkinter เน้นใช้งานได้มากกว่าสวย; CLIP zero-shot เป็นการเดา
อาจสับสนป้าย/เอกสาร/โปสเตอร์/มุมแปลก; การตรวจใบหน้าอาจพลาดใบหน้าเล็ก/ด้านข้าง หรือเจอใบหน้าบนโปสเตอร์;
แพ็กเกจเพิ่มเติมและโมเดล ~156 MB (~149 MiB) เป็นการเลือกใช้แบบ opt-in ไม่ใช่ส่วนของ core ที่ zero-dependency

**ถ้าจะพัฒนาต่อ:** เพิ่ม recycle bin บน Windows, hash-based MERGE diff แบบเลือกได้,
snapshot ผลสแกนไว้เทียบการเติบโต, และหน้า HTML review รูปตามหมวดพร้อม thumbnail
สำหรับเครื่องมือที่แตะไฟล์จริง ปรัชญา dry-run-first เป็นสิ่งที่ถูกต้องแล้ว

รายละเอียดโมเดลและความเห็นเต็ม: [AI.md](AI.md)

---

สัญญาอนุญาต: MIT ดู [LICENSE](LICENSE) · สัญญาอนุญาตโมเดล/dependency:
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
