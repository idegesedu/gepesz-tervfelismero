"""Excel export – 5 munkalap, formázott, szűrőkkel és összesítő képletekkel."""
from __future__ import annotations

from typing import List

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from gepesz_app.models import ExtractionResult


HEADER_FONT = Font(bold=True, color="FFFFFF", size=11)
HEADER_FILL = PatternFill("solid", fgColor="305496")
THIN  = Side(border_style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
TOTAL_FONT = Font(bold=True)
TOTAL_FILL = PatternFill("solid", fgColor="D9E1F2")


def export_excel(result: ExtractionResult, path: str) -> None:
    wb = Workbook()
    wb.remove(wb.active)

    _sheet_pipes(wb, result)
    _sheet_fittings(wb, result)
    _sheet_equipment(wb, result)
    _sheet_valves(wb, result)
    _sheet_summary(wb, result)

    wb.save(path)


# ---------------------------------------------------------------------------
def _write_header(ws, headers: List[str]) -> None:
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=1, column=col, value=h)
        c.font = HEADER_FONT
        c.fill = HEADER_FILL
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = BORDER
    ws.row_dimensions[1].height = 22


def _write_rows(ws, rows: List[List]) -> None:
    for r_idx, row in enumerate(rows, 2):
        for c_idx, val in enumerate(row, 1):
            c = ws.cell(row=r_idx, column=c_idx, value=val)
            c.border = BORDER
            c.alignment = Alignment(vertical="center", wrap_text=True)


def _autosize(ws, headers: List[str]) -> None:
    for col_idx, h in enumerate(headers, 1):
        letter = get_column_letter(col_idx)
        max_len = len(str(h))
        for row in ws.iter_rows(min_col=col_idx, max_col=col_idx, min_row=2,
                                 max_row=ws.max_row, values_only=True):
            v = row[0]
            if v is not None:
                max_len = max(max_len, min(60, len(str(v))))
        ws.column_dimensions[letter].width = max_len + 2


def _enable_filter(ws, headers: List[str], data_rows: int) -> None:
    if data_rows <= 0:
        return
    last_col = get_column_letter(len(headers))
    ws.auto_filter.ref = f"A1:{last_col}{data_rows + 1}"
    ws.freeze_panes = "A2"


# ---------------------------------------------------------------------------
def _sheet_pipes(wb, result: ExtractionResult) -> None:
    ws = wb.create_sheet("Csővezetékek")
    headers = ["Rendszer", "Anyag", "Méret (DN)", "Szakasz megnevezés",
               "Hossz (m)", "Megjegyzés"]
    _write_header(ws, headers)
    rows = [p.to_row() for p in result.pipes]
    _write_rows(ws, rows)

    # Összesítő sor
    if rows:
        total_row = len(rows) + 2
        ws.cell(row=total_row, column=4, value="Összesen:").font = TOTAL_FONT
        ws.cell(row=total_row, column=4).fill = TOTAL_FILL
        cell = ws.cell(row=total_row, column=5,
                       value=f"=SUM(E2:E{total_row - 1})")
        cell.font = TOTAL_FONT
        cell.fill = TOTAL_FILL
        cell.number_format = "0.00"

    _enable_filter(ws, headers, len(rows))
    _autosize(ws, headers)


def _sheet_fittings(wb, result: ExtractionResult) -> None:
    ws = wb.create_sheet("Idomok")
    headers = ["Rendszer", "Anyag", "Típus", "Méret (DN)",
               "Szög/Méretváltás", "Darabszám", "Megjegyzés"]
    _write_header(ws, headers)
    rows = [f.to_row() for f in result.fittings]
    _write_rows(ws, rows)

    if rows:
        total_row = len(rows) + 2
        ws.cell(row=total_row, column=5, value="Összesen:").font = TOTAL_FONT
        ws.cell(row=total_row, column=5).fill = TOTAL_FILL
        c = ws.cell(row=total_row, column=6, value=f"=SUM(F2:F{total_row - 1})")
        c.font = TOTAL_FONT
        c.fill = TOTAL_FILL

    _enable_filter(ws, headers, len(rows))
    _autosize(ws, headers)


def _sheet_equipment(wb, result: ExtractionResult) -> None:
    ws = wb.create_sheet("Berendezések")
    headers = ["Megnevezés", "Típus", "Méret/Teljesítmény", "Darabszám", "Megjegyzés"]
    _write_header(ws, headers)
    rows = [e.to_row() for e in result.equipment]
    _write_rows(ws, rows)

    if rows:
        total_row = len(rows) + 2
        ws.cell(row=total_row, column=3, value="Összesen:").font = TOTAL_FONT
        ws.cell(row=total_row, column=3).fill = TOTAL_FILL
        c = ws.cell(row=total_row, column=4, value=f"=SUM(D2:D{total_row - 1})")
        c.font = TOTAL_FONT
        c.fill = TOTAL_FILL

    _enable_filter(ws, headers, len(rows))
    _autosize(ws, headers)


def _sheet_valves(wb, result: ExtractionResult) -> None:
    ws = wb.create_sheet("Szerelvények")
    headers = ["Megnevezés", "Típus", "Méret (DN)", "Darabszám", "Megjegyzés"]
    _write_header(ws, headers)
    rows = [v.to_row() for v in result.valves]
    _write_rows(ws, rows)

    if rows:
        total_row = len(rows) + 2
        ws.cell(row=total_row, column=3, value="Összesen:").font = TOTAL_FONT
        ws.cell(row=total_row, column=3).fill = TOTAL_FILL
        c = ws.cell(row=total_row, column=4, value=f"=SUM(D2:D{total_row - 1})")
        c.font = TOTAL_FONT
        c.fill = TOTAL_FILL

    _enable_filter(ws, headers, len(rows))
    _autosize(ws, headers)


def _sheet_summary(wb, result: ExtractionResult) -> None:
    ws = wb.create_sheet("Összesítő")
    row = 1

    def title(text: str) -> None:
        nonlocal row
        c = ws.cell(row=row, column=1, value=text)
        c.font = Font(bold=True, size=13, color="305496")
        row += 1

    def header(cols: List[str]) -> None:
        nonlocal row
        for i, h in enumerate(cols, 1):
            c = ws.cell(row=row, column=i, value=h)
            c.font = HEADER_FONT
            c.fill = HEADER_FILL
            c.alignment = Alignment(horizontal="center")
            c.border = BORDER
        row += 1

    def data(rows_data: List[List]) -> None:
        nonlocal row
        for r in rows_data:
            for i, v in enumerate(r, 1):
                c = ws.cell(row=row, column=i, value=v)
                c.border = BORDER
            row += 1

    # 1) Csövek anyag+méret szerint
    title("Csővezetékek összesítése (anyag + méret)")
    header(["Anyag | Méret", "Összhossz (m)"])
    pipes_sum = result.pipes_summary()
    data([[k, round(v, 2)] for k, v in sorted(pipes_sum.items())])
    if pipes_sum:
        c = ws.cell(row=row, column=1, value="Mindösszesen")
        c.font = TOTAL_FONT; c.fill = TOTAL_FILL
        c2 = ws.cell(row=row, column=2, value=round(sum(pipes_sum.values()), 2))
        c2.font = TOTAL_FONT; c2.fill = TOTAL_FILL
        row += 1
    row += 1

    # 2) Idomok típus+méret szerint
    title("Idomok összesítése (típus + méret)")
    header(["Típus | Méret", "Darabszám"])
    fittings_sum = result.fittings_summary()
    data([[k, v] for k, v in sorted(fittings_sum.items())])
    if fittings_sum:
        c = ws.cell(row=row, column=1, value="Mindösszesen")
        c.font = TOTAL_FONT; c.fill = TOTAL_FILL
        c2 = ws.cell(row=row, column=2, value=sum(fittings_sum.values()))
        c2.font = TOTAL_FONT; c2.fill = TOTAL_FILL
        row += 1
    row += 1

    # 3) Berendezések
    title("Berendezések összesítése")
    header(["Típus", "Darabszám"])
    eq_sum = result.equipment_summary()
    data([[k, v] for k, v in sorted(eq_sum.items())])
    row += 1

    # 4) Szerelvények
    title("Szerelvények összesítése")
    header(["Típus | Méret", "Darabszám"])
    valves_sum = result.valves_summary()
    data([[k, v] for k, v in sorted(valves_sum.items())])
    row += 1

    # 5) Teljes BOM
    title("Teljes anyagjegyzék (BOM)")
    header(["Kategória", "Megnevezés", "Mennyiség", "Egység"])
    bom = []
    for k, v in sorted(pipes_sum.items()):
        bom.append(["Csővezeték", k, round(v, 2), "m"])
    for k, v in sorted(fittings_sum.items()):
        bom.append(["Idom", k, v, "db"])
    for k, v in sorted(eq_sum.items()):
        bom.append(["Berendezés", k, v, "db"])
    for k, v in sorted(valves_sum.items()):
        bom.append(["Szerelvény", k, v, "db"])
    data(bom)

    # oszlopszélességek
    for col_idx in range(1, 5):
        ws.column_dimensions[get_column_letter(col_idx)].width = 35 if col_idx <= 2 else 16
