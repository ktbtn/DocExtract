import sys
import unittest
import uuid
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT / "src"))
from docextract.render import render_page
from docextract.ocr_engine import LocalOCR

class RenderTest(unittest.TestCase):
    def test_image(self):
        with render_page(ROOT / "tests" / "ocr_probe.png") as img:
            self.assertEqual(img.mode, "RGB")
            self.assertEqual(img.size, (1400,600))

    def test_pdf(self):
        path = ROOT / ".tmp" / (uuid.uuid4().hex + ".pdf")
        try:
            Image.new("RGB",(300,200),"white").save(path, "PDF")
            with render_page(path) as img:
                self.assertGreater(img.width, 0)
                self.assertGreater(img.height, 0)
            with self.assertRaises(IndexError):
                render_page(path,2)
        finally:
            path.unlink(missing_ok=True)

    def test_missing_model_rejected(self):
        # No network allowed; absent local model directory must fail closed.
        from unittest.mock import patch
        with patch("docextract.ocr_engine.configure_environment"):
            with self.assertRaises(FileNotFoundError):
                LocalOCR(ROOT / ".tmp" / "no-model-test")
