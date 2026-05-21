"""Egységes feldolgozó belépési pont – kiterjesztés alapján választ modult."""
from __future__ import annotations

import os
from gepesz_app.models import ExtractionResult


def process_file(path: str, project_name: str = "") -> ExtractionResult:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".dxf":
        from gepesz_app.recognition.dxf_processor import process_dxf
        return process_dxf(path, project_name)
    if ext == ".pdf":
        from gepesz_app.recognition.pdf_processor import process_pdf
        return process_pdf(path, project_name)
    if ext in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
        from gepesz_app.recognition.image_processor import process_image
        return process_image(path, project_name)
    if ext == ".dwg":
        result = ExtractionResult()
        result.log.append(
            "A DWG közvetlen olvasása nem támogatott. "
            "Konvertáld DXF-be (pl. ODA File Converter)."
        )
        return result

    result = ExtractionResult()
    result.log.append(f"Ismeretlen kiterjesztés: {ext}")
    return result
