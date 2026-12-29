"""Downloads the Hugging Face models once. After this the app works without internet."""
import tempfile
from pathlib import Path

import pymupdf

import settings
from service import load_search_models
from ubl_rag import make_converter

print("1/2  Search models: BGE-M3 and the BGE reranker. This is the largest download.")
embed, rerank = load_search_models()
print("     working:", len(embed(["test"])[0]), "dimensions, reranker score", round(rerank([("profit", "Profit after tax")])[0], 3))

print("2/2  Docling: layout, table and OCR models")
with tempfile.TemporaryDirectory() as folder:
    # One text page and one image page, so the OCR models are fetched as well.
    source = pymupdf.open()
    page = source.new_page()
    page.insert_text((72, 100), "Profit after taxation 128,008,847", fontsize=18)
    picture = page.get_pixmap(dpi=150)  # before new_page(), which invalidates `page`
    source.new_page().insert_image(pymupdf.Rect(0, 0, 595, 842), pixmap=picture)
    source.save(Path(folder) / "test.pdf")
    text = make_converter(settings.DOCLING_DEVICE).convert(Path(folder) / "test.pdf").document.export_to_markdown()
    print("     working:", "128,008,847" in text)
print("All models are ready.")
