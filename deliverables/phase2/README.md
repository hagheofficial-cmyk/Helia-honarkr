# Phase 2 architectural design development — progress issue

**Issue:** 2026-12-18 · Revision 00 · Status: concept / review only, not for construction.

## What was inspected

The uploaded RAR was extracted and all nine items were inventoried. The two DWGs identify as AC1032 (AutoCAD 2018+ family). The converted plan and elevation DXFs contain 12,014 and 2,297 model-space entities; converter database counts also include 29 and 2 ATTRIB records, respectively. Plan units are metres; the facade DWG declares $INSUNITS=4 (millimetres) although its dimension strings read in metres, so verify scale before cross-file use. Source callouts show a 12.50 x 30.00 m footprint and a long-axis grid chain of 5.75+6+6+6+5.75=29.50 m; reconcile this against survey before fixing dimensions. Existing elevation levels are +0.00, +3.40, +6.60, +9.80, +13.00, +16.20 (roof slab) and +17.10 (parapet top). The finish schedule contains 58 room rows.

## Deliverables in this issue

- `Phase2_Progress_Set.pdf` — six A3 sheets: source audit, concept elevations, archived/unverified L-01 sketch with schematic A-A/B-B sections, facade materials/details, 58-room finish matrix, opening schedule and QC/RFI status. The L-01 sketch is explicitly not selected and not code-checked.
- `Lightwell_Audit_RFI_FA.md` — Persian source-plan audit, comparison of daylight/ventilation strategies and the blocking information request; no compliance claim or plan revision.
- `cad/Existing_Plans_Converted.dxf` and `cad/Existing_Facades_Converted.dxf` — editable DXF conversions of the supplied DWGs; originals remain untouched inside the source archive.
- `cad/P2_Lightwell_Overlay.dxf` — original plan linework plus a separate `P2-*` redline layer; the existing plan geometry is not erased or silently altered.
- `cad/P2_Facade_Concept.dxf` — new, editable metre-based concept elevations/material key.
- `model/facade_concept.glb`, `.obj`, `.mtl` — concept massing/model. `MODEL_VALIDATION.txt` records successful GLB and OBJ reopen checks.
- `renders/*.png` — illustrated renders from the same geometry. These are concept illustrations, not photorealistic final renders.
- `schedules/*.csv` — facade palette, source room-finish matrix, opening schedule progress and deliverable status.

## Important limitations / open coordination

The RAR includes no structural model/calculations, foundation design, geotechnical report, coordinated MEP/lighting plans, ceiling heights, site north/orientation, applicable jurisdiction, or complete door/window schedule. Ground-floor rooms are not tagged. The 3.60 x 3.40 m crossed rectangle changes position between floors and its meaning/open-to-sky status is unknown. The earlier L-01 2.40 x 2.40 m sketch is retained only as an archived study; it is **not selected, not code-checked, and must not be used as a legal minimum or approved slab opening**. Section B-B is schematic; the stair/elevator and foundation are not construction details. Door/window widths are measured from plan geometry where identifiable; heights, products and handing remain TBD. Finish codes are not yet placed room-by-room because room-tag coordination is missing.

Native AutoCAD 2026 DWG, a permit/construction set, and SKP were not generated. Editable DXF is not a substitute for the user's required native DWG. Do not submit these sheets as permit/construction documents. Read `Lightwell_Audit_RFI_FA.md` before relying on the historic L-01 overlay; see `schedules/deliverable_status.csv` for item status.

## Rebuild

Install Python packages `ezdxf`, `PyMuPDF`, `reportlab`, `trimesh`, `numpy`, and `Pillow`; extract the supplied RAR to `./extracted/` and convert the two DWGs to DXF. Then run `python3 tools/build_phase2_progress.py`.
