# YuNet and the YouTube tutorial — explained for beginners

**Last updated:** 2026-12-24 (Asia/Bangkok, UTC+7) · **Project version:** 1.1.0  
**Written by:** DeepSeek V4.1 Flash 1214 (`opencode-go` / `deepseek-v4.1-flash`)  
**Thai version:** [docs/YUNET_EXPLAINED_TH.md](YUNET_EXPLAINED_TH.md)

This guide is for someone new to computer vision. It explains:

1. what the referenced YouTube video teaches;
2. what `yunet.onnx` is and what it can do;
3. why YuNet is useful and widely used;
4. why the `zfoldersize` project uses it.

---

## 1) The YouTube video

**Link:** https://www.youtube.com/watch?v=BvaqhwGFj48

| Item | Details |
|---|---|
| Title | **OPENCV & C++ TUTORIALS - 165 \| YuNet Face Detector \| Landmark Detection** |
| Channel | **Computer Vision Lab** — https://www.youtube.com/@computervisionlab2119 |
| Topic | Using the **YuNet face detector** with **OpenCV (C++)** and detecting facial **landmarks** |
| Level | Tutorial / practical demo in an OpenCV & C++ series (episode 165) |

### What the video teaches (in plain words)

The video is a C++ OpenCV tutorial about the YuNet face detector. It walks
through:

- loading the `yunet.onnx` model into OpenCV (`cv2.FaceDetectorYN` in Python,
  `FaceDetectorYN` in C++);
- feeding an image or camera frame to the detector;
- reading the results: **face bounding boxes**, **confidence scores**, and
  **five facial landmarks** (left eye, right eye, nose tip, left mouth corner,
  right mouth corner);
- drawing boxes/landmarks and adjusting detection thresholds.

The video uses C++, but the concepts and API names map directly to the Python
API used in this project (`cv2.FaceDetectorYN_create` / `cv2.FaceDetectorYN`),
so a beginner can watch it to understand the workflow and then run the Python
version here.

---

## 2) What is `yunet.onnx`?

**YuNet** is a tiny, fast, open-source **face detection** neural network
developed by Shiqi Yu and collaborators (paper: *YuNet: A tiny millisecond-level
face detector*, Wu, Peng & Yu, 2023).

**`yunet.onnx`** is the trained model's weights exported to the **ONNX** (Open
Neural Network Exchange) format so programs such as OpenCV can run it without
any training code. In this project the file is only **232,589 bytes (~0.23 MB)**
and comes from OpenCV Zoo:

- Source: https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- Upstream file: `face_detection_yunet_2023mar.onnx`
- License: **MIT** © 2020 Shiqi Yu

### What it can do

- Find face locations in an image/video frame and return bounding boxes.
- Return a **confidence score** (e.g. `0.92`).
- Return **five facial landmarks** (eyes, nose tip, mouth corners).
- Detect multiple faces in one image.
- Detect faces roughly **10x10 to 300x300 pixels** (per the OpenCV Zoo model card).
- Run fast on an ordinary **CPU** (millisecond-level for typical images).

### What it cannot do (important)

- It does **not** identify *who* the person is (no face recognition/identity).
- It does **not** classify image categories such as food/animals/places — CLIP
  does that in this project.
- It does not generate text or audio; it is a plain inference model.

Simple mental model: YuNet is a **face detector** that answers
*"where are the faces, how many, and how confident?"*

---

## 3) Why YuNet is good and widely used

### Strengths

1. **Very small** — ~0.23 MB, easy to download, ship and run.
2. **Fast** — designed for millisecond-level face detection on a normal CPU,
   without a powerful GPU.
3. **Accurate for its size** — the OpenCV Zoo model card reports WIDER Face
   validation AP around **0.834 (easy), 0.824 (medium), 0.708 (hard)**.
4. **Built into OpenCV** — usable directly through `cv2.FaceDetectorYN`, no
   long custom pipeline needed; OpenCV is a widely used computer-vision library.
5. **Works offline** — once the model file is downloaded, inference runs
   locally, which is good for privacy.
6. **MIT license** — easy to use and compatible with this MIT project.
7. **Five landmarks included** — useful for alignment, cropping and effects.
8. **Established ecosystem** — OpenCV Zoo, a paper, Python/C++ demos, and
   tutorials such as the video above.

### Why many people choose it

- Developers who want a "download and run" face detector without training their
  own model or consuming heavy resources.
- Real-time tasks: webcam demos, counting people, checking whether a person is
  in frame, blurring faces in videos.
- Image preprocessing: crop/align portraits before another model, build
  datasets for recognition pipelines.
- Offline/privacy-sensitive projects that cannot call an external API.
- Beginners: small API with Python and C++ examples, built on OpenCV.

---

## 4) Why this project uses YuNet

The optional **Image sort (AI)** feature of `zfoldersize` aims to:

> keep old **person photos** in place while archiving non-person images into
> category folders on another drive or SD card.

To support "keep person photos safely", the project needs a face detector that
is accurate, tiny, local and explainable:

| Project requirement | How YuNet fits |
|---|---|
| Protect person photos (prefer not missing faces) | Accurate, fast face detection is the main signal: face found → `PERSON` → kept in source |
| Offline / no cloud upload | Runs on local CPU after a one-time model download |
| Deterministic and auditable | Plain inference, no randomness; manifest stores `face_count`, `reason`, `top3` |
| Lightweight | `yunet.onnx` is ~0.23 MB versus ~156 MB (~149 MiB) for all downloaded ONNX models (CLIP vision + text + tokenizer) |
| Minimal extra stack | The project already uses OpenCV for image decoding, so `cv2.FaceDetectorYN` fits directly |
| MIT-compatible license | YuNet is MIT |
| No identity profiling | YuNet only detects faces; it has no identity/name data |

### Decision flow in this project

In `zfoldersize/imagesort.py`:

1. **YuNet detects faces** (image resized so its longest side is at most
   `--face-max-side`, default 960).
2. Count faces with confidence ≥ `--face-score` (default 0.5).
3. If `face_count > 0` → label **`PERSON`** → **always kept in the source folder**.
4. If no face is found → **quantized CLIP ViT-B/32** assigns a category
   (Food, Animals, Places, Vehicles, Objects, Docs/Screens, Other). If CLIP's
   top-1 is `PERSON`, the photo is still kept.
5. Unreadable images → `10_Unreadable` → always kept.

In short: **YuNet is the first safety gate for person photos**; CLIP sorts the
remaining non-person images.

### Simplified real code

```python
# 1) Load YuNet through OpenCV (no PyTorch/TensorFlow needed)
self.det = cv2.FaceDetectorYN_create(
    str(yunet),          # path to models/yunet.onnx
    "",
    (self.face_max_side, self.face_max_side),
    max(0.1, self.face_score - 0.05),
    0.3,
    5000,
)

# 2) Count faces in an image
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
    # column 14 (index 14) is each face's confidence score
    return int((faces[:, 14] >= self.face_score).sum())
```

Then the label rule:

```python
if face_count > 0:
    return "PERSON", f"face:{face_count}"
```

CLI and GUI usage are documented in [README.md](../README.md),
[README_TH.md](../README_TH.md) and [docs/GUI_GUIDE.md](GUI_GUIDE.md).

---

## 5) Beginner glossary

| Term | Simple meaning |
|---|---|
| **Model** | A "brain" trained to make predictions on new data |
| **Weights** | Numbers learned during training; `yunet.onnx` stores them |
| **ONNX** | A portable model file format readable by many runtimes |
| **Inference** | Running an already-trained model on new images (not training) |
| **Face detection** | Finding *where* faces are (box + confidence) |
| **Face recognition / identity** | Finding *who* the person is — this project does **not** do this |
| **Bounding box** | Rectangle around a face (x, y, width, height) |
| **Landmark** | Key point on a face, e.g. eyes, nose, mouth (YuNet gives 5) |
| **Confidence score** | 0–1 score of how confident the detector is |
| **Threshold** | Minimum score to accept, e.g. `--face-score 0.5` |
| **AP (Average Precision)** | Accuracy metric for detection; higher is better |
| **Quantized** | Model compressed to use smaller numbers; used for CLIP here |
| **CPUExecutionProvider** | Tells ONNX Runtime to run on the normal CPU |

---

## 6) Limitations & FAQ

**Can YuNet miss faces?** Yes — tiny faces, darkness, profile angles, occlusion
and blur can cause misses. That is why the project also uses CLIP as a secondary
signal and requires a dry run before moving real files.

**What if it sees a face on a poster/screen/drawing?** It may label the photo
`PERSON` and keep it. That errs on the safe side: the goal is to avoid moving
person photos away by mistake.

**Why not face recognition to name people?** This is a personal photo-organizing
tool, not an identity system; avoiding identity processing is better for
privacy and consent.

**Why YuNet instead of the older Haar cascade?** Haar is a classic and light
approach, but generally less accurate across lighting/angles and does not
provide landmarks in the same way. YuNet is modern, accurate and still tiny.

**Why not MediaPipe or MTCNN?** They are valid alternatives. This project
already uses OpenCV + ONNX Runtime for image decoding and CLIP, so YuNet fits
the existing stack with no big extra dependency and an MIT license.

**Do I need to train a model?** No. `py -m zfoldersize imagesort download`
fetches the pretrained `yunet.onnx` and verifies its size and SHA-256.

**Is my photo uploaded?** No. Classification and archiving run locally; the
network is used only for the one-time model download.

---

## 7) Learn more

- YouTube video: **OPENCV & C++ TUTORIALS - 165 | YuNet Face Detector | Landmark Detection**  
  https://www.youtube.com/watch?v=BvaqhwGFj48
- OpenCV Zoo — YuNet model card + license:  
  https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- Training source: https://github.com/ShiqiYu/libfacedetection.train
- Original library: https://github.com/ShiqiYu/libfacedetection
- Paper: Wu, Peng & Yu (2023), *YuNet: A tiny millisecond-level face detector*,
  Machine Intelligence Research — https://link.springer.com/article/10.1007/s11633-023-1423-y
- OpenCV `FaceDetectorYN` docs:  
  https://docs.opencv.org/4.x/df/d20/classcv_1_1FaceDetectorYN.html

---

## Short summary

- **Video:** teaches YuNet face + landmark detection with OpenCV in C++.
- **`yunet.onnx`:** tiny ~0.23 MB MIT face detector from OpenCV Zoo.
- **Does:** finds faces (box + confidence + 5 landmarks), not identity.
- **Why good:** small, fast, accurate for its size, CPU-friendly, offline,
  easy OpenCV integration.
- **Why here:** first safety gate that keeps `PERSON` photos in the source
  folder, offline and deterministic, fitting the project's OpenCV/MIT stack.

Document license: MIT — see [LICENSE](../LICENSE). Model/dependency notices:
[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
