"""Adatmodellek a felismert épületgépészeti elemekhez."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict, Any


# ---------------------------------------------------------------------------
# Rendszertípusok (magyar megnevezések)
# ---------------------------------------------------------------------------
SYSTEM_TYPES = [
    "Fűtés",
    "HMV",      # használati melegvíz
    "HHV",      # hidegvíz
    "Csatorna",
    "Gáz",
    "Hűtés",
    "Szellőzés",
    "Egyéb",
]

PIPE_MATERIALS = [
    "Réz",
    "PPR",
    "PEX",
    "Acél",
    "Többrétegű",
    "PE",
    "PVC",
    "Horganyzott acél",
    "Öntöttvas",
    "Ismeretlen",
]

FITTING_TYPES = [
    "Könyök 45°",
    "Könyök 90°",
    "T-idom",
    "Leágazás",
    "Szűkítő",
    "Bővítő",
    "Karmantyú",
    "Csatlakozó",
    "Hollander",
    "Záródugó",
]


# ---------------------------------------------------------------------------
# Adatosztályok
# ---------------------------------------------------------------------------
@dataclass
class Pipe:
    """Csővezeték szakasz."""
    system: str = "Egyéb"
    material: str = "Ismeretlen"
    size_dn: str = ""              # pl. "DN20"
    section_name: str = ""         # pl. "Pinceszint K01-K02"
    length_m: float = 0.0
    note: str = ""

    def to_row(self) -> List[Any]:
        return [self.system, self.material, self.size_dn, self.section_name,
                round(self.length_m, 2), self.note]


@dataclass
class Fitting:
    """Idom (könyök, T-idom, szűkítő, stb.)."""
    system: str = "Egyéb"
    material: str = "Ismeretlen"
    type: str = ""                 # FITTING_TYPES egyike
    size_dn: str = ""              # fő méret
    angle_or_change: str = ""      # pl. "90°" vagy "DN25/DN20"
    quantity: int = 1
    note: str = ""

    def to_row(self) -> List[Any]:
        return [self.system, self.material, self.type, self.size_dn,
                self.angle_or_change, self.quantity, self.note]


@dataclass
class Equipment:
    """Berendezés (radiátor, kazán, szivattyú, stb.)."""
    name: str = ""
    type: str = ""
    size_or_power: str = ""
    quantity: int = 1
    note: str = ""

    def to_row(self) -> List[Any]:
        return [self.name, self.type, self.size_or_power, self.quantity, self.note]


@dataclass
class Valve:
    """Szerelvény (szelep, csap, szűrő, légtelenítő, stb.)."""
    name: str = ""
    type: str = ""
    size_dn: str = ""
    quantity: int = 1
    note: str = ""

    def to_row(self) -> List[Any]:
        return [self.name, self.type, self.size_dn, self.quantity, self.note]


@dataclass
class ProjectInfo:
    """Projekt metaadatai (Word borítóhoz)."""
    project_name: str = "Megnevezés nélküli projekt"
    drawing_number: str = ""
    date: str = ""
    scale: str = ""                # pl. "1:50"
    detected_systems: List[str] = field(default_factory=list)
    source_file: str = ""
    notes: str = ""


@dataclass
class ExtractionResult:
    """A teljes feldolgozás eredménye."""
    project: ProjectInfo = field(default_factory=ProjectInfo)
    pipes: List[Pipe] = field(default_factory=list)
    fittings: List[Fitting] = field(default_factory=list)
    equipment: List[Equipment] = field(default_factory=list)
    valves: List[Valve] = field(default_factory=list)
    log: List[str] = field(default_factory=list)

    # --- statisztika ---
    def pipes_summary(self) -> Dict[str, float]:
        """{('Réz','DN15'): hossz} aggregáció."""
        agg: Dict[str, float] = {}
        for p in self.pipes:
            key = f"{p.material} | {p.size_dn or '-'}"
            agg[key] = agg.get(key, 0.0) + p.length_m
        return agg

    def fittings_summary(self) -> Dict[str, int]:
        agg: Dict[str, int] = {}
        for f_ in self.fittings:
            key = f"{f_.type} | {f_.size_dn or '-'}"
            agg[key] = agg.get(key, 0) + f_.quantity
        return agg

    def equipment_summary(self) -> Dict[str, int]:
        agg: Dict[str, int] = {}
        for e in self.equipment:
            key = e.type or e.name
            agg[key] = agg.get(key, 0) + e.quantity
        return agg

    def valves_summary(self) -> Dict[str, int]:
        agg: Dict[str, int] = {}
        for v in self.valves:
            key = f"{v.type or v.name} | {v.size_dn or '-'}"
            agg[key] = agg.get(key, 0) + v.quantity
        return agg

    def to_dict(self) -> Dict[str, Any]:
        return {
            "project": asdict(self.project),
            "pipes": [asdict(p) for p in self.pipes],
            "fittings": [asdict(f) for f in self.fittings],
            "equipment": [asdict(e) for e in self.equipment],
            "valves": [asdict(v) for v in self.valves],
        }
