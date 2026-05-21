"""DXF tervek feldolgozása ezdxf segítségével.

A rétegnevekből és blokknevekből próbálja meg felismerni:
  - rendszer (fűtés, HMV, csatorna...)
  - anyag (Cu, PPR, PEX...)
  - méretarány (a $DIMSCALE / $LTSCALE / fejléc szövegekből)
  - csőhosszakat (LINE, LWPOLYLINE, POLYLINE, ARC -> ívhossz)
  - berendezések / szerelvények (INSERT blokk-hivatkozásokból)
  - idomok (vertex-elemzés / közeli csősarokpontok)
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


def process_dxf(path: str, project_name: str = "") -> ExtractionResult:
    """DXF fájl feldolgozása. Hiba esetén üres eredménnyel + log üzenettel tér vissza."""
    result = ExtractionResult()
    result.project = ProjectInfo(
        project_name=project_name or os.path.splitext(os.path.basename(path))[0],
        source_file=path,
    )

    try:
        import ezdxf
        from ezdxf import bbox
    except ImportError:
        result.log.append("Hiányzó modul: ezdxf. Telepítés: pip install ezdxf")
        return result

    try:
        doc = ezdxf.readfile(path)
    except Exception as e:
        result.log.append(f"DXF olvasási hiba: {e}")
        return result

    msp = doc.modelspace()

    # --- méretarány a fejlécből vagy szövegekből ---
    scale = _detect_scale_from_doc(doc, msp)
    if scale:
        result.project.scale = scale
        result.log.append(f"Méretarány felismerve: {scale}")

    # --- réteg -> (rendszer, anyag, DN) cache ---
    layer_meta = {}
    for layer in doc.layers:
        name = layer.dxf.name
        layer_meta[name] = (
            detect_system(name),
            detect_material(name),
            parse_dn(name),
        )

    # --- csővezetékek hosszának kigyűjtése ---
    pipe_lengths = defaultdict(float)  # (system, material, dn, section) -> length [drawing units]

    for e in msp:
        dtype = e.dxftype()
        layer_name = getattr(e.dxf, "layer", "0")
        sys_, mat, dn = layer_meta.get(layer_name, (None, None, None))

        length = 0.0
        if dtype == "LINE":
            length = _line_length(e.dxf.start, e.dxf.end)
        elif dtype == "LWPOLYLINE":
            length = _polyline_length([(p[0], p[1]) for p in e.get_points()],
                                       closed=e.closed)
        elif dtype == "POLYLINE":
            pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
            length = _polyline_length(pts, closed=getattr(e, "is_closed", False))
        elif dtype == "ARC":
            try:
                length = abs(math.radians(e.dxf.end_angle - e.dxf.start_angle)) * e.dxf.radius
            except Exception:
                length = 0.0
        else:
            continue

        if length <= 0:
            continue

        key = (sys_ or "Egyéb", mat or "Ismeretlen", dn or "", layer_name)
        pipe_lengths[key] += length

    # méretarány-szorzó (DXF rajzi egység -> méter konverzió)
    unit_to_m = _unit_factor(doc)

    for (sys_, mat, dn, layer_name), draw_len in pipe_lengths.items():
        # ha van scale (pl. 1:50), és a rajz mm-ben van, a hossz már m-ben jön
        # ki: draw_len [mm] * 0.001 = m. A scale csak információs.
        length_m = draw_len * unit_to_m
        if length_m < 0.01:
            continue
        result.pipes.append(Pipe(
            system=sys_, material=mat, size_dn=dn,
            section_name=layer_name,
            length_m=length_m,
            note="DXF rétegből",
        ))

    # --- berendezések / szerelvények / idomok az INSERT (blokk-hivatkozás) elemekből ---
    block_counts = defaultdict(int)        # block_name -> count
    block_layers = defaultdict(list)       # block_name -> [layer_name, ...]
    for e in msp.query("INSERT"):
        bname = e.dxf.name
        block_counts[bname] += 1
        block_layers[bname].append(getattr(e.dxf, "layer", "0"))

    for bname, qty in block_counts.items():
        text = bname + " " + " ".join(block_layers[bname])
        eq = detect_equipment(text)
        if eq:
            result.equipment.append(Equipment(
                name=eq, type=bname,
                size_or_power="",
                quantity=qty,
                note="DXF blokk-hivatkozás",
            ))
            continue
        valve = detect_valve(text)
        if valve:
            result.valves.append(Valve(
                name=valve, type=bname,
                size_dn=parse_dn(text) or "",
                quantity=qty,
                note="DXF blokk-hivatkozás",
            ))
            continue
        # idomokat is blokk-névből próbálunk ki
        ftype = _detect_fitting(text)
        if ftype:
            result.fittings.append(Fitting(
                type=ftype, size_dn=parse_dn(text) or "",
                quantity=qty, note="DXF blokk-hivatkozás",
            ))

    # --- ha nincs idom adat, heurisztika a polyvonalak töréspontjaiból ---
    if not result.fittings:
        result.fittings.extend(_estimate_fittings_from_polylines(msp, layer_meta))

    # --- rendszerek listája ---
    sys_set = set()
    for p in result.pipes:
        if p.system and p.system != "Egyéb":
            sys_set.add(p.system)
    result.project.detected_systems = sorted(sys_set)

    result.log.append(
        f"DXF feldolgozva: {len(result.pipes)} csőszakasz, "
        f"{len(result.fittings)} idom, {len(result.equipment)} berendezés, "
        f"{len(result.valves)} szerelvény."
    )
    return result


# ---------------------------------------------------------------------------
# Segédfüggvények
# ---------------------------------------------------------------------------
def _line_length(a, b) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def _polyline_length(points: List[Tuple[float, float]], closed: bool = False) -> float:
    if len(points) < 2:
        return 0.0
    s = 0.0
    for i in range(1, len(points)):
        s += math.hypot(points[i][0] - points[i - 1][0],
                        points[i][1] - points[i - 1][1])
    if closed:
        s += math.hypot(points[0][0] - points[-1][0],
                        points[0][1] - points[-1][1])
    return s


def _unit_factor(doc) -> float:
    """DXF egység (INSUNITS) -> méter szorzó."""
    try:
        u = doc.header.get("$INSUNITS", 0)
    except Exception:
        u = 0
    mapping = {
        0: 0.001,   # ismeretlen -> mm-nek vesszük (legtipikusabb gépészeti)
        1: 0.0254,  # inch
        2: 0.3048,  # ft
        4: 0.001,   # mm
        5: 0.01,    # cm
        6: 1.0,     # m
    }
    return mapping.get(u, 0.001)


def _detect_scale_from_doc(doc, msp) -> Optional[str]:
    # 1) szöveges entitásokból
    for e in msp.query("TEXT MTEXT"):
        try:
            txt = e.dxf.text if e.dxftype() == "TEXT" else e.text
        except Exception:
            continue
        sc = parse_scale(txt)
        if sc:
            return sc
    return None


def _detect_fitting(text: str) -> Optional[str]:
    t = (text or "").lower()
    if "konyok" in t or "könyök" in t or "elbow" in t:
        if "45" in t:
            return "Könyök 45°"
        return "Könyök 90°"
    if "t-idom" in t or "tee" in t or "teeidom" in t:
        return "T-idom"
    if "szukito" in t or "szűkítő" in t or "reducer" in t:
        return "Szűkítő"
    if "bovito" in t or "bővítő" in t:
        return "Bővítő"
    if "karmantyu" in t or "karmantyú" in t or "coupling" in t:
        return "Karmantyú"
    return None


def _estimate_fittings_from_polylines(msp, layer_meta) -> List[Fitting]:
    """Polyvonal csúcspontok -> 90°/45° könyökök becslése."""
    out: List[Fitting] = []
    counter = defaultdict(int)  # (dn, "90°") -> db
    for e in msp.query("LWPOLYLINE POLYLINE"):
        try:
            if e.dxftype() == "LWPOLYLINE":
                pts = [(p[0], p[1]) for p in e.get_points()]
            else:
                pts = [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
        except Exception:
            continue
        if len(pts) < 3:
            continue
        layer_name = getattr(e.dxf, "layer", "0")
        _, _, dn = layer_meta.get(layer_name, (None, None, None))
        for i in range(1, len(pts) - 1):
            a, b, c = pts[i - 1], pts[i], pts[i + 1]
            angle = _angle_deg(a, b, c)
            if 80 <= angle <= 100:
                counter[(dn or "", "Könyök 90°")] += 1
            elif 35 <= angle <= 55:
                counter[(dn or "", "Könyök 45°")] += 1
    for (dn, kind), qty in counter.items():
        out.append(Fitting(type=kind, size_dn=dn, quantity=qty,
                            note="Becsült (DXF töréspontok)"))
    return out


def _angle_deg(a, b, c) -> float:
    v1 = (a[0] - b[0], a[1] - b[1])
    v2 = (c[0] - b[0], c[1] - b[1])
    n1 = math.hypot(*v1) or 1e-9
    n2 = math.hypot(*v2) or 1e-9
    cosang = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))
    # belső szög (180° = egyenes)
    return abs(180 - math.degrees(math.acos(cosang)))
