"""Smoke test: készít egy minta DXF-et, feldolgozza, exportál XLSX/DOCX-be."""
import os, sys, traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ezdxf
from gepesz_app.recognition.processor import process_file
from gepesz_app.export.excel_export import export_excel
from gepesz_app.export.word_export import export_word


def make_sample_dxf(path: str) -> None:
    doc = ezdxf.new(setup=True)
    # mm-ben
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()

    # rétegek: rendszer + anyag + DN a névből kiolvasható
    doc.layers.add(name="FUTES_CU_DN15", color=1)
    doc.layers.add(name="FUTES_CU_DN20", color=3)
    doc.layers.add(name="HMV_PPR_DN20", color=4)
    doc.layers.add(name="CSATORNA_PVC_DN100", color=5)

    # fűtési cső DN15 – 5 m (5000 mm) egyenes
    msp.add_line((0, 0), (5000, 0), dxfattribs={"layer": "FUTES_CU_DN15"})
    # DN20 polyvonal 90°-os töréssel
    msp.add_lwpolyline([(0, 1000), (3000, 1000), (3000, 4000)],
                       dxfattribs={"layer": "FUTES_CU_DN20"})
    # HMV PPR
    msp.add_line((0, 2000), (4000, 2000), dxfattribs={"layer": "HMV_PPR_DN20"})
    # csatorna PVC DN100
    msp.add_line((0, 5000), (8000, 5000), dxfattribs={"layer": "CSATORNA_PVC_DN100"})

    # text – méretarány
    msp.add_text("Léptékek M=1:50", dxfattribs={"layer": "0", "height": 200}).set_placement((0, 6000))

    # berendezés blokk: "RADIATOR_DN15"
    block = doc.blocks.new(name="RADIATOR_600x1200")
    block.add_lwpolyline([(0, 0), (1200, 0), (1200, 600), (0, 600), (0, 0)])
    msp.add_blockref("RADIATOR_600x1200", insert=(6000, 0))
    msp.add_blockref("RADIATOR_600x1200", insert=(6000, 2000))
    msp.add_blockref("RADIATOR_600x1200", insert=(6000, 4000))

    # szerelvény blokk
    block2 = doc.blocks.new(name="GOLYOSCSAP_DN20")
    block2.add_circle((0, 0), 100)
    msp.add_blockref("GOLYOSCSAP_DN20", insert=(2500, 0))
    msp.add_blockref("GOLYOSCSAP_DN20", insert=(2500, 1000))

    doc.saveas(path)


def main() -> int:
    here = os.path.dirname(os.path.abspath(__file__))
    sample = os.path.join(here, "_sample.dxf")
    xlsx_out = os.path.join(here, "_sample.xlsx")
    docx_out = os.path.join(here, "_sample.docx")

    make_sample_dxf(sample)
    print(f"[OK] DXF készült: {sample}")

    result = process_file(sample, project_name="Smoke teszt projekt")
    print(f"[LOG] {len(result.pipes)} cső, {len(result.fittings)} idom, "
          f"{len(result.equipment)} berendezés, {len(result.valves)} szerelvény.")
    for line in result.log:
        print("   -", line)

    print("\n--- Csövek ---")
    for p in result.pipes:
        print(f"  {p.system:8} | {p.material:8} | {p.size_dn:6} | "
              f"{p.section_name:25} | {p.length_m:.2f} m")
    print("--- Idomok ---")
    for f in result.fittings:
        print(f"  {f.type} | {f.size_dn} | {f.quantity} db | {f.note}")
    print("--- Berendezések ---")
    for e in result.equipment:
        print(f"  {e.name} | {e.type} | {e.quantity} db")
    print("--- Szerelvények ---")
    for v in result.valves:
        print(f"  {v.name} | {v.type} | {v.size_dn} | {v.quantity} db")

    print("\n--- BOM összegek ---")
    print("  Csövek:", result.pipes_summary())
    print("  Idomok:", result.fittings_summary())

    export_excel(result, xlsx_out)
    print(f"[OK] Excel mentve: {xlsx_out}")
    export_word(result, docx_out)
    print(f"[OK] Word mentve: {docx_out}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(1)
