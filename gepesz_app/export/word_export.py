"""Word (DOCX) export – borítóval, tartalomjegyzékkel, táblázatokkal, lábléccel."""
from __future__ import annotations

from datetime import datetime
from typing import List

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsmap
from docx.oxml import OxmlElement

from gepesz_app.models import ExtractionResult


def export_word(result: ExtractionResult, path: str) -> None:
    doc = Document()

    _setup_styles(doc)
    _add_footer(doc)
    _add_cover(doc, result)
    _add_toc(doc)
    _add_general_description(doc, result)
    _add_pipes_section(doc, result)
    _add_fittings_section(doc, result)
    _add_equipment_section(doc, result)
    _add_bom_section(doc, result)

    doc.save(path)


# ---------------------------------------------------------------------------
def _setup_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)

    for h, size in [("Heading 1", 18), ("Heading 2", 14), ("Heading 3", 12)]:
        try:
            s = doc.styles[h]
            s.font.name = "Calibri"
            s.font.size = Pt(size)
            s.font.bold = True
            s.font.color.rgb = RGBColor(0x30, 0x54, 0x96)
        except KeyError:
            pass


def _add_footer(doc: Document) -> None:
    section = doc.sections[0]
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.text = (f"Generálva: {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  "
              f"Gépi kigyűjtés – ellenőrzés szükséges  |  ")
    # oldalszámmező
    run = p.add_run()
    fldChar_begin = OxmlElement("w:fldChar")
    fldChar_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.text = "PAGE"
    fldChar_end = OxmlElement("w:fldChar")
    fldChar_end.set(qn("w:fldCharType"), "end")
    run._r.append(fldChar_begin)
    run._r.append(instr)
    run._r.append(fldChar_end)
    p.add_run(". oldal").font.size = Pt(9)


def _add_cover(doc: Document, result: ExtractionResult) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Épületgépészeti anyagkigyűjtés")
    r.font.size = Pt(28); r.font.bold = True
    r.font.color.rgb = RGBColor(0x30, 0x54, 0x96)

    doc.add_paragraph()
    info = doc.add_paragraph()
    info.alignment = WD_ALIGN_PARAGRAPH.CENTER
    info.add_run("\n").font.size = Pt(14)
    bold = info.add_run(f"{result.project.project_name}\n")
    bold.font.size = Pt(18); bold.bold = True

    if result.project.drawing_number:
        info.add_run(f"Tervszám: {result.project.drawing_number}\n").font.size = Pt(12)
    if result.project.scale:
        info.add_run(f"Méretarány: {result.project.scale}\n").font.size = Pt(12)
    info.add_run(f"Dátum: {result.project.date or datetime.now().strftime('%Y-%m-%d')}\n").font.size = Pt(12)
    if result.project.source_file:
        info.add_run(f"Forrásfájl: {result.project.source_file}\n").font.size = Pt(10)

    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def _add_toc(doc: Document) -> None:
    doc.add_heading("Tartalomjegyzék", level=1)
    p = doc.add_paragraph()
    run = p.add_run()
    fld_begin = OxmlElement("w:fldChar"); fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.text = r'TOC \o "1-3" \h \z \u'
    fld_sep = OxmlElement("w:fldChar"); fld_sep.set(qn("w:fldCharType"), "separate")
    fld_text = OxmlElement("w:t"); fld_text.text = "A tartalomjegyzék frissítéséhez a Word-ben nyomj F9-et."
    fld_end = OxmlElement("w:fldChar"); fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin); run._r.append(instr); run._r.append(fld_sep)
    run._r.append(fld_text); run._r.append(fld_end)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def _add_general_description(doc: Document, result: ExtractionResult) -> None:
    doc.add_heading("1. Általános leírás", level=1)
    p = doc.add_paragraph(
        f"A jelen dokumentum a(z) „{result.project.project_name}” projekt "
        f"épületgépészeti tervének automatikus feldolgozása alapján készült "
        f"anyagkigyűjtést tartalmazza."
    )

    if result.project.detected_systems:
        doc.add_paragraph(
            "A terven felismert rendszerek: " +
            ", ".join(result.project.detected_systems) + "."
        )
    else:
        doc.add_paragraph("A terven konkrét rendszertípus automatikusan nem volt egyértelműen azonosítható.")

    if result.project.scale:
        doc.add_paragraph(f"Alkalmazott méretarány: {result.project.scale}.")

    n_pipes = len(result.pipes)
    n_fittings = sum(f.quantity for f in result.fittings)
    n_eq = sum(e.quantity for e in result.equipment)
    n_val = sum(v.quantity for v in result.valves)
    doc.add_paragraph(
        f"Felismert tételek mennyiségileg: {n_pipes} csőszakasz, "
        f"{n_fittings} idom, {n_eq} berendezés, {n_val} szerelvény."
    )


def _add_pipes_section(doc: Document, result: ExtractionResult) -> None:
    doc.add_heading("2. Csővezetékek", level=1)
    if not result.pipes:
        doc.add_paragraph("A terven csővezeték nem került felismerésre.")
        return

    by_sys = {}
    for p in result.pipes:
        by_sys.setdefault(p.system, []).append(p)

    for sys_name, items in by_sys.items():
        total = sum(p.length_m for p in items)
        doc.add_heading(f"2.{list(by_sys).index(sys_name)+1} {sys_name} rendszer", level=2)
        doc.add_paragraph(
            f"Összes felismert csővezeték hossza: {total:.2f} m, "
            f"{len(items)} szakaszban."
        )

    doc.add_heading("Anyag és méret szerinti bontás", level=2)
    _add_table(doc, ["Anyag | Méret", "Összhossz (m)"],
               [[k, f"{v:.2f}"] for k, v in sorted(result.pipes_summary().items())])

    doc.add_heading("Szakaszonkénti részletezés", level=2)
    _add_table(doc,
               ["Rendszer", "Anyag", "Méret", "Szakasz", "Hossz (m)", "Megj."],
               [[p.system, p.material, p.size_dn, p.section_name,
                 f"{p.length_m:.2f}", p.note] for p in result.pipes])


def _add_fittings_section(doc: Document, result: ExtractionResult) -> None:
    doc.add_heading("3. Idomok és szerelvények", level=1)

    if result.fittings:
        doc.add_paragraph(
            f"Az automatikus felismerés összesen "
            f"{sum(f.quantity for f in result.fittings)} idomot azonosított."
        )
        _add_table(doc, ["Típus | Méret", "Darabszám"],
                   [[k, v] for k, v in sorted(result.fittings_summary().items())])
    else:
        doc.add_paragraph("Idom nem került felismerésre.")

    if result.valves:
        doc.add_heading("Szerelvények", level=2)
        _add_table(doc, ["Megnevezés", "Típus", "Méret", "Darab", "Megj."],
                   [v.to_row() for v in result.valves])


def _add_equipment_section(doc: Document, result: ExtractionResult) -> None:
    doc.add_heading("4. Berendezések", level=1)
    if not result.equipment:
        doc.add_paragraph("Berendezés nem került felismerésre.")
        return
    for e in result.equipment:
        doc.add_paragraph(
            f"• {e.name} ({e.type}) – {e.quantity} db"
            + (f", {e.size_or_power}" if e.size_or_power else "")
        )
    _add_table(doc, ["Megnevezés", "Típus", "Méret/Telj.", "Darab", "Megj."],
               [e.to_row() for e in result.equipment])


def _add_bom_section(doc: Document, result: ExtractionResult) -> None:
    doc.add_heading("5. Összesítő anyagjegyzék (BOM)", level=1)
    rows = []
    for k, v in sorted(result.pipes_summary().items()):
        rows.append(["Csővezeték", k, f"{v:.2f}", "m"])
    for k, v in sorted(result.fittings_summary().items()):
        rows.append(["Idom", k, str(v), "db"])
    for k, v in sorted(result.equipment_summary().items()):
        rows.append(["Berendezés", k, str(v), "db"])
    for k, v in sorted(result.valves_summary().items()):
        rows.append(["Szerelvény", k, str(v), "db"])
    if not rows:
        doc.add_paragraph("Az automatikus feldolgozás nem talált tételt.")
        return
    _add_table(doc, ["Kategória", "Megnevezés", "Mennyiség", "Egység"], rows)


def _add_table(doc: Document, headers: List[str], rows: List[List]) -> None:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = h
        for p in hdr[i].paragraphs:
            for run in p.runs:
                run.bold = True
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = "" if val is None else str(val)
    doc.add_paragraph()
