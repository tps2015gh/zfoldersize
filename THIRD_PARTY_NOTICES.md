# Third-party notices

zfoldersize's own code is MIT-licensed (see [LICENSE](LICENSE)). The base
application uses only the Python standard library.

The **optional Image sort (AI)** feature does **not** redistribute model
weights. `python -m zfoldersize imagesort download` downloads the files below
directly from their upstream publishers and verifies their size and SHA-256
before use. If you later bundle the downloaded models with a package, image or
release, include the copyright and permission notices below.

## Models (downloaded on demand, not stored in this repository)

### YuNet face detector
- File: `face_detection_yunet_2023mar.onnx` (saved as `yunet.onnx`)
- Source: https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- License: MIT — Copyright (c) 2020 Shiqi Yu
- License text: https://github.com/opencv/opencv_zoo/blob/main/models/face_detection_yunet/LICENSE

### CLIP ViT-B/32 (quantized ONNX) and tokenizer
- Files: `clip/vision_model_quantized.onnx`, `clip/text_model_quantized.onnx`,
  `clip/tokenizer.json`
- Source: https://huggingface.co/Xenova/clip-vit-base-patch32 (MIT)
- Upstream: https://huggingface.co/openai/clip-vit-base-patch32 and
  https://github.com/openai/CLIP
- License: MIT — Copyright (c) 2021 OpenAI
- License text: https://github.com/openai/CLIP/blob/main/LICENSE

## Optional Python dependencies (installed with pip, not vendored)

| Package | License | Project |
|---|---|---|
| onnxruntime | MIT | https://github.com/microsoft/onnxruntime |
| opencv-python | Apache-2.0 (OpenCV) / MIT (packaging) | https://github.com/opencv/opencv-python |
| numpy | BSD-3-Clause | https://github.com/numpy/numpy |
| Pillow | MIT-CMU (HPND) | https://github.com/python-pillow/Pillow |
| tokenizers | Apache-2.0 | https://github.com/huggingface/tokenizers |

These permissive licenses are compatible with this project's MIT license.
zfoldersize is not affiliated with or endorsed by OpenCV, OpenAI, Hugging
Face, Microsoft or the other dependency authors.
