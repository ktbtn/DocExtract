"""Local CPU OCR adapter. Runtime uses only explicit model directories."""
from __future__ import annotations

import os
from pathlib import Path

DETECTOR = "PP-OCRv5_mobile_det"
RECOGNIZER = "PP-OCRv5_mobile_rec"

def configure_environment(root: Path, download: bool = False):
    if download: raise ValueError("离线版不允许下载模型")
    root = root.resolve()
    home = root / ".cache" / "home"
    temp = root / ".tmp"
    for folder in (home, temp, root / "models"):
        folder.mkdir(parents=True, exist_ok=True)
    os.environ.update({
        "USERPROFILE": str(home), "HOME": str(home),
        "TEMP": str(temp), "TMP": str(temp),
        "PADDLE_PDX_CACHE_HOME": str(root / "models"),
        "HF_HOME": str(root / ".cache" / "huggingface"),
        "MODELSCOPE_CACHE": str(root / ".cache" / "modelscope"),
        "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "VSCMD_SKIP_SENDTELEMETRY": "1",
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "MPLCONFIGDIR": str(home / ".matplotlib"),
    })

class LocalOCR:
    def __init__(self, root, *, download=False):
        root = Path(root).resolve()
        configure_environment(root, download)
        cache = root / "models" / "official_models"
        params = dict(text_detection_model_name=DETECTOR,
                      text_recognition_model_name=RECOGNIZER,
                      use_doc_orientation_classify=False,
                      use_doc_unwarping=False, use_textline_orientation=False,
                      device="cpu", enable_mkldnn=False)
        for name, key in ((DETECTOR,"text_detection_model_dir"),
                          (RECOGNIZER,"text_recognition_model_dir")):
            model = cache / name
            if all((model / ("inference."+ext)).is_file() and (model / ("inference."+ext)).stat().st_size for ext in ("json","yml","pdiparams")):
                params[key] = os.path.relpath(model) if Path.cwd().drive == root.drive else str(model)
            else:
                raise FileNotFoundError(f"请从本地可信副本补齐模型，不会联网下载。缺少文件或文件为空：{model}")
        from paddleocr import PaddleOCR
        self.engine = PaddleOCR(**params)

    def recognize(self, image):
        import numpy as np
        from PIL import Image, ImageOps
        with Image.open(image) as source:
            rgb = ImageOps.exif_transpose(source).convert("RGB")
            return self.recognize_image(rgb)

    def recognize_image(self,rgb):
        import numpy as np
        bgr = np.asarray(rgb)[:, :, ::-1].copy()
        results = []
        for result in self.engine.predict(bgr):
            for text, score, polygon in zip(result["rec_texts"], result["rec_scores"], result["rec_polys"]):
                results.append({"text": str(text), "confidence": float(score),
                                "polygon": [[float(x),float(y)] for x,y in polygon]})
        return results


