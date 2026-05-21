# Épületgépészeti Tervfelismerő és Anyagkigyűjtő

Python desktop alkalmazás (PySide6) gépészeti tervek (DXF / PDF / kép)
automatikus feldolgozására – csővezetékek, idomok, berendezések és
szerelvények kigyűjtésével, **formázott Excel** és **professzionális Word**
riport-exportálással.

## Telepítés

```bash
python -m pip install -r requirements.txt
```

Opcionális, raszteres / szkennelt tervek OCR-feldolgozásához:

* **Tesseract OCR** (Windows: <https://github.com/UB-Mannheim/tesseract/wiki>).
  A `hun` és `eng` nyelvi csomagokat is válaszd ki a telepítőben.
* Ha a tesseract nincs a PATH-on, állítsd be a `TESSERACT_CMD` környezeti
  változót a `tesseract.exe` teljes elérési útjára.
* DWG-fájlokat előbb konvertálj DXF-re (ODA File Converter).

## Indítás

```bash
python main.py
```

A megjelenő ablakban:

1. **Terv betöltése…** – válassz egy `.dxf` / `.pdf` / `.png` / `.jpg` fájlt.
2. A felismert tételek azonnal megjelennek a fülekben
   (Csővezetékek, Idomok, Berendezések, Szerelvények, Összesítő-BOM),
   szűrhető és rendezhető táblázatokban.
3. **Export Excel (XLSX)** vagy **Export Word (DOCX)** gombbal mented a
   riportot.

## Fejlesztési fázisok

| Fázis | Tartalom | Állapot |
|-------|----------|--------|
| 1 | DXF strukturált feldolgozás (ezdxf) | ✅ |
| 2 | Vektoros PDF feldolgozás (PyMuPDF) | ✅ |
| 3 | Raszteres kép / szkennelt PDF (OpenCV + Tesseract OCR) | ✅ alap |

A 3. fázis a vonalfelismerésen (Hough) és OCR-en alapul; szimbólum-szintű
felismeréshez (YOLOv8) tanított modell szükséges – a `image_processor.py`
modul könnyen bővíthető.

## Projektstruktúra

```
gepesz_app/
  app.py                   – PySide6 GUI (magyar nyelvű)
  models.py                – adatosztályok (Pipe, Fitting, ...)
  recognition/
    heuristics.py          – rendszer/anyag/DN/skála felismerés
    dxf_processor.py       – DXF (ezdxf)
    pdf_processor.py       – PDF (PyMuPDF)
    image_processor.py     – kép (OpenCV + pytesseract)
    processor.py           – egységes belépő (kiterjesztés szerint)
  export/
    excel_export.py        – 5 munkalap, formázott, képletes XLSX
    word_export.py         – borító, TOC, szakaszok, lábléc DOCX
main.py                    – indító
smoke_test.py              – minta DXF generálása + teljes pipeline
```

## Smoke teszt

```bash
python smoke_test.py
```

A futtatás generál egy mintaalaprajzot (`_sample.dxf`), feldolgozza, majd
`_sample.xlsx` és `_sample.docx` fájlokat ír ki.

## Figyelmeztetés

A gépi felismerés eredménye **mindig ellenőrzendő**! A generált Word
dokumentum láblécében is megjelenik ez a figyelmeztetés.
