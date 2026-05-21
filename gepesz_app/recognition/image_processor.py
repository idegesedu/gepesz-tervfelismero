"""Raszteres tervek (PNG/JPG vagy szkennelt PDF) feldolgozása.

Egyszerű OpenCV-alapú vonalfelismerés (Hough) + Tesseract OCR a szöveges
jelölésekhez. A 3. fejlesztési fázis alap-implementációja.
"""
from __future__ import annotations

import os
import math
from collections import defaultdict
from typing import List, Optional, Tuple

from gepesz_app.models import (
    ExtractionResult, Pipe, Fitting, Equipment, Valve, ProjectInfo,
)
from gepesz_app.recognition.heuristics import (
    detect_system, detect_material, detect_equipment, detect_valve,
    parse_dn, parse_scale,
)


def process_image(path: str, project_name: str = "",
                  scale_str: Optional[str] = None,
                  px_per_meter: Optional[float] = None) -> ExtractionResult:
    """
    Args:
        path: kép útvonala (PNG/JPG/BMP/TIFF).
        scale_str: opcionális méretarány pl. "1:50".
        px_per_meter: ha ismert kalibráció (pixel/m), felülírja a méretarányt.
    """
    result = ExtractionResult()
    result.project = ProjectInfo(
        project_name=project_name or os.path.splitext(os.path.basename(path))[0],
        source_file=path,
    )

    try:
        import cv2
        import numpy as np
    except ImportError:
        result.log.append("Hiányzó modul: opencv-python / numpy.")
        return result

    img = cv2.imread(path)
    if img is None:
        result.log.append(f"Nem tölthető be a kép: {path}")
        return result

    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # ---------------- OCR ----------------
    ocr_text = ""
    try:
        import pytesseract
        tess_path = os.environ.get("TESSERACT_CMD")
        if tess_path and os.path.exists(tess_path):
            pytesseract.pytesseract.tesseract_cmd = tess_path
        # magyar+angol modell, ha elérhető – egyébként default
        try:
            ocr_text = pytesseract.image_to_string(gray, lang="hun+eng")
        except Exception:
            ocr_text = pytesseract.image_to_string(gray)
        result.log.append(f"OCR sikeres ({len(ocr_text)} karakter).")
    except Exception as e:
        result.log.append(f"OCR kihagyva ({e}). Telepítsd a Tesseractot.")

    # ---------------- Méretarány ----------------
    scale = scale_str or parse_scale(ocr_text)
    if scale:
        result.project.scale = scale

    # px -> méter konverzió becslése
    px2m = None
    if px_per_meter and px_per_meter > 0:
        px2m = 1.0 / px_per_meter
    elif scale:
        try:
            # feltételezés: 200 DPI körüli renderelés (PDF/szkennelés)
            # 1 inch = 25.4 mm, 200 DPI -> 1 px = 25.4/200 mm
            dpi = 200.0
            mm_per_px = 25.4 / dpi
            sc_num = float(scale.split(":")[1])
            px2m = (mm_per_px * sc_num) / 1000.0
        except Exception:
            px2m = None

    # ---------------- Vonalfelismerés (csövek) ----------------
    edges = cv2.Canny(gray, 80, 200, apertureSize=3)
    lines = cv2.HoughLinesP(
        edges, 1, math.pi / 180, threshold=80,
        minLineLength=max(30, min(h, w) // 50),
        maxLineGap=10,
    )

    total_px = 0.0
    seg_count = 0
    if lines is not None:
        for ln in lines:
            x1, y1, x2, y2 = ln[0]
            total_px += math.hypot(x2 - x1, y2 - y1)
            seg_count += 1

    if total_px > 0:
        sys_ = detect_system(ocr_text) or "Egyéb"
        mat  = detect_material(ocr_text) or "Ismeretlen"
        dn   = parse_dn(ocr_text) or ""
        if px2m:
            length_m = total_px * px2m
        else:
            # nincs kalibráció - csak pixelhossz jelölve, méter mező 0
            length_m = 0.0
            result.log.append(
                "Nincs méretarány-kalibráció – csőhosszak méterben nem becsülhetők."
            )
        result.pipes.append(Pipe(
            system=sys_, material=mat, size_dn=dn,
            section_name=f"Felismert vonalak ({seg_count} szakasz)",
            length_m=length_m,
            note="Raszteres kép – CV becslés",
        ))

    # ---------------- Berendezések / szerelvények az OCR-szövegből ----------------
    eq_counter = defaultdict(int)
    valve_counter = defaultdict(int)
    for line in (ocr_text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        eq = detect_equipment(line)
        if eq:
            eq_counter[(eq, line[:60])] += 1
            continue
        v = detect_valve(line)
        if v:
            valve_counter[(v, parse_dn(line) or "", line[:60])] += 1

    for (eq, line), qty in eq_counter.items():
        result.equipment.append(Equipment(name=eq, type=line, quantity=qty,
                                          note="OCR szövegből"))
    for (v, dn, line), qty in valve_counter.items():
        result.valves.append(Valve(name=v, type=line, size_dn=dn, quantity=qty,
                                   note="OCR szövegből"))

    # ---------------- Detektált rendszerek ----------------
    sys_set = {p.system for p in result.pipes if p.system != "Egyéb"}
    if ocr_text:
        s = detect_system(ocr_text)
        if s:
            sys_set.add(s)
    result.project.detected_systems = sorted(sys_set)

    result.log.append(
        f"Kép feldolgozva: {len(result.pipes)} csőtétel, "
        f"{len(result.equipment)} berendezés, {len(result.valves)} szerelvény."
    )
    return result
