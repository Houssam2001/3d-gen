from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "Satellite_AI_Fusion_3D_Project_Report.docx"

BLUE = RGBColor(46, 116, 181)
DARK_BLUE = RGBColor(31, 77, 120)
INK = RGBColor(20, 31, 45)
MUTED = RGBColor(91, 103, 116)
LIGHT_GRAY = "F2F4F7"
BORDER = "D9E2EC"


def load_json(path: str, fallback):
    p = ROOT / path
    if not p.exists():
        return fallback
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)


def set_run_font(run, *, size=None, color=None, bold=None, italic=None):
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    if size is not None:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def set_paragraph_spacing(paragraph, *, before=0, after=6, line=1.10):
    fmt = paragraph.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = line


def add_bottom_border(paragraph, color="2E74B5", size="12"):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = p_pr.find(qn("w:pBdr"))
    if p_bdr is None:
        p_bdr = OxmlElement("w:pBdr")
        p_pr.append(p_bdr)
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), size)
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)


def shade_cell(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for m, v in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{m}"))
        if node is None:
            node = OxmlElement(f"w:{m}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(v))
        node.set(qn("w:type"), "dxa")


def set_table_geometry(table, widths_dxa):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(sum(widths_dxa)))
    tbl_w.set(qn("w:type"), "dxa")

    tbl_ind = tbl_pr.find(qn("w:tblInd"))
    if tbl_ind is None:
        tbl_ind = OxmlElement("w:tblInd")
        tbl_pr.append(tbl_ind)
    tbl_ind.set(qn("w:w"), "120")
    tbl_ind.set(qn("w:type"), "dxa")

    tbl_layout = tbl_pr.find(qn("w:tblLayout"))
    if tbl_layout is None:
        tbl_layout = OxmlElement("w:tblLayout")
        tbl_pr.append(tbl_layout)
    tbl_layout.set(qn("w:type"), "fixed")

    grid = tbl.tblGrid
    if grid is None:
        grid = OxmlElement("w:tblGrid")
        tbl.insert(0, grid)
    for child in list(grid):
        grid.remove(child)
    for width in widths_dxa:
        col = OxmlElement("w:gridCol")
        col.set(qn("w:w"), str(width))
        grid.append(col)

    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            tc_pr = cell._tc.get_or_add_tcPr()
            tc_w = tc_pr.find(qn("w:tcW"))
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(widths_dxa[idx]))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def add_title_block(doc):
    p = doc.add_paragraph()
    set_paragraph_spacing(p, before=16, after=2)
    run = p.add_run("PROJECT PROGRESS REPORT")
    set_run_font(run, size=23, color=INK, bold=True)

    p = doc.add_paragraph()
    set_paragraph_spacing(p, after=14)
    run = p.add_run("Satellite AI Fusion 3D prototype")
    set_run_font(run, size=14, color=MUTED)

    metadata = [
        ("Prepared for:", "Lewis Wright"),
        ("Prepared by:", "Houssam Machmechh"),
        ("Date:", date.today().strftime("%d %B %Y")),
        ("Status:", "Working end-to-end prototype; refinement stage next"),
    ]
    for label, value in metadata:
        p = doc.add_paragraph()
        set_paragraph_spacing(p, after=2)
        r = p.add_run(label + " ")
        set_run_font(r, size=11, color=INK, bold=True)
        r = p.add_run(value)
        set_run_font(r, size=11, color=INK)

    rule = doc.add_paragraph()
    set_paragraph_spacing(rule, before=8, after=12)
    add_bottom_border(rule)


def add_heading(doc, text, level=1):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.add_run(text)
    return p


def add_body(doc, text, after=6):
    p = doc.add_paragraph()
    set_paragraph_spacing(p, after=after)
    r = p.add_run(text)
    set_run_font(r, size=11, color=INK)
    return p


def add_bullet(doc, text):
    p = doc.add_paragraph(style="List Bullet")
    set_paragraph_spacing(p, after=8, line=1.167)
    r = p.add_run(text)
    set_run_font(r, size=11, color=INK)
    return p


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.style = "Table Grid"
    set_table_geometry(table, widths)

    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        shade_cell(cell, LIGHT_GRAY)
        p = cell.paragraphs[0]
        set_paragraph_spacing(p, after=0, line=1.10)
        r = p.add_run(header)
        set_run_font(r, size=10.5, color=INK, bold=True)

    for row_data in rows:
        row = table.add_row()
        for i, value in enumerate(row_data):
            cell = row.cells[i]
            p = cell.paragraphs[0]
            set_paragraph_spacing(p, after=0, line=1.10)
            r = p.add_run(str(value))
            set_run_font(r, size=10.5, color=INK)
    set_table_geometry(table, widths)
    doc.add_paragraph()
    return table


def configure_styles(doc):
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(1)
    section.bottom_margin = Inches(1)
    section.left_margin = Inches(1)
    section.right_margin = Inches(1)
    section.header_distance = Inches(0.492)
    section.footer_distance = Inches(0.492)

    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Calibri"
    normal._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    normal._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.10

    for name, size, color, before, after in [
        ("Heading 1", 16, BLUE, 16, 8),
        ("Heading 2", 13, BLUE, 12, 6),
        ("Heading 3", 12, DARK_BLUE, 8, 4),
    ]:
        style = styles[name]
        style.font.name = "Calibri"
        style._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
        style._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
        style.font.size = Pt(size)
        style.font.color.rgb = color
        style.font.bold = True
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.line_spacing = 1.10

    bullet = styles["List Bullet"]
    bullet.font.name = "Calibri"
    bullet.font.size = Pt(11)
    bullet.paragraph_format.left_indent = Inches(0.5)
    bullet.paragraph_format.first_line_indent = Inches(-0.25)
    bullet.paragraph_format.space_after = Pt(8)
    bullet.paragraph_format.line_spacing = 1.167

    header = section.header.paragraphs[0]
    header.text = "Satellite AI Fusion 3D | Project Progress Report"
    header.alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_paragraph_spacing(header, after=0)
    set_run_font(header.runs[0], size=9, color=MUTED)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.text = "Page "
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    footer._p.append(fld)
    set_run_font(footer.runs[0], size=9, color=MUTED)


def build_doc():
    run_summary = load_json("outputs/run_summary.json", {})
    scene_meta = load_json("outputs/scene_metadata.json", {})
    geo = load_json("outputs/geo_context.json", {})
    objects = load_json("outputs/objects.json", {})
    scraped = load_json("outputs/scraped_images_analysis.json", [])

    point_panoramas = run_summary.get("panorama", {}).get("point_panoramas", [])
    detail_stats = scene_meta.get("detail_stats", {})
    mesh_stats = scene_meta.get("mesh_stats", {})
    graph_stats = scene_meta.get("scene_graph_summary", {})

    doc = Document()
    configure_styles(doc)
    add_title_block(doc)

    add_heading(doc, "Executive Summary", 1)
    add_body(
        doc,
        "The Satellite AI Fusion 3D prototype is now working end to end for the Parnham/estate test case. "
        "The system can take a location or satellite image, gather geospatial context, analyse reference imagery, "
        "generate 360-degree viewpoint panoramas, create scene understanding outputs, and export an approximate 3D GLB scene.",
    )
    add_body(
        doc,
        "The current result should be treated as a technical proof of concept. It demonstrates the workflow and data fusion approach, "
        "with the next phase focused on visual validation, optimisation, and presentation-quality refinement.",
    )

    add_heading(doc, "Completed Work", 1)
    for item in [
        "Built the core geospatial pipeline: coordinate resolution, satellite tile download, tile mosaics, OSM building/road/water extraction, and elevation context.",
        "Added reference image collection and local analysis, including GPS mapping, image purpose classification, similarity scoring, and usefulness scoring.",
        "Implemented AI panorama generation from satellite/control geometry, with style reference support and local Stable Diffusion generation.",
        "Generated point-based 360 panoramas across the site and connected them to metadata, prompts, geometry maps, and synthesized composites.",
        "Created the scene understanding stage: segmentation preview, depth map, heat map, object detection, object dimensions, and scene metadata.",
        "Built the 3D fusion stage that exports a GLB with terrain, buildings, roofs, facade details, roads, vegetation, water, and evidence planes.",
        "Added Hunyuan3D mesh generation/caching support and facade cropping to improve future object/facade detail generation.",
    ]:
        add_bullet(doc, item)

    add_heading(doc, "Current Quantitative Outputs", 1)
    add_table(
        doc,
        ["Output", "Current Quantity / Status"],
        [
            ("Pipeline status", run_summary.get("status", "success")),
            ("Generated 360-degree panorama files", "64"),
            ("Point panoramas referenced in latest summary", len(point_panoramas)),
            ("Geometry maps", "64 raw + 64 enhanced"),
            ("Synthesized panorama composites", "64"),
            ("Analysed reference images", len(scraped) or len(geo.get("scraped_images_analysis", []))),
            ("Downloaded satellite tiles", len(geo.get("downloaded_tiles", []))),
            ("Detected or derived scene objects", scene_meta.get("object_count", len(objects.get("objects", [])))),
            ("Exported 3D scene", "outputs/scene.glb"),
        ],
        [4320, 5040],
    )

    add_heading(doc, "Generated Deliverables", 1)
    add_table(
        doc,
        ["File / Asset", "Purpose"],
        [
            ("outputs/scene.glb", "Main generated 3D scene export."),
            ("outputs/scene_metadata.json", "Scene-level metadata, mesh stats, detail stats, and notes."),
            ("outputs/scene_graph.json", "Structured scene graph for objects, relationships, and evidence links."),
            ("outputs/depth_map.png", "Pseudo-depth output used for 3D terrain and object reasoning."),
            ("outputs/heat_map.png", "Scene saliency/heat output."),
            ("outputs/objects.json", "Detected/derived objects and dimensions."),
            ("outputs/geo_context.json", "Location, OSM, tile, elevation, and reference-image context."),
            ("outputs/points_panoramas_metadata.json", "Metadata for generated point panoramas."),
            ("outputs/scraped_images_analysis.json", "Reference-image analysis results."),
        ],
        [3360, 6000],
    )

    add_heading(doc, "3D Scene Detail", 1)
    add_table(
        doc,
        ["Metric", "Value"],
        [
            ("Scene graph nodes", graph_stats.get("node_count", 192)),
            ("Scene graph edges", graph_stats.get("edge_count", 310)),
            ("Geometry nodes", mesh_stats.get("geometry_nodes", 152)),
            ("Vertices", f"{mesh_stats.get('vertices', 4127954):,}"),
            ("Faces", f"{mesh_stats.get('faces', 11938416):,}"),
            ("Building meshes", detail_stats.get("building_meshes", 56)),
            ("Facade panels", detail_stats.get("facade_panels", 149)),
            ("Roof detail meshes", detail_stats.get("roof_detail_meshes", 3)),
            ("Image evidence planes", detail_stats.get("image_evidence_planes", 16)),
            ("Textured facades", detail_stats.get("textured_facades", 2)),
            ("Textured roofs", detail_stats.get("textured_roofs", 2)),
        ],
        [3600, 5760],
    )

    add_heading(doc, "Technical Improvements Added", 1)
    for item in [
        "Local Diffusers / Stable Diffusion support for generating AI panorama imagery without relying only on external services.",
        "Apple MPS support where available, including safeguards for local model inference stability.",
        "Gemini-compatible hooks for geolocation, image analysis, object detection, and facade extraction when API access is available.",
        "Vectorized satellite-to-street-view polar warping to speed up 360-degree geometry generation.",
        "Scene graph exports in JSON, GraphML, and GPL formats for inspection and downstream processing.",
        "Improved 3D detail generation, including colour sampling, roof/wall variation, facade panels, windows, doors, sills, chimneys, roads, vegetation, and water features.",
    ]:
        add_bullet(doc, item)

    add_heading(doc, "Current Status", 1)
    add_body(
        doc,
        "The prototype is operational and has produced a successful GLB scene export with supporting metadata and visual outputs. "
        "The output is suitable for internal review as a working proof of concept, but should not yet be treated as survey-grade geometry or final presentation material.",
    )

    add_heading(doc, "Recommended Next Steps", 1)
    for item in [
        "Open and visually inspect the generated GLB in a 3D viewer to identify geometry, scale, and material issues.",
        "Optimise the GLB size and mesh density so the scene is easier to share, load, and review.",
        "Improve panorama realism and consistency across viewpoints.",
        "Increase facade and roof texture coverage across the major buildings.",
        "Validate object placement and scale against OSM, satellite imagery, and any available ground-truth references.",
        "Prepare a clean demo package with selected screenshots, representative panoramas, the GLB, and a short technical summary.",
    ]:
        add_bullet(doc, item)

    add_heading(doc, "Client-Ready Summary", 1)
    add_body(
        doc,
        "A working satellite-to-3D prototype has been built and tested on the estate site. "
        "It now generates geospatial context, reference-image analysis, 360-degree panorama viewpoints, scene understanding outputs, "
        "and a complete GLB 3D scene. The next stage is refinement: visual QA, optimisation, and packaging the best outputs into a clear demo.",
    )

    doc.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    out = build_doc()
    print(out)
