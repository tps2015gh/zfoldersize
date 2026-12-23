"""Optional local, deterministic image sorter for zfoldersize.

The base zfoldersize package stays standard-library only.  This module is
importable with the standard library as well, but ``classify_images()`` needs
optional packages and ONNX model files used only when the image-sort feature
is actually run:

  * YuNet ONNX face detector (``yunet.onnx``, ~0.23 MB)
  * quantized CLIP ViT-B/32 ONNX vision/text models + tokenizer (~156 MB / ~149 MiB)

Pipeline
--------
1. ``classify_images()`` scans a folder, runs YuNet face detection and CLIP
   zero-shot category scoring, and writes ``manifest.jsonl`` + ``summary.json``.
   No file is moved or deleted.
2. ``archive_images()`` moves every non-kept image to
   ``<dest>/<LABEL>/<original relative path>`` after verifying its size.
   By default it is a dry run; ``apply=True`` performs the moves.  ``PERSON``
   and ``10_Unreadable`` are *always* kept in the source folder, and existing
   destination files are never overwritten.

Everything runs locally and deterministically on the CPU.  No cloud API is
called during classification, and there is no generative/text output.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import stat
import tempfile
import urllib.request
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

IMAGESORT_VERSION = "1.1.0"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SKIP_DIR_NAMES = {".thumbnails", ".gs", ".gs_fs0", "__pycache__", ".git"}
PERSON_LABEL = "PERSON"
UNREADABLE_LABEL = "10_Unreadable"
SCREENSHOT_LABEL = "07_Docs_Screens"
DEFAULT_KEEP_LABELS = (PERSON_LABEL, UNREADABLE_LABEL)

# Mapping: import name -> pip package name (for helpful setup messages).
OPTIONAL_PACKAGES = {
    "onnxruntime": "onnxruntime",
    "cv2": "opencv-python",
    "numpy": "numpy",
    "PIL": "pillow",
    "tokenizers": "tokenizers",
}

# Models are downloaded from their upstream publishers; they are NOT
# redistributed in this repository.  Sizes and SHA-256 are pinned so a
# download is verified before use.  See THIRD_PARTY_NOTICES.md.
MODEL_FILES: Dict[str, dict] = {
    "yunet.onnx": {
        "url": (
            "https://github.com/opencv/opencv_zoo/raw/main/"
            "models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
        ),
        "size": 232589,
        "sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        "license": "MIT (c) 2020 Shiqi Yu — OpenCV Zoo",
    },
    "clip/vision_model_quantized.onnx": {
        "url": (
            "https://huggingface.co/Xenova/clip-vit-base-patch32/"
            "resolve/main/onnx/vision_model_quantized.onnx"
        ),
        "size": 89117001,
        "sha256": "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
        "license": "MIT (c) 2021 OpenAI — Xenova/clip-vit-base-patch32",
    },
    "clip/text_model_quantized.onnx": {
        "url": (
            "https://huggingface.co/Xenova/clip-vit-base-patch32/"
            "resolve/main/onnx/text_model_quantized.onnx"
        ),
        "size": 64504507,
        "sha256": "73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a",
        "license": "MIT (c) 2021 OpenAI — Xenova/clip-vit-base-patch32",
    },
    "clip/tokenizer.json": {
        "url": "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/tokenizer.json",
        "size": 2224119,
        "sha256": "f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd",
        "license": "MIT (c) 2021 OpenAI — Xenova/clip-vit-base-patch32",
    },
}

# Zero-shot prompts per category.  Override with ``--categories FILE`` (JSON
# object mapping label -> list of prompt strings).
DEFAULT_CATEGORIES: Dict[str, List[str]] = {
    "01_Food": [
        "a photo of food on a plate", "a photo of a meal", "a close-up photo of food",
        "a photo of fruit", "a photo of a drink", "a photo of a dessert or snack",
        "a photo of a restaurant dish",
    ],
    "02_Animals": [
        "a photo of an animal", "a photo of a dog", "a photo of a cat",
        "a photo of a bird", "a photo of a fish", "a photo of an insect",
    ],
    "03_Nature_Plants": [
        "a photo of a flower", "a photo of a plant", "a photo of a tree",
        "a photo of a forest or jungle", "a photo of a mountain or beach landscape",
        "a photo of the sky or sunset",
    ],
    "04_Places": [
        "a photo of a building", "a photo of a house", "a photo of a temple",
        "a photo of a room interior", "a photo of a street or shop",
        "a photo of a city or landmark",
    ],
    "05_Vehicles": [
        "a photo of a car", "a photo of a motorcycle", "a photo of a bicycle",
        "a photo of a bus or truck", "a photo of a boat or airplane",
    ],
    "06_Objects": [
        "a photo of an everyday object", "a photo of a gadget or electronics",
        "a photo of furniture", "a photo of clothing or shoes",
        "a photo of a tool or toy", "a photo of a household item",
    ],
    SCREENSHOT_LABEL: [
        "a screenshot of a phone screen", "a photo of a document or letter",
        "a photo of a receipt or invoice", "a photo of a book page or text",
        "a screenshot of a chat conversation", "a screenshot of a social media post",
        "a photo of a computer screen",
    ],
    "09_Other": [
        "a blurry photo of something unclear", "a random photo of miscellaneous things",
        "a photo of a wall or floor", "an unidentifiable close-up photo",
    ],
    PERSON_LABEL: [
        "a selfie of a person", "a group photo of people",
        "a portrait photo of a human face", "a photo of a family",
        "a photo of a man", "a photo of a woman", "a photo of a child",
        "people standing or sitting",
    ],
}

_CLIP_MEAN = (0.48145466, 0.4578275, 0.40821073)
_CLIP_STD = (0.26862954, 0.26130258, 0.27577711)


class ImageSortError(RuntimeError):
    """Friendly error for missing dependencies, models or invalid input."""


# --------------------------------------------------------------------------- helpers
def default_models_dir() -> Path:
    """Default model folder (override with env ZFOLDERSIZE_MODELS)."""
    override = os.environ.get("ZFOLDERSIZE_MODELS", "").strip()
    if override:
        return Path(os.path.expanduser(override))
    return Path.home() / ".zfoldersize" / "models"


def default_work_dir() -> Path:
    """Folder for GUI manifests/journals (override with ZFOLDERSIZE_WORK_DIR)."""
    override = os.environ.get("ZFOLDERSIZE_WORK_DIR", "").strip()
    if override:
        return Path(os.path.expanduser(override))
    return Path.home() / ".zfoldersize"


def default_manifest_path() -> Path:
    return default_work_dir() / "last-manifest.jsonl"


def resolve_models_dir(models_dir: Optional[str | Path] = None) -> Path:
    if models_dir and str(models_dir).strip():
        return Path(os.path.expanduser(str(models_dir)))
    return default_models_dir()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _path_is_link(path: Path) -> bool:
    """True if *path* itself is a symlink or Windows junction."""
    try:
        if path.is_symlink():
            return True
        is_junction = getattr(path, "is_junction", None)
        return bool(callable(is_junction) and is_junction())
    except OSError:
        return True


def _path_has_link_component(root: Path, rel: str) -> bool:
    """True if any path component under *root* is a symlink or junction."""
    current = root
    for part in rel.replace("\\", "/").split("/"):
        current = current / part
        if _path_is_link(current):
            return True
    return False


def _is_within(root_resolved: Path, target_resolved: Path) -> bool:
    try:
        root_norm = os.path.normcase(str(root_resolved))
        target_norm = os.path.normcase(str(target_resolved))
        return os.path.commonpath([root_norm, target_norm]) == root_norm
    except (OSError, ValueError):
        return False


def destination_problem(source: str | Path, dest: str | Path) -> Optional[str]:
    """Return a safety error if *dest* equals, contains or is inside *source*."""
    try:
        source_resolved = Path(source).resolve(strict=False)
        dest_resolved = Path(dest).resolve(strict=False)
    except OSError as exc:
        return f"cannot resolve source/destination path: {exc}"
    source_norm = os.path.normcase(str(source_resolved))
    dest_norm = os.path.normcase(str(dest_resolved))
    if source_norm == dest_norm:
        return "archive destination must differ from the source folder"
    try:
        common = os.path.normcase(os.path.commonpath([source_norm, dest_norm]))
    except ValueError:
        return None
    if common == source_norm:
        return "archive destination must not be inside the source folder"
    if common == dest_norm:
        return "archive destination must not contain the source folder"
    return None


def iter_images(root: str | Path, subfolders: Optional[Sequence[str]] = None):
    """Yield (relative_posix_path, Path) for image files under *root*.

    Cache/hidden helper folders (``.thumbnails``, ``.gs``, ``.git``, ...) are
    skipped.  Only .jpg/.jpeg/.png/.webp files are returned, sorted by path.
    Subfolder entries must be safe relative paths inside *root* (no ``..``,
    absolute paths, drives, symlinks or junctions).
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"source folder not found: {root}")
    root_resolved = root.resolve(strict=False)
    if subfolders:
        bases: List[Path] = []
        seen = set()
        for raw_name in subfolders:
            if not _safe_relative(raw_name) or _path_has_link_component(root, raw_name):
                raise ValueError(f"unsafe subfolder path: {raw_name!r}")
            base = root / str(raw_name)
            try:
                base_resolved = base.resolve(strict=False)
            except OSError as exc:
                raise ValueError(f"cannot resolve subfolder {raw_name!r}: {exc}") from exc
            if not _is_within(root_resolved, base_resolved):
                raise ValueError(f"subfolder escapes source folder: {raw_name!r}")
            key = os.path.normcase(str(base_resolved))
            if key in seen:
                continue
            seen.add(key)
            bases.append(base)
    else:
        bases = [root]
    for base in bases:
        if not base.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in SKIP_DIR_NAMES and not _path_is_link(Path(dirpath) / d)
            )
            for filename in sorted(filenames):
                if os.path.splitext(filename)[1].lower() not in IMAGE_EXTENSIONS:
                    continue
                path = Path(dirpath) / filename
                if _path_is_link(path):
                    continue
                rel = path.relative_to(root).as_posix()
                yield rel, path


def is_screenshot_name(rel: str) -> bool:
    low = rel.replace("\\", "/").lower()
    parts = [part for part in low.split("/") if part]
    if not parts:
        return False
    base = parts[-1]
    if any(part in ("screenshots", "screenshot") for part in parts[:-1]):
        return True
    return base.startswith("screenshot")


def decide_label(face_count: int, top3: Sequence[Tuple[str, float]], rel: str) -> Tuple[str, str]:
    """Decisive rule: face detected => PERSON; screenshot filename => Docs; else CLIP top-1."""
    if face_count > 0:
        return PERSON_LABEL, f"face:{face_count}"
    if not top3:
        return UNREADABLE_LABEL, "unreadable"
    top1 = top3[0][0]
    if top1 == PERSON_LABEL:
        return PERSON_LABEL, "clip-person"
    if is_screenshot_name(rel):
        return SCREENSHOT_LABEL, "filename-screenshot"
    return top1, "clip"


def summarize_manifest(rows: Iterable[dict]) -> dict:
    counts: Dict[str, int] = {}
    bytes_by: Dict[str, int] = {}
    total = 0
    for row in rows:
        total += 1
        label = str(row.get("label", UNREADABLE_LABEL))
        counts[label] = counts.get(label, 0) + 1
        try:
            size = int(row.get("size", 0) or 0)
        except (TypeError, ValueError):
            size = 0
        bytes_by[label] = bytes_by.get(label, 0) + size
    return {
        "total": total,
        "counts": dict(sorted(counts.items())),
        "bytes_by_label": dict(sorted(bytes_by.items())),
        "GiB_by_label": {k: round(v / 2**30, 3) for k, v in sorted(bytes_by.items())},
    }


# --------------------------------------------------------------------------- setup / models
def missing_packages() -> List[str]:
    """Return pip package names for missing optional imports (no imports happen)."""
    missing: List[str] = []
    for module_name, pip_name in OPTIONAL_PACKAGES.items():
        try:
            spec = importlib.util.find_spec(module_name)
        except (ImportError, ValueError):
            spec = None
        if spec is None:
            missing.append(pip_name)
    return missing


def missing_model_files(
    models_dir: Optional[str | Path] = None, verify_hashes: bool = False
) -> List[str]:
    """Return relative model paths that are missing or fail size/hash checks."""
    folder = resolve_models_dir(models_dir)
    problems: List[str] = []
    for rel, meta in MODEL_FILES.items():
        path = folder / rel
        try:
            if not path.is_file() or path.stat().st_size != meta["size"]:
                problems.append(rel)
                continue
            if verify_hashes and sha256_file(path) != meta["sha256"]:
                problems.append(rel)
        except OSError:
            problems.append(rel)
    return problems


def check_environment(
    models_dir: Optional[str | Path] = None, verify_hashes: bool = False
) -> dict:
    """Check optional packages and model files; returns a JSON-friendly report."""
    folder = resolve_models_dir(models_dir)
    missing_pkgs = missing_packages()
    missing_models = missing_model_files(folder, verify_hashes=verify_hashes)
    ready = not missing_pkgs and not missing_models
    commands: List[str] = []
    if missing_pkgs:
        commands.append(
            "py -m pip install -r requirements-imagesort.txt   "
            "(or: py -m pip install \"zfoldersize[imagesort]\")"
        )
    if missing_models:
        commands.append(
            f'py -m zfoldersize imagesort download --models "{folder}"'
        )
    return {
        "ready": ready,
        "models_dir": str(folder),
        "missing_packages": missing_pkgs,
        "missing_models": missing_models,
        "hashes_verified": bool(verify_hashes),
        "commands": commands,
        "hint": (
            "Image sort is ready."
            if ready
            else "Run the commands below, then click Check setup again."
        ),
    }


def _download_progress(progress, rel: str, done: int, total: int) -> None:
    if progress is None:
        return
    try:
        progress(rel, done, total)
    except Exception:  # noqa: BLE001 - progress display must never break download
        pass


def download_models(
    models_dir: Optional[str | Path] = None,
    force: bool = False,
    progress: Optional[Callable[[str, int, int], None]] = None,
) -> Path:
    """Download the ONNX models and verify size + SHA-256.  Returns the folder."""
    folder = resolve_models_dir(models_dir)
    for rel, meta in MODEL_FILES.items():
        out = folder / rel
        total = int(meta["size"])
        try:
            cached = (
                out.is_file()
                and not force
                and out.stat().st_size == total
                and sha256_file(out) == meta["sha256"]
            )
        except OSError:
            cached = False
        if cached:
            _download_progress(progress, rel, total, total)
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(out.suffix + ".part")
        request = urllib.request.Request(
            meta["url"], headers={"User-Agent": f"zfoldersize-imagesort/{IMAGESORT_VERSION}"}
        )
        done = 0
        try:
            with urllib.request.urlopen(request, timeout=120) as response, open(tmp, "wb") as handle:
                while True:
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    _download_progress(progress, rel, done, total)
            if tmp.stat().st_size != total:
                raise ImageSortError(
                    f"size mismatch for {rel}: got {tmp.stat().st_size}, expected {total}"
                )
            digest = sha256_file(tmp)
            if digest != meta["sha256"]:
                raise ImageSortError(
                    f"SHA-256 mismatch for {rel}: got {digest}, expected {meta['sha256']}"
                )
            tmp.replace(out)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
    return folder


def load_categories(path: str | Path) -> Dict[str, List[str]]:
    """Load and validate a custom categories JSON file (label -> list of prompts)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ImageSortError(f"cannot read categories file: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ImageSortError(f"invalid categories JSON: {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise ImageSortError("categories file must be a non-empty JSON object")
    result: Dict[str, List[str]] = {}
    for label, prompts in data.items():
        if not isinstance(label, str) or not label.strip():
            raise ImageSortError("category labels must be non-empty strings")
        if not _safe_component(label):
            raise ImageSortError(f"unsafe category label: {label!r}")
        if not isinstance(prompts, list) or not prompts or not all(
            isinstance(p, str) and p.strip() for p in prompts
        ):
            raise ImageSortError(f"category {label!r} must have a non-empty list of prompts")
        result[label] = list(prompts)
    if PERSON_LABEL not in result:
        raise ImageSortError(f"categories file must include the {PERSON_LABEL} category")
    return result


# --------------------------------------------------------------------------- classifier
def _require_dependencies() -> None:
    missing = missing_packages()
    if missing:
        raise ImageSortError(
            "Missing optional packages for image sort: "
            + ", ".join(missing)
            + "\nRun: py -m pip install -r requirements-imagesort.txt"
            '   (or: py -m pip install "zfoldersize[imagesort]")'
        )


class LocalClassifier:
    """Lazy-loading wrapper around ONNX YuNet + quantized CLIP ViT-B/32."""

    def __init__(
        self,
        models_dir: Optional[str | Path] = None,
        face_max_side: int = 960,
        face_score: float = 0.5,
        batch_size: int = 16,
        categories: Optional[Dict[str, List[str]]] = None,
    ):
        _require_dependencies()
        import cv2
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer

        self.cv2 = cv2
        self.np = np
        self.models_dir = resolve_models_dir(models_dir)
        clip_dir = self.models_dir / "clip"
        yunet = self.models_dir / "yunet.onnx"
        vision = clip_dir / "vision_model_quantized.onnx"
        text = clip_dir / "text_model_quantized.onnx"
        tokfile = clip_dir / "tokenizer.json"
        for path in (yunet, vision, text, tokfile):
            if not path.is_file():
                raise ImageSortError(
                    f"Model file missing: {path}\n"
                    f'Run: py -m zfoldersize imagesort download --models "{self.models_dir}"'
                )
        self.face_max_side = int(face_max_side)
        self.face_score = float(face_score)
        self.batch_size = max(1, int(batch_size))
        self.cats = dict(categories or DEFAULT_CATEGORIES)
        if PERSON_LABEL not in self.cats:
            self.cats[PERSON_LABEL] = list(DEFAULT_CATEGORIES[PERSON_LABEL])
        if SCREENSHOT_LABEL not in self.cats:
            self.cats[SCREENSHOT_LABEL] = list(DEFAULT_CATEGORIES[SCREENSHOT_LABEL])
        self.names = list(self.cats.keys())
        self.tok = Tokenizer.from_file(str(tokfile))
        self.vs = ort.InferenceSession(str(vision), providers=["CPUExecutionProvider"])
        self.ts = ort.InferenceSession(str(text), providers=["CPUExecutionProvider"])
        # Detector threshold slightly below the acceptance score to keep recall high.
        self.det = cv2.FaceDetectorYN_create(
            str(yunet),
            "",
            (self.face_max_side, self.face_max_side),
            max(0.1, self.face_score - 0.05),
            0.3,
            5000,
        )
        self.centroids = self._build_centroids()

    def _token_ids(self, prompts: Sequence[str]):
        np = self.np
        rows = []
        for prompt in prompts:
            ids = self.tok.encode(prompt).ids[:77]
            rows.append((ids + [49407] * 77)[:77])
        return np.array(rows, dtype=np.int64)

    def _build_centroids(self):
        np = self.np
        centroids = []
        for name in self.names:
            out = self.ts.run(None, {"input_ids": self._token_ids(self.cats[name])})[0]
            out = out.astype(np.float32)
            out /= np.linalg.norm(out, axis=1, keepdims=True)
            mean = out.mean(axis=0)
            mean /= np.linalg.norm(mean)
            centroids.append(mean)
        return np.stack(centroids)

    def _read_image(self, path: Path):
        np, cv2 = self.np, self.cv2
        try:
            data = np.fromfile(str(path), dtype=np.uint8)
            img = cv2.imdecode(data, cv2.IMREAD_COLOR)
            if img is not None:
                return img
        except Exception:  # noqa: BLE001 - fall back to Pillow
            pass
        try:
            from PIL import Image

            pil = Image.open(path).convert("RGB")
            return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
        except Exception:  # noqa: BLE001 - unreadable image
            return None

    def _clip_input(self, img):
        cv2, np = self.cv2, self.np
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        height, width = rgb.shape[:2]
        scale = 224.0 / min(height, width)
        new_h = max(224, int(round(height * scale)))
        new_w = max(224, int(round(width * scale)))
        resized = cv2.resize(rgb, (new_w, new_h), interpolation=cv2.INTER_CUBIC)
        y0 = (new_h - 224) // 2
        x0 = (new_w - 224) // 2
        crop = resized[y0:y0 + 224, x0:x0 + 224].astype(np.float32) / 255.0
        mean = np.array(_CLIP_MEAN, dtype=np.float32)
        std = np.array(_CLIP_STD, dtype=np.float32)
        return ((crop - mean) / std).transpose(2, 0, 1)

    def _face_count(self, img) -> int:
        cv2 = self.cv2
        try:
            height, width = img.shape[:2]
            scale = min(1.0, self.face_max_side / float(max(height, width)))
            if scale < 1.0:
                small = cv2.resize(
                    img, (max(1, int(width * scale)), max(1, int(height * scale)))
                )
            else:
                small = img
            self.det.setInputSize((small.shape[1], small.shape[0]))
            _ok, faces = self.det.detect(small)
            if faces is None or len(faces) == 0:
                return 0
            if faces.shape[1] >= 15:
                return int((faces[:, 14] >= self.face_score).sum())
            return int(len(faces))
        except Exception:  # noqa: BLE001 - detector failure = no face
            return 0

    def classify_paths(self, items: Sequence[Tuple[str, Path]]):
        """Yield manifest records for (relative_path, Path) items."""
        np = self.np
        for start in range(0, len(items), self.batch_size):
            chunk = list(items[start:start + self.batch_size])
            inputs = []
            pending: List[Tuple[str, int, int]] = []
            for rel, path in chunk:
                try:
                    size = path.stat().st_size
                except OSError:
                    size = 0
                img = self._read_image(path)
                if img is None:
                    yield {
                        "rel": rel,
                        "size": size,
                        "label": UNREADABLE_LABEL,
                        "reason": "unreadable",
                        "face_count": 0,
                        "top3": [],
                    }
                    continue
                face_count = self._face_count(img)
                inputs.append(self._clip_input(img))
                pending.append((rel, size, face_count))
            if inputs:
                batch = np.stack(inputs).astype(np.float32)
                emb = self.vs.run(None, {"pixel_values": batch})[0].astype(np.float32)
                emb /= np.linalg.norm(emb, axis=1, keepdims=True)
                sims = emb @ self.centroids.T
                for i, (rel, size, face_count) in enumerate(pending):
                    order = np.argsort(-sims[i])[:3]
                    top3 = [(self.names[j], round(float(sims[i, j]), 4)) for j in order]
                    label, reason = decide_label(face_count, top3, rel)
                    yield {
                        "rel": rel,
                        "size": size,
                        "label": label,
                        "reason": reason,
                        "face_count": face_count,
                        "top3": top3,
                    }


def _atomic_write_text(path: Path, writer: Callable) -> None:
    """Write via a same-folder temp file and os.replace only after success."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".part", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            writer(handle)
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def classify_images(
    source: str | Path,
    manifest_path: str | Path,
    summary_path: Optional[str | Path] = None,
    subfolders: Optional[Sequence[str]] = None,
    models_dir: Optional[str | Path] = None,
    face_max_side: int = 960,
    face_score: float = 0.5,
    batch_size: int = 16,
    categories: Optional[Dict[str, List[str]]] = None,
    progress: Optional[Callable[[int, int], None]] = None,
) -> Tuple[List[dict], dict]:
    """Classify all images under *source*; atomically write manifest + summary.

    No photo is moved or deleted.  On failure (for example missing models or an
    interrupted classifier) any previous manifest/summary is left untouched and
    temporary files are removed.
    """
    items = list(iter_images(source, subfolders=subfolders))
    classifier = LocalClassifier(
        models_dir=models_dir,
        face_max_side=face_max_side,
        face_score=face_score,
        batch_size=batch_size,
        categories=categories,
    )
    manifest = Path(manifest_path)
    rows: List[dict] = []
    total = len(items)
    done = 0

    def write_manifest(handle) -> None:
        nonlocal done
        done = 0
        for record in classifier.classify_paths(items):
            rows.append(record)
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            done += 1
            if progress and (done == total or done % 25 == 0):
                progress(done, total)

    _atomic_write_text(manifest, write_manifest)
    if progress and done == 0 and total == 0:
        progress(0, 0)
    summary = summarize_manifest(rows)
    summary["version"] = IMAGESORT_VERSION
    summary["source"] = str(Path(source).resolve())
    if summary_path:
        sp = Path(summary_path)

        def write_summary(handle) -> None:
            handle.write(json.dumps(summary, ensure_ascii=False, indent=2))

        _atomic_write_text(sp, write_summary)
    return rows, summary


# --------------------------------------------------------------------------- archive
def load_manifest(manifest_path: str | Path) -> List[dict]:
    rows: List[dict] = []
    with open(manifest_path, "r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"invalid manifest JSON at line {number}: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"invalid manifest row at line {number}: not an object")
            rows.append(row)
    return rows


def _safe_component(value) -> bool:
    if not isinstance(value, str) or not value or value in (".", ".."):
        return False
    if any(ch in value for ch in ("/", "\\", "\x00", ":")):
        return False
    if any(ord(ch) < 32 for ch in value):
        return False
    return True


def _safe_relative(rel) -> bool:
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return False
    if rel.startswith(("/", "\\")) or os.path.isabs(rel):
        return False
    if len(rel) >= 2 and rel[1] == ":":
        return False
    parts = rel.replace("\\", "/").split("/")
    if not parts or any(part in ("", ".", "..") for part in parts):
        return False
    # Reject ':' everywhere: prevents Windows drive paths and NTFS ADS names
    # such as "a.jpg:stream" that could bypass the destination existence check.
    if any(":" in part or any(ord(ch) < 32 for ch in part) for part in parts):
        return False
    return True


def _parse_expected_size(raw) -> Optional[int]:
    """Return a non-negative integer size, or None if missing/invalid."""
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, float) and not raw.is_integer():
        return None
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return value


def _unlink_with_readonly_retry(path: Path) -> None:
    try:
        os.unlink(str(path))
    except PermissionError:
        try:
            os.chmod(str(path), stat.S_IWRITE | stat.S_IREAD)
        except OSError:
            pass
        os.unlink(str(path))


def _safe_move_no_overwrite(src: Path, dst: Path, expected_size: int) -> bool:
    """Move file *src* to *dst* without ever overwriting *dst*.

    Returns True when moved, False when the destination already exists.
    Raises OSError if the move fails; source remains intact in that case where
    possible.  Uses an atomic hard link on the same filesystem, falling back to
    an exclusive-create copy (dst opened with ``xb``) across filesystems.
    """
    if os.path.lexists(str(dst)):
        return False
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(str(src), str(dst))
    except FileExistsError:
        return False
    except OSError:
        pass  # cross-device or filesystem without hard links -> exclusive copy
    else:
        try:
            if os.path.getsize(str(dst)) != expected_size:
                raise OSError("destination size mismatch after move")
            _unlink_with_readonly_retry(src)
        except Exception:
            try:
                os.unlink(str(dst))
            except OSError:
                pass
            raise
        return True
    created = False
    try:
        with open(src, "rb") as source_handle:
            try:
                dest_handle = open(dst, "xb")  # exclusive create: fails if dst appeared
            except FileExistsError:
                return False
            created = True
            with dest_handle:
                shutil.copyfileobj(source_handle, dest_handle, 1024 * 1024)
                dest_handle.flush()
                try:
                    os.fsync(dest_handle.fileno())
                except OSError:
                    pass
        try:
            shutil.copystat(str(src), str(dst))
        except OSError:
            pass
        if dst.stat().st_size != expected_size:
            raise OSError("destination size mismatch after move")
        _unlink_with_readonly_retry(src)
        return True
    except Exception:
        if created:
            try:
                os.unlink(str(dst))
            except OSError:
                pass
        raise


def archive_images(
    manifest_path: str | Path,
    source: str | Path,
    dest: str | Path,
    apply: bool = False,
    keep_labels: Optional[Sequence[str]] = DEFAULT_KEEP_LABELS,
    journal_path: Optional[str | Path] = None,
    progress: Optional[Callable[[int, int], None]] = None,
) -> dict:
    """Move non-kept images to ``<dest>/<LABEL>/<relative path>``.

    - Dry run by default (``apply=False``): nothing is moved.
    - ``PERSON`` and ``10_Unreadable`` are ALWAYS kept in source; ``keep_labels``
      adds extra labels to keep.
    - Existing destination files are never overwritten (skipped + reported).
    - Manifest paths that are absolute, contain ``..``, use symlinks/junctions,
      or escape the source/destination root are rejected as errors.
    - Missing/invalid manifest sizes and source folders are rejected rather than
      silently moving unverified files.
    """
    source = Path(source)
    dest = Path(dest)
    if not source.is_dir():
        raise ImageSortError(f"source folder not found: {source}")
    problem = destination_problem(source, dest)
    if problem:
        raise ImageSortError(problem)
    keep = set(DEFAULT_KEEP_LABELS) | set(keep_labels or [])
    rows = load_manifest(manifest_path)
    counts = {"move": 0, "skip_keep": 0, "skip_exists": 0, "missing": 0, "error": 0}
    entries: List[dict] = []
    source_resolved = source.resolve(strict=False)
    dest_resolved = dest.resolve(strict=False)

    journal_handle = None
    if journal_path:
        jp = Path(journal_path)
        jp.parent.mkdir(parents=True, exist_ok=True)
        journal_handle = open(jp, "w", encoding="utf-8")

    def emit(status: str, row: dict, **extra) -> None:
        entry = {"status": status, "rel": row.get("rel"), "label": row.get("label"), **extra}
        entries.append(entry)
        if journal_handle is not None:
            journal_handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
            journal_handle.flush()

    total = len(rows)
    try:
        for index, row in enumerate(rows, 1):
            try:
                rel = row.get("rel", "")
                label = row.get("label", UNREADABLE_LABEL)
                if not isinstance(label, str):
                    counts["error"] += 1
                    emit("error", row, error="invalid label type")
                    continue
                if label in keep:
                    counts["skip_keep"] += 1
                    emit("keep", row)
                    continue
                if not _safe_component(label) or not _safe_relative(rel):
                    counts["error"] += 1
                    emit("error", row, error="unsafe manifest label or relative path")
                    continue
                src = source / str(rel)
                if _path_has_link_component(source, str(rel)):
                    counts["error"] += 1
                    emit("error", row, error="source path contains a symlink or junction")
                    continue
                try:
                    src_resolved = src.resolve(strict=False)
                except OSError as exc:
                    counts["error"] += 1
                    emit("error", row, error=f"cannot resolve source path: {exc}")
                    continue
                if not _is_within(source_resolved, src_resolved):
                    counts["error"] += 1
                    emit("error", row, error="source path escapes source folder")
                    continue
                if not src.is_file():
                    counts["missing"] += 1
                    emit("missing_source", row)
                    continue
                expected = _parse_expected_size(row.get("size"))
                if expected is None:
                    counts["error"] += 1
                    emit("error", row, error="invalid or missing size in manifest")
                    continue
                dst = dest / str(label) / str(rel)
                try:
                    dst_resolved = dst.resolve(strict=False)
                except OSError as exc:
                    counts["error"] += 1
                    emit("error", row, error=f"cannot resolve destination path: {exc}")
                    continue
                if not _is_within(dest_resolved, dst_resolved):
                    counts["error"] += 1
                    emit("error", row, error="destination escapes archive root")
                    continue
                if os.path.lexists(str(dst)):
                    counts["skip_exists"] += 1
                    emit("skip_exists", row, dest=str(dst))
                    continue
                try:
                    actual = src.stat().st_size
                except OSError as exc:
                    counts["error"] += 1
                    emit("error", row, error=str(exc))
                    continue
                if actual != expected:
                    counts["error"] += 1
                    emit(
                        "error",
                        row,
                        error=f"size changed: manifest={expected} actual={actual}",
                    )
                    continue
                if apply:
                    try:
                        moved = _safe_move_no_overwrite(src, dst, actual)
                    except Exception as exc:  # noqa: BLE001
                        counts["error"] += 1
                        emit("error", row, error=str(exc))
                    else:
                        if moved:
                            counts["move"] += 1
                            emit("moved", row, dest=str(dst))
                        else:
                            counts["skip_exists"] += 1
                            emit("skip_exists", row, dest=str(dst))
                else:
                    counts["move"] += 1
                    emit("would_move", row, dest=str(dst))
            finally:
                if progress:
                    progress(index, total)
    finally:
        if journal_handle is not None:
            journal_handle.close()
    return {
        "apply": bool(apply),
        "counts": counts,
        "total": total,
        "source": str(source),
        "dest": str(dest),
        "items": entries,
    }
