"""Heurisztikák szöveges tervjelölések értelmezésére.

A magyar/EU gépészeti gyakorlatban használt rétegnevek, kulcsszavak alapján
besorolja a felismert elemeket rendszerbe, anyagba, méretbe.
"""
from __future__ import annotations

import re
from typing import Optional, Tuple


# Rendszer-felismerő kulcsszavak (réteg- vagy szövegrészletekre)
SYSTEM_KEYWORDS = {
    "Fűtés":    ["futes", "fűtés", "futo", "heat", "heating", "rad", "ftg", "fut"],
    "HMV":      ["hmv", "melegviz", "melegvíz", "dhw", "hot water"],
    "HHV":      ["hhv", "hidegviz", "hidegvíz", "cwd", "cold water", "cw"],
    "Csatorna": ["szennyviz", "szennyvíz", "csatorna", "sewer", "waste", "kanal", "soil"],
    "Gáz":      ["gaz", "gáz", "gas"],
    "Hűtés":    ["hutes", "hűtés", "cool", "chilled", "chw"],
    "Szellőzés": ["szell", "vent", "supply", "extract", "exhaust", "hvac", "ahu"],
}

MATERIAL_KEYWORDS = {
    "Réz":               ["cu", "rez", "réz", "copper"],
    "PPR":               ["ppr"],
    "PEX":               ["pex", "pe-x"],
    "Acél":              ["acel", "acél", "steel", "st37", "s235"],
    "Horganyzott acél":  ["horg", "galv", "zn"],
    "Többrétegű":        ["tobbreteg", "többrétegű", "pex/al", "alupex", "multilayer", "pex-al-pex"],
    "PE":                ["pe ", "pe-", "pe80", "pe100", "hdpe", "mdpe"],
    "PVC":               ["pvc", "u-pvc", "upvc", "cpvc"],
    "Öntöttvas":         ["onv", "öntöttvas", "cast iron"],
}

EQUIPMENT_KEYWORDS = {
    "Radiátor":   ["rad", "radiátor", "radiator", "lapradi"],
    "Kazán":      ["kazan", "kazán", "boiler", "kondenzacios"],
    "Szivattyú":  ["szivattyu", "szivattyú", "pump"],
    "Fan-coil":   ["fan-coil", "fancoil", "fc"],
    "Bojler":     ["bojler", "tank", "tarolo", "tároló"],
    "Hőcserélő":  ["hocserelo", "hőcserélő", "heat exchanger", "hx"],
    "Légkezelő":  ["légkezelő", "ahu", "légkezelo"],
    "Padlófűtés osztó": ["oszto", "osztó", "manifold"],
    "Tágulási tartály": ["tagulasi", "tágulási", "expansion"],
}

VALVE_KEYWORDS = {
    "Golyóscsap":      ["golyos", "golyóscsap", "ball valve", "bv"],
    "Zárószelep":      ["zarószelep", "zárószelep", "shut-off", "gate"],
    "Visszacsapó":     ["visszacsapo", "visszacsapó", "check"],
    "Légtelenítő":     ["legtelenito", "légtelenítő", "vent"],
    "Szűrő":           ["szuro", "szűrő", "strainer", "filter"],
    "Termosztatikus":  ["term", "trv", "termosztat"],
    "Szabályozó":      ["szabalyozo", "szabályozó", "balancing"],
    "Biztonsági szelep": ["bizt", "safety", "relief"],
    "Nyomáscsökkentő": ["nyomas", "nyomáscsökkentő", "prv"],
}

# Tipikus DN méretek
KNOWN_DN = [10, 15, 20, 25, 32, 40, 50, 65, 80, 100, 125, 150, 200, 250, 300]

_DN_RE        = re.compile(r"(?:^|[^A-Za-z])DN[\s_-]?(\d{2,3})(?![0-9])", re.IGNORECASE)
_INCH_RE      = re.compile(r'(\d+(?:[./]\d+)?)\s*["”]')
_DIAMETER_RE  = re.compile(r"(?:Ø|D|d|fi|Fi)\s?(\d{1,3})(?:\s?[x×]\s?\d+(?:[.,]\d+)?)?")
_PIPE_DIM_RE  = re.compile(r"\b(\d{2,3})\s?[x×]\s?\d+(?:[.,]\d+)?\b")  # pl. 20x2.0


def _norm(s: str) -> str:
    return (s or "").lower().strip()


def detect_system(text: str) -> Optional[str]:
    t = _norm(text)
    for sys_name, keys in SYSTEM_KEYWORDS.items():
        for k in keys:
            if k in t:
                return sys_name
    return None


def detect_material(text: str) -> Optional[str]:
    t = _norm(text)
    for mat, keys in MATERIAL_KEYWORDS.items():
        for k in keys:
            if k in t:
                return mat
    return None


def detect_equipment(text: str) -> Optional[str]:
    t = _norm(text)
    for name, keys in EQUIPMENT_KEYWORDS.items():
        for k in keys:
            if k in t:
                return name
    return None


def detect_valve(text: str) -> Optional[str]:
    t = _norm(text)
    for name, keys in VALVE_KEYWORDS.items():
        for k in keys:
            if k in t:
                return name
    return None


def parse_dn(text: str) -> Optional[str]:
    """DN méret kinyerése szabad szövegből. Visszaadás formátum: 'DN20'."""
    if not text:
        return None

    m = _DN_RE.search(text)
    if m:
        return f"DN{int(m.group(1))}"

    m = _DIAMETER_RE.search(text)
    if m:
        d = int(m.group(1))
        return f"DN{_nearest_dn(d)}"

    m = _PIPE_DIM_RE.search(text)
    if m:
        d = int(m.group(1))
        return f"DN{_nearest_dn(d)}"

    m = _INCH_RE.search(text)
    if m:
        inch_str = m.group(1).replace("/", "/")
        mapping = {"1/4": 8, "3/8": 10, "1/2": 15, "3/4": 20,
                   "1": 25, "1.1/4": 32, "1.1/2": 40, "2": 50}
        if inch_str in mapping:
            return f"DN{mapping[inch_str]}"
    return None


def _nearest_dn(d: int) -> int:
    return min(KNOWN_DN, key=lambda x: abs(x - d))


_SCALE_RE = re.compile(r"\b(?:M\s?=?\s?)?1\s?[:/]\s?(\d{1,4})\b")


def parse_scale(text: str) -> Optional[str]:
    if not text:
        return None
    m = _SCALE_RE.search(text)
    if m:
        return f"1:{int(m.group(1))}"
    return None
