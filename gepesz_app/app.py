"""PySide6 alapú GUI – magyar nyelvű, fülekkel, szűrhető táblázatokkal."""
from __future__ import annotations

import os
import traceback
from datetime import datetime
from typing import List, Optional

from PySide6.QtCore import Qt, QSortFilterProxyModel, QThread, Signal, QAbstractTableModel, QModelIndex
from PySide6.QtGui import QAction, QIcon, QFont
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QFileDialog, QTableView, QTabWidget, QLineEdit, QLabel, QMessageBox,
    QPlainTextEdit, QStatusBar, QToolBar, QFormLayout, QSplitter, QHeaderView,
)

from gepesz_app.models import (
    ExtractionResult, Pipe, Fitting, Equipment, Valve, ProjectInfo,
)
from gepesz_app.recognition.processor import process_file
from gepesz_app.export.excel_export import export_excel
from gepesz_app.export.word_export import export_word


# ---------------------------------------------------------------------------
# Általános táblamodell
# ---------------------------------------------------------------------------
class ListTableModel(QAbstractTableModel):
    def __init__(self, headers: List[str], rows: List[List], parent=None):
        super().__init__(parent)
        self._headers = headers
        self._rows = rows

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self._headers)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role in (Qt.DisplayRole, Qt.EditRole):
            try:
                return self._rows[index.row()][index.column()]
            except IndexError:
                return None
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return self._headers[section]
        return section + 1

    def setRows(self, rows: List[List]) -> None:
        self.beginResetModel()
        self._rows = rows
        self.endResetModel()


# ---------------------------------------------------------------------------
# Háttér-feldolgozó szál
# ---------------------------------------------------------------------------
class ProcessThread(QThread):
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, path: str, project_name: str):
        super().__init__()
        self.path = path
        self.project_name = project_name

    def run(self):
        try:
            result = process_file(self.path, self.project_name)
            self.finished_ok.emit(result)
        except Exception:
            self.failed.emit(traceback.format_exc())


# ---------------------------------------------------------------------------
# Táblázat-fül (szűrővel)
# ---------------------------------------------------------------------------
class FilteredTableTab(QWidget):
    def __init__(self, headers: List[str], parent=None):
        super().__init__(parent)
        self.headers = headers

        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(QLabel("Keresés / szűrés:"))
        self.search = QLineEdit()
        self.search.setPlaceholderText("Írj be szöveget a szűréshez...")
        top.addWidget(self.search)
        layout.addLayout(top)

        self.model = ListTableModel(headers, [])
        self.proxy = QSortFilterProxyModel()
        self.proxy.setSourceModel(self.model)
        self.proxy.setFilterKeyColumn(-1)
        self.proxy.setFilterCaseSensitivity(Qt.CaseInsensitive)

        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        self.view.setAlternatingRowColors(True)
        self.view.horizontalHeader().setStretchLastSection(True)
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.view.setSelectionBehavior(QTableView.SelectRows)
        layout.addWidget(self.view)

        self.search.textChanged.connect(self.proxy.setFilterFixedString)

    def set_rows(self, rows: List[List]) -> None:
        self.model.setRows(rows)
        self.view.resizeColumnsToContents()


# ---------------------------------------------------------------------------
# Főablak
# ---------------------------------------------------------------------------
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Épületgépészeti Tervfelismerő és Anyagkigyűjtő")
        self.resize(1280, 800)

        self.result: Optional[ExtractionResult] = None
        self._thread: Optional[ProcessThread] = None

        self._build_toolbar()
        self._build_central()
        self._build_statusbar()

    # ----- UI felépítés -----
    def _build_toolbar(self):
        tb = QToolBar("Eszköztár")
        tb.setMovable(False)
        self.addToolBar(tb)

        act_open = QAction("Terv betöltése…", self)
        act_open.triggered.connect(self.on_open)
        tb.addAction(act_open)

        tb.addSeparator()

        self.act_xlsx = QAction("Export Excel (XLSX)", self)
        self.act_xlsx.triggered.connect(self.on_export_excel)
        self.act_xlsx.setEnabled(False)
        tb.addAction(self.act_xlsx)

        self.act_docx = QAction("Export Word (DOCX)", self)
        self.act_docx.triggered.connect(self.on_export_word)
        self.act_docx.setEnabled(False)
        tb.addAction(self.act_docx)

        tb.addSeparator()
        act_about = QAction("Névjegy", self)
        act_about.triggered.connect(self.on_about)
        tb.addAction(act_about)

    def _build_central(self):
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)

        # projekt mező + betöltés
        form_box = QWidget()
        form = QFormLayout(form_box)
        self.project_name_edit = QLineEdit()
        self.project_name_edit.setPlaceholderText("pl. „Mintaprojekt – fűtési alaprajz”")
        self.drawing_no_edit = QLineEdit()
        self.drawing_no_edit.setPlaceholderText("opcionális tervszám")
        self.source_label = QLabel("(nincs fájl betöltve)")
        self.source_label.setStyleSheet("color: gray;")
        form.addRow("Projekt megnevezés:", self.project_name_edit)
        form.addRow("Tervszám:", self.drawing_no_edit)
        form.addRow("Forrásfájl:", self.source_label)
        outer.addWidget(form_box)

        # splitter – fent fülek, lent log
        splitter = QSplitter(Qt.Vertical)
        outer.addWidget(splitter, 1)

        self.tabs = QTabWidget()
        self.tab_pipes = FilteredTableTab(
            ["Rendszer", "Anyag", "Méret (DN)", "Szakasz", "Hossz (m)", "Megjegyzés"])
        self.tab_fittings = FilteredTableTab(
            ["Rendszer", "Anyag", "Típus", "Méret (DN)", "Szög/Változás", "Darab", "Megjegyzés"])
        self.tab_equipment = FilteredTableTab(
            ["Megnevezés", "Típus", "Méret/Telj.", "Darab", "Megjegyzés"])
        self.tab_valves = FilteredTableTab(
            ["Megnevezés", "Típus", "Méret (DN)", "Darab", "Megjegyzés"])
        self.tab_summary = FilteredTableTab(
            ["Kategória", "Megnevezés", "Mennyiség", "Egység"])

        self.tabs.addTab(self.tab_pipes, "Csővezetékek")
        self.tabs.addTab(self.tab_fittings, "Idomok")
        self.tabs.addTab(self.tab_equipment, "Berendezések")
        self.tabs.addTab(self.tab_valves, "Szerelvények")
        self.tabs.addTab(self.tab_summary, "Összesítő (BOM)")
        splitter.addWidget(self.tabs)

        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(2000)
        self.log_view.setPlaceholderText("Feldolgozási napló / üzenetek…")
        splitter.addWidget(self.log_view)
        splitter.setSizes([600, 180])

    def _build_statusbar(self):
        sb = QStatusBar()
        self.setStatusBar(sb)
        sb.showMessage("Készen áll. Tölts be egy DXF / PDF / PNG / JPG tervet.")

    # ----- események -----
    def on_open(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Gépészeti terv kiválasztása", "",
            "Támogatott tervek (*.dxf *.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff);;"
            "DXF (*.dxf);;PDF (*.pdf);;Kép (*.png *.jpg *.jpeg *.bmp *.tif *.tiff);;"
            "Minden fájl (*.*)"
        )
        if not path:
            return
        self.source_label.setText(path)
        self.source_label.setStyleSheet("color: black;")
        self.statusBar().showMessage(f"Feldolgozás: {os.path.basename(path)} …")
        self.log(f">>> Feldolgozás indítása: {path}")

        # gombok letiltása amíg fut
        self.act_xlsx.setEnabled(False)
        self.act_docx.setEnabled(False)

        self._thread = ProcessThread(path, self.project_name_edit.text().strip())
        self._thread.finished_ok.connect(self._on_processing_done)
        self._thread.failed.connect(self._on_processing_failed)
        self._thread.start()

    def _on_processing_done(self, result: ExtractionResult):
        self.result = result
        # tervszám / projektnév felülírás, ha megadtak
        if self.drawing_no_edit.text().strip():
            self.result.project.drawing_number = self.drawing_no_edit.text().strip()
        if self.project_name_edit.text().strip():
            self.result.project.project_name = self.project_name_edit.text().strip()
        if not self.result.project.date:
            self.result.project.date = datetime.now().strftime("%Y-%m-%d")

        for msg in result.log:
            self.log(msg)
        self._refresh_tables()
        self.act_xlsx.setEnabled(True)
        self.act_docx.setEnabled(True)
        self.statusBar().showMessage(
            f"Kész. {len(result.pipes)} csőszakasz, {sum(f.quantity for f in result.fittings)} idom, "
            f"{sum(e.quantity for e in result.equipment)} berendezés, "
            f"{sum(v.quantity for v in result.valves)} szerelvény."
        )

    def _on_processing_failed(self, tb_text: str):
        self.log("HIBA a feldolgozás közben:")
        self.log(tb_text)
        self.statusBar().showMessage("Hiba történt – lásd a naplót.")
        QMessageBox.critical(self, "Feldolgozási hiba",
                             "A feldolgozás meghiúsult. Részletek a naplóban.")

    def _refresh_tables(self):
        r = self.result
        if not r:
            return
        self.tab_pipes.set_rows([p.to_row() for p in r.pipes])
        self.tab_fittings.set_rows([f.to_row() for f in r.fittings])
        self.tab_equipment.set_rows([e.to_row() for e in r.equipment])
        self.tab_valves.set_rows([v.to_row() for v in r.valves])

        bom: List[List] = []
        for k, v in sorted(r.pipes_summary().items()):
            bom.append(["Csővezeték", k, round(v, 2), "m"])
        for k, v in sorted(r.fittings_summary().items()):
            bom.append(["Idom", k, v, "db"])
        for k, v in sorted(r.equipment_summary().items()):
            bom.append(["Berendezés", k, v, "db"])
        for k, v in sorted(r.valves_summary().items()):
            bom.append(["Szerelvény", k, v, "db"])
        self.tab_summary.set_rows(bom)

    def on_export_excel(self):
        if not self.result:
            return
        default = (self.result.project.project_name or "anyagkigyujtes") + ".xlsx"
        path, _ = QFileDialog.getSaveFileName(self, "Excel mentése", default,
                                              "Excel (*.xlsx)")
        if not path:
            return
        try:
            export_excel(self.result, path)
            self.log(f"Excel exportálva: {path}")
            QMessageBox.information(self, "Kész", f"Excel fájl mentve:\n{path}")
        except Exception as e:
            QMessageBox.critical(self, "Hiba", f"Excel export hiba:\n{e}")
            self.log(f"Excel export hiba: {e}")

    def on_export_word(self):
        if not self.result:
            return
        default = (self.result.project.project_name or "anyagkigyujtes") + ".docx"
        path, _ = QFileDialog.getSaveFileName(self, "Word mentése", default,
                                              "Word (*.docx)")
        if not path:
            return
        try:
            export_word(self.result, path)
            self.log(f"Word exportálva: {path}")
            QMessageBox.information(self, "Kész", f"Word fájl mentve:\n{path}")
        except Exception as e:
            QMessageBox.critical(self, "Hiba", f"Word export hiba:\n{e}")
            self.log(f"Word export hiba: {e}")

    def on_about(self):
        QMessageBox.about(
            self, "Névjegy",
            "<h3>Épületgépészeti Tervfelismerő és Anyagkigyűjtő</h3>"
            "<p>Verzió: 0.1.0</p>"
            "<p>DXF / PDF / kép alapú gépészeti tervek automatikus "
            "feldolgozása, Excel és Word kimenettel.</p>"
            "<p><b>Figyelem:</b> a gépi felismerés ellenőrzést igényel!</p>"
        )

    # ----- segéd -----
    def log(self, msg: str) -> None:
        self.log_view.appendPlainText(msg)


def run() -> None:
    import sys
    app = QApplication(sys.argv)
    app.setApplicationName("Gépész")
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())
