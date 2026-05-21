"""PDF tervek feldolgozása (vektoros és raszteres) – PyMuPDF + OCR.

- Vektoros PDF-ből kinyeri a vonalakat (csőhossz becslés) és szövegeket.
- Raszteres / szkennelt PDF esetén oldalanként képpé renderel és a kép-modul
  ágára adja át.
"""
from __future__ import annotations

import math
import os
from collections import defaultdict
from typing import List, Optional, Tuple

from gepesz_app.models import (
    ExtractionResult, Pipe, Fitting, Equipment, Valve, ProjectInfo,
)
from gepesz_app.recognition.heuristics import (
    detect_system, detect_material, detect_equipment, detect_valve,
    parse_dn, parse_scale,
)


def process_pdf(path: str, project_name: str = "") -> ExtractionResult:
    result = ExtractionResult()
    result.project = ProjectInfo(
        project_name=project_name or os.path.splitext(os.path.basename(path))[0],
        source_file=path,
    )

    try:
        import fitz  # PyMuPDF
    except ImportError:
        result.log.append("Hiányzó modul: PyMuPDF. Telepítés: pip install pymupdf")
        return result

    try:
        doc = fitz.open(path)
    except Exception as e:
        result.log.append(f"PDF megnyitási hiba: {e}")
        return result

    # globális szöveggyűjtő (scale, drawing number)
    all_text_parts: List[str] = []

    pipe_lengths = defaultdict(float)  # (sys, mat, dn) -> length [pdf points]
    eq_counter   = defaultdict(int)
    valve_counter = defaultdict(int)

    # PDF egység: 1 pt = 1/72 inch = 0.352778 mm
    pt_to_mm = 25.4 / 72.0

    for page_index, page in enumerate(doc):
        # --- szöveges tartalom ---
        try:
            txt = page.get_text("text") or ""
        except Exception:
            txt = ""
        all_text_parts.append(txt)

        # rendszer/anyag/DN dúsítás a teljes oldalszöveg alapján – fallback
        page_system = detect_system(txt) or "Egyéb"
        page_material = detect_material(txt) or "Ismeretlen"

        # --- vektoros rajzelemek (vonalak, görbék) ---
        page_line_len = 0.0
        try:
            drawings = page.get_drawings()
        except Exception:
            drawings = []

        for d in drawings:
            for item in d.get("items", []):
                op = item[0]
                if op == "l":  # line
                    p1, p2 = item[1], item[2]
                    page_line_len += math.hypot(p2.x - p1.x, p2.y - p1.y)
                elif op == "re":  # rectangle perimeter
                    r = item[1]
                    page_line_len += 2 * (r.width + r.height)
                elif op == "c":  # bezier – ívhossz becslés a chord-ból
                    p1, _, _, p4 = item[1], item[2], item[3], item[4]
                    page_line_len += math.hypot(p4.x - p1.x, p4.y - p1.y)

        if page_line_len > 0:
            key = (page_system, page_material, "")
            pipe_lengths[key] += page_line_len

        # --- berendezések / szerelvények: szövegegyezésből ---
        for line in txt.splitlines():
            eq = detect_equipment(line)
            if eq:
                eq_counter[(eq, line.strip()[:60])] += 1
                continue
            valve = detect_valve(line)
            if valve:
                dn = parse_dn(line) or ""
                valve_counter[(valve, dn, line.strip()[:60])] += 1

        # --- ha a vektoros tartalom üres és a szöveg is, raszteres terv ---
        if not drawings and len(txt.strip()) < 20:
            result.log.append(
                f"PDF {page_index + 1}. oldal raszteresnek tűnik – OCR ajánlott."
            )
            try:
                pix = page.get_pixmap(dpi=200)
                img_path = f"{path}.page{page_index + 1}.png"
                pix.save(img_path)
                from gepesz_app.recognition.image_processor import process_image
                sub = process_image(img_path, project_name=result.project.project_name)
                _merge_results(result, sub)
                try:
                    os.remove(img_path)
                except Exception:
                    pass
            except Exception as e:
                result.log.append(f"OCR fallback hiba: {e}")

    # méretarány a teljes szövegből
    full_text = "\n".join(all_text_parts)
    sc = parse_scale(full_text)
    if sc:
        result.project.scale = sc
        result.log.append(f"Méretarány felismerve: {sc}")

    # csőhosszak méterre váltása: pt -> mm -> a méretaránynak megfelelően
    scale_factor = 1.0
    if sc:
        try:
            scale_factor = float(sc.split(":")[1])
        except Exception:
            scale_factor = 1.0

    for (sys_, mat, dn), pts_len in pipe_lengths.items():
        mm = pts_len * pt_to_mm * scale_factor
        m = mm / 1000.0
        if m < 0.01:
            continue
        result.pipes.append(Pipe(
            system=sys_, material=mat, size_dn=dn,
            section_name="PDF vektoros",
            length_m=m,
            note="PDF vonalak becsült hossza",
        ))

    for (eq, line), qty in eq_counter.items():
        result.equipment.append(Equipment(
            name=eq, type=line, quantity=qty, note="PDF szövegből"
        ))

    for (valve, dn, line), qty in valve_counter.items():
        result.valves.append(Valve(
            name=valve, type=line, size_dn=dn, quantity=qty, note="PDF szövegből"
        ))

    # detected systems
    sys_set = {p.system for p in result.pipes if p.system != "Egyéb"}
    detected = detect_system(full_text)
    if detected:
        sys_set.add(detected)
    result.project.detected_systems = sorted(sys_set)

    doc.close()
    result.log.append(
        f"PDF feldolgozva: {len(result.pipes)} csőtétel, "
        f"{len(result.equipment)} berendezés, {len(result.valves)} szerelvény."
    )
    return result


def _merge_results(target: ExtractionResult, src: ExtractionResult) -> None:
    target.pipes.extend(src.pipes)
    target.fittings.extend(src.fittings)
    target.equipment.extend(src.equipment)
    target.valves.extend(src.valves)
    target.log.extend(src.log)
