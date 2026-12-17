"""Build the dissertation report from preserved workflow evidence and source registry."""
from pathlib import Path
import json
import textwrap
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/dissertation'
OUT.mkdir(parents=True,exist_ok=True)
EVIDENCE=ROOT/'outputs/workflow_review'
refs=json.loads((ROOT/'docs/sources.json').read_text())
validation=json.loads((EVIDENCE/'offline_verified/validation.json').read_text())
dashboard=json.loads((EVIDENCE/'dashboard_verified/validation.json').read_text())
base=json.loads((EVIDENCE/'baseline/run_summary.json').read_text())
live=json.loads((EVIDENCE/'live_data/run_summary.json').read_text())
live_geo=json.loads((EVIDENCE/'live_data/geo_context.json').read_text())
live_meta=json.loads((EVIDENCE/'live_data/scene_metadata.json').read_text())
manifest=json.loads((EVIDENCE/'offline_verified/run_manifest.json').read_text())

fig = Image.new('RGB', (1800, 1280), 'white')
draw = ImageDraw.Draw(fig)
font = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial.ttf', 27)
figures=[('examples/parnham_satellite.png','A  Supplied satellite image'),('outputs/workflow_review/offline_verified/segmentation_preview.png','B  Heuristic segmentation proposals'),('outputs/workflow_review/offline_verified/depth_map.png','C  Relative pseudo depth'),('outputs/workflow_review/offline_verified/panorama_point_1_360.png','D  Synthetic remapping fallback')]
for index, (path, title) in enumerate(figures):
 x = (index % 2) * 900
 y = (index // 2) * 640
 draw.text((x + 20, y + 12), title, fill='black', font=font)
 with Image.open(ROOT/path) as im:
  panel = ImageOps.contain(im.convert('RGB'), (860, 570))
 fig.paste(panel, (x + (900 - panel.width)//2, y + 60 + (570 - panel.height)//2))
fig.save(OUT/'workflow_evidence.png')

doc=Document()
sec=doc.sections[0];sec.page_width=Inches(8.27);sec.page_height=Inches(11.69)
sec.top_margin=sec.bottom_margin=Inches(.78);sec.left_margin=sec.right_margin=Inches(.82)
sec.header_distance=sec.footer_distance=Inches(.35)
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Heading 3','Caption']:
 st=doc.styles[name];st.font.name='Calibri';st.font.color.rgb=RGBColor(0,0,0)
normal=doc.styles['Normal'];normal.font.size=Pt(11);normal.paragraph_format.space_after=Pt(7);normal.paragraph_format.line_spacing=1.12
for name,size in [('Title',25),('Heading 1',18),('Heading 2',13),('Heading 3',11)]:
 st=doc.styles[name];st.font.size=Pt(size);st.paragraph_format.space_before=Pt(10);st.paragraph_format.space_after=Pt(7)
 st.paragraph_format.keep_with_next=True
foot=sec.footer.paragraphs[0];foot.alignment=WD_ALIGN_PARAGRAPH.RIGHT
r=foot.add_run('Satellite AI Fusion 3D  |  ');r.font.size=Pt(9)
fld=OxmlElement('w:fldSimple');fld.set(qn('w:instr'),'PAGE');foot._p.append(fld)
doc.core_properties.title='Satellite AI Fusion 3D Dissertation Report'
doc.core_properties.author='Houssam Machmechh'
doc.core_properties.subject='Workflow evaluation source provenance and street level imagery gaps'

def p(text,style=None): return doc.add_paragraph(text,style)
def h(text): return doc.add_heading(text,level=2)
def page(title):doc.add_page_break();doc.add_heading(title,level=1)
def table(headers,rows,widths=None):
 t=doc.add_table(rows=1,cols=len(headers));t.style='Table Grid';t.autofit=False
 if widths:
  for col,w in zip(t.columns,widths): col.width=Inches(w)
 for cell,head in zip(t.rows[0].cells,headers):
  cell.text=head
  shd=OxmlElement('w:shd');shd.set(qn('w:fill'),'EDEFF2');cell._tc.get_or_add_tcPr().append(shd)
  for run in cell.paragraphs[0].runs:run.bold=True
 repeat=OxmlElement('w:tblHeader');t.rows[0]._tr.get_or_add_trPr().append(repeat)
 for row in rows:
  cells=t.add_row().cells
  for cell,text in zip(cells,row):cell.text=str(text)
 for row in t.rows:
  trpr=row._tr.get_or_add_trPr();node=OxmlElement('w:cantSplit');trpr.append(node)
  for i,cell in enumerate(row.cells):
   if widths:cell.width=Inches(widths[i])
   for para in cell.paragraphs:
    para.paragraph_format.space_after=Pt(4);para.paragraph_format.space_before=Pt(3);para.paragraph_format.line_spacing=1.05
    for run in para.runs:run.font.size=Pt(9.5)
 p('')
 return t

def link(para,text,url):
 rel=para.part.relate_to(url,RT.HYPERLINK,is_external=True)
 a=OxmlElement('w:hyperlink');a.set(qn('r:id'),rel)
 r=OxmlElement('w:r');pr=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'234C73');pr.append(color);r.append(pr)
 tx=OxmlElement('w:t');tx.text=text;r.append(tx);a.append(r);para._p.append(a)

p('Satellite AI Fusion 3D Dissertation Report','Title')
p('Workflow evaluation source provenance and Street View coverage gaps','Subtitle')
p('Houssam Machmechh\n5 November 2026')
h('Abstract')
p('This study examines a prototype that converts a geolocated satellite image into an approximate three dimensional scene and synthetic point views. The intended application is exploratory visualization where observed street level imagery is unavailable or insufficient. Testing confirmed that the pipeline exports a readable GLB, but the initial workflow reused panorama filenames across different points and exceeded its configured point limit. The revised workflow generates points once, supports a verified offline mode and records source and artifact provenance.')
p(f"The network blocked verification run produced {validation['objects']} object proposals, {validation['point_panoramas']} distinct synthetic views and a {validation['glb_bytes']/1e6:.2f} MB GLB. The model reloaded with finite vertices and {validation['loaded_geometries']} geometries. Nine targeted regression tests and an HTTP route to subprocess integration check passed. These findings establish functional execution and artifact consistency; they do not establish reconstruction accuracy.")
h('Research question and scope')
p('How can satellite imagery and optional geographic context support a reproducible approximate scene when street level observations are missing, and how should the pipeline distinguish measured evidence from generated appearance? The contribution evaluated here is a software workflow and evidence framework. No neural model was trained, and no claim of a novel reconstruction algorithm is made.')
p('The included Parnham image is the sole reconstruction case. Candidate locations for missing or incomplete Google Street View are supported by published research and provider examples, with present day point checks left explicit. The original image acquisition date, provider and georeferencing have not been independently established. All reported physical dimensions therefore remain conditional on the project inputs.')
h('Report structure')
p('The following sections document data and methods, the relationship to research sources, software changes, observed test results, example outputs, Street View gaps and the evaluation needed for dissertation claims. A numbered bibliography separates sources already recorded in the project from references added during this review.')

page('Data and implemented workflow')
h('Inputs and geographic assumptions')
p('The supplied image is 2048 by 1469 pixels. The experiment uses latitude 50.800689, longitude -2.7451297 and a declared extent of 1000 by 717 metres. These imply approximately 0.4883 metres per pixel horizontally and 0.4881 vertically. The image is treated as north up, centred on the supplied coordinate and aligned to a rectangular local ground plane. These are input assumptions, not surveyed control.')
p('For a pixel centre (u, v), the local map uses x = (u / W - 0.5) times Lx and y = (0.5 - v / H) times Ly. Latitude offsets use y / 111320; longitude offsets use x / (111320 times cos latitude). This local approximation is suitable for demonstrating the workflow but does not replace a projected coordinate reference system or validated orthorectification.')
h('Processing stages')
table(['Stage','Implemented operation','Evidence interpretation'],[
('Collection','Optional Esri tiles, OSM ways, elevation and Commons images','Independent inputs require alignment and dates'),
('Image preparation','Median filter, contrast and sharpness enhancement','Top down image, despite legacy panorama filenames'),
('Understanding','Local masks, pseudo depth and dimension heuristics','Object proposals and relative depth'),
('Point views','Circular remapping and optional image provider adapters','Synthetic hypotheses, not observed photographs'),
('Fusion','Procedural terrain, building and ground meshes exported as GLB','Approximate scene with unvalidated geometry'),
('Recording','Summary and manifest with hashes, versions and methods','Reproducibility and file identity')],[1,2.8,2.8])
h('Dimensions and appearance')
p('Width and length derive from contours and the declared metres per pixel. Building height is inferred from available tags or local heuristics; it is not measured by the grayscale depth image. The heat map is a weighted visualization score, not temperature. Procedural roofs, windows and facade textures can increase visual detail without adding observational support. The decision-plan file is a deterministic rule record; its class name does not demonstrate LLM reasoning.')

page('Relationship to the research sources')
h('Sources already recorded in the project')
p('The README named Gemini, Hunyuan3D, Stable Diffusion, pix2pix, depth estimation, SAM, Sat2City and SSRecon, and linked two external repositories. These establish the project\'s recorded technical influences. They do not prove that all weights, training procedures or inference pipelines were implemented. The source registry records this distinction for each entry [R01 to R16].')
p('The tested panorama enhancement uses local filters. Provider adapters exist, but Gemini, Hugging Face image generation, local diffusion, Hunyuan3D, pix2pix and the external monodepth adapter were not exercised here. SAM is an optional dependency rather than the segmentation backend of the verified run. Gemini family papers are background references and do not validate later API model names or outputs [R01, R02, R12].')
h('Research approximations')
p('Sat2City describes cascaded latent diffusion with sparse volumetric representations [R13]. In this repository, the similarly named height map uses image masks, filtering and arithmetic offsets; the roof detail is procedural. No trained Sat2City VAE or diffusion weights are loaded. The optional flag is now disabled by default and described as an approximation.')
p('SSRecon describes single satellite reconstruction with camera approximation and iterative completion [R14]. The local facade routine rotates an image in two dimensions and enhances edges. The camera helper accepts no RPC coefficients and its pixel to ground mapping is affine. These operations cannot establish unseen facade geometry or reproduce the published method. The option remains available for explicitly labelled experiments.')
h('Bibliographic corrections')
table(['Recorded issue','Correct reference'],[
('Hunyuan3D 2.0 linked to an unrelated paper','arXiv 2501.12202, published 2025 [R03]'),
('MiDaS linked to an unrelated web query paper','arXiv 1907.01341 [R10]'),
('Adversarial Diffusion Distortion','Adversarial Diffusion Distillation [R06]'),
('Depth Pro title was inaccurate','Sharp Monocular Metric Depth in Less Than a Second [R09]')],[3.1,3.5])
p('The HY World 2.0 model card exists, but supplying its identifier to a Hunyuan3D adapter does not demonstrate compatibility [R05]. SSRecon identity was corroborated through the author manuscript and an institutional listing; the publisher page required browser verification during this review.')

page('Workflow defects and improvements')
h('Initial observed defect')
p('The baseline used explicit Parnham coordinates, one survey point and a maximum of one panorama. Both tile downloads and OSM were disabled. The program nevertheless performed reverse place lookup and elevation requests. Its first generation pass created a survey panorama; its second pass selected a detected building, restarted numbering at one and preserved the earlier image. The final summary contained two different point records referencing the same panorama and composite paths.')
table(['Issue','Revised behaviour'],[
('Two generation passes and duplicate filenames','One combined point set, one generation pass and one global cap'),
('Existing file accepted as an AI panorama','Numbered imagery is regenerated for the current inputs'),
('Unexpected network activity','Explicit offline mode disables all available network paths in the tested case'),
('Failed geolocation substitutes demo coordinates','Unresolved user input raises an error'),
('No image can create a placeholder','Missing image and mosaic raise an error'),
('Research switches misstate methods','Procedural approximations are opt in and labelled'),
('Weak experiment provenance','Manifests record inputs, source code, outputs, methods and versions'),
('Duplicate dashboard submission before spawn','State reservation rejects a second request immediately')],[2.65,3.95])
h('Additional reliability changes')
p('The default GLB now follows the output directory. Detected point coordinates are derived from the same image extent as the scene. Resolved Hugging Face environment credentials are passed consistently in online mode and ignored in offline mode. Supplied scale is preserved unless heuristic recalibration is explicitly requested. Retrieved Commons metadata now retains available source URLs and licence fields, although this retrieval branch was not verified by live downloads.')
p('The API validates finite coordinates, positive extents and odd tile grids. Output availability is hidden while idle, running or failed. Path containment uses resolved paths. Existing user edits were retained. Further per-run dashboard isolation, cancellation timing and browser controls remain to be evaluated.')

page('Observed results and verification')
table(['Case','Objects','Views and unique files','Recorded pipeline time'],[
('Initial baseline cap 1',base['object_count'],'2 views and 1 unique file','Not instrumented'),
('Revised offline cap 2',validation['objects'],'2 views and 2 unique files',f"{validation['pipeline_elapsed_seconds']:.3f} seconds"),
('Revised live data cap 1',live['object_count'],'1 view and 1 unique file',f"{live['elapsed_seconds']:.3f} seconds"),
('HTTP API offline cap 2','46','2 views and 2 unique files',f"{dashboard['pipeline']:.3f} seconds")],[2.05,.65,2,1.9])
p('These are single executions on the available machine. The live and offline cases differ in data sources and approximation switches. Runtime and object count differences cannot be attributed to one component, and neither is an accuracy measure. The baseline panorama cap differs from the main revised verification run; the revised one-point run also completed with one record.')
h('Offline evidence')
p(f"The offline validator blocked socket connections and supplied dummy environment credentials. It recorded {validation['network_connect_attempts']} connection attempts, checked two distinct 1024 by 512 views, matched point metadata and verified {validation['hashed_artifacts']} artifact hashes. The {validation['glb_bytes']:,} byte GLB reloaded with {validation['loaded_geometries']} geometries and {validation['loaded_faces']:,} faces. Its horizontal bounds match the declared 1000 by 717 metre rectangle; this checks scale propagation, not agreement with the real site.")
h('Live data evidence')
p(f"The live case had {len(live_geo['downloaded_tiles'])} satellite tile and {len(live_geo['osm_buildings'])} OSM building records. The supplied example image remained the processing base. Elevation was unavailable, so no observed terrain grid supported the scene. It exported a {Path(live['scene']['scene_glb']).stat().st_size/1e6:.2f} MB GLB and recorded eight rotated texture views and {live_meta['detail_stats']['sat2city_voxel_roofs']} procedural roof features. These counts describe executed operations, not successful reproduction of the named papers.")
h('Regression and HTTP checks')
p('Nine tests cover invalid CLI geometry, unresolved locations, missing input imagery, zero and finite point caps, stale panorama rejection, disabled height approximation, coverage status handling, duplicate API submissions and stale output visibility. All passed. The HTTP test served dashboard HTML and JavaScript, rejected invalid geometry and a duplicate run, completed a real subprocess and downloaded its manifest and GLB. Browser rendering, camera controls and interactive scene inspection were not tested.')

page('Example outputs and their interpretation')
doc.add_picture(str(OUT/'workflow_evidence.png'),width=Inches(6.55))
p('Figure 1  Artifacts from the revised offline workflow','Caption')
p('Panel A is the included project image; its original provider, acquisition date and usage permission are not established by the available project metadata. Panel B shows local segmentation proposals, including possible false positives. Panel C is relative pseudo depth. Panel D is a synthetic circular remapping of satellite content. Its 2 to 1 dimensions do not establish a physically correct ground level spherical projection.')
h('What the images support')
p('The figure establishes that the workflow produces spatial masks, depth-like visualization and point-associated image files. It also reveals the limits of fallback synthesis: the remapped image retains overhead textures and cannot reveal a facade hidden in the input. Photorealism from a later generative provider would not resolve this missing evidence on its own.')
p('Generated views can be used as speculative appearance proposals for demonstration or design exploration. They must remain labelled throughout the scene graph and dissertation figures. Comparing a reconstruction only against imagery generated by the same pipeline would be circular validation. Independent observed photographs or survey geometry are required to test fidelity.')

page('Places with absent or insufficient Street View')
p('Coverage must be defined by provider, coordinate, search radius, date and target visibility. Road-level imagery does not guarantee a view of every building or facade. The references below motivate study locations; the candidate coordinates are not current field observations [R20 to R24].')
table(['Place or region','Evidence and qualification'],[
('Svalbard coordinate\n78.648401, 14.194336','Google metadata documentation Example 2 shows ZERO_RESULTS. This is an official documented example, not a new live check [R20].'),
('Guangzhou and Shanghai\nmainland China','The 2021 review documents a regional Google imagery gap and discusses Baidu and Tencent. City coordinates are proposed samples, not verified current missing views [R22].'),
('Rabat Morocco','The same review mentions a historical Google gap and Carte.ma. A current point check is required [R22].'),
('Singapore','The cited study demonstrates building and facade visibility gaps despite road imagery. It does not classify Singapore as lacking Street View [R23].'),
('Parnham project area\nDorset UK','The reconstruction case needs separate checks for grounds and facade visibility. The existing project image does not prove Street View absence.')],[1.9,4.7])
h('Availability recording procedure')
p('The new coverage utility records exact coordinates, UTC time, radius and source filter. OK means a panorama was returned; ZERO_RESULTS means none was returned for that specific query. Denied requests, quota limits and transport failures remain unknown. A missing key is recorded as not checked. These distinctions follow Google metadata documentation [R20, R21].')
p('All six candidate points were recorded as not checked because no Google Maps API key was available. Controlled response tests verify classification logic but are not geographic observations. Before reporting contemporary absence, repeat a dated metadata query, inspect the target facade manually and document alternative providers. Retain imagery dates, since present day site conditions may differ from the panorama.')

page('Dissertation evaluation and limitations')
h('Defensible present conclusion')
p('The revised prototype provides a reproducible route from supplied satellite imagery to approximate geometry and explicitly synthetic point views. The strongest demonstrated result is functional integration with clearer evidence provenance. The current study does not establish metric reconstruction accuracy, generalization to other sites or recovery of unseen facades.')
h('Required independent evaluation')
p('Construct a geographically separated sample of urban, rural and estate sites. Include both locations with suitable observed street imagery and sites with confirmed gaps. For sites with observations, hold out those photographs from generation and use them only for evaluation. For gap sites, obtain consented site imagery or independent survey data so absence from a commercial service does not remove the possibility of validation.')
table(['Question','Proposed measurement'],[
('Are footprints correctly located?','Footprint intersection over union, centroid error in metres and boundary distance'),
('Are building heights accurate?','Height mean absolute error and RMSE against LiDAR or surveyed heights'),
('Does synthetic appearance agree with observations?','Blinded ratings and image metrics on registered held out views; assess hallucinated structures'),
('Do data sources help?','Controlled ablations with the same image, extent, point cap and fixed seeds'),
('Does the workflow fail predictably?','Success rate, elapsed time, memory and source availability over repeated runs')],[2.35,4.25])
p('Report sample sizes, uncertainty intervals and failure cases. Keep OSM, elevation, external depth and generated appearance as separate experimental factors. The present live case changes several factors together and therefore cannot support causal claims about improvement.')
h('Remaining technical limitations')
p('The image extent and centre are not validated against control points. Downloaded mosaics need verified bounds before metric use. OSM parsing prioritizes ways and does not establish complete multipolygon handling. External grayscale depth conversion loses a calibrated metric-depth contract. Heuristic confidence scores are not calibrated probabilities. Dense procedural mesh detail can obscure false detections rather than correct them.')
p('Optional trained-model inference, image scraping and analysis, browser interaction and cancellation races remain outside the tested cases. A fresh output directory is needed to avoid retaining old optional files. Source identity and permission for the example image should be established before dissertation distribution.')

page('Reproducing and extending the study')
h('Recorded environment')
p(f"The verified reconstruction interpreter was Python {manifest['python']}. Exact installed package versions and platform details appear in each run manifest. The moved project virtual environment retains conflicting historical configuration metadata, so replication should create a fresh environment rather than assume that configuration file is authoritative.")
h('Commands')
code='''python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt
.venv/bin/python3 -m pip install -r requirements-dev.txt
.venv/bin/python3 src/main.py --offline \\
  --image examples/parnham_satellite.png \\
  --lat 50.800689 --lon -2.7451297 \\
  --area-width-m 1000 --area-height-m 717 \\
  --max-point-panoramas 2 --output-dir outputs/new_case
.venv/bin/python3 -m unittest discover -s tests -v
.venv/bin/python3 scripts/validate_workflow.py
.venv/bin/python3 scripts/validate_dashboard.py
.venv/bin/python3 scripts/check_streetview_coverage.py'''
for line in code.splitlines():
 para=p(line);para.paragraph_format.space_after=Pt(1);para.paragraph_format.line_spacing=1.0
 for run in para.runs:run.font.name='Courier New';run.font.size=Pt(8.5)
h('Evidence locations')
p('docs/INITIAL_WORKFLOW_AUDIT.md records pre-change findings. docs/SOURCES.md and sources.json classify recorded influences and newly added references. docs/WORKFLOW.md gives operational instructions. docs/STREETVIEW_COVERAGE.md and streetview_candidate_sites.json describe coverage evidence and proposed sampling points.')
p('outputs/workflow_review/baseline retains original logs and outputs. offline_verified contains the network-blocked run, manifest and validation results. live_data retains the live-source run. dashboard_verified contains HTTP integration evidence. streetview_coverage.json records the six unqueried candidates. These paths are relative to the project root and are not a public dataset.')
h('Next work')
p('Prioritize verified image georeferencing, a metric depth contract and independent facade/height observations before adding more procedural detail. Integrate any published model through its documented interface with pinned checkpoints, then record inference status and compare it against the same baseline. Keep illustrative synthesis separate from measured evidence in every table and figure.')

for idx in range(0,len(refs),8):
 page('References' if idx==0 else 'References continued')
 if idx==0:
  p('References R01 to R16 were already named in the README or its external repository instructions, with corrections noted in the source registry. R17 to R19 are services identified in the code. R20 to R24 were added for this review. Online sources were accessed on 5 November 2026. Years for preprints follow the cited preprint record unless stated otherwise.')
 for r in refs[idx:idx+8]:
  para=p(f"[{r['id']}] {r['author']} ({r['year']}). {r['title']}.")
  para.paragraph_format.keep_with_next=True
  para=p('');link(para,r['url'],r['url'])
  para.paragraph_format.space_after=Pt(3)
  for run in para.runs:run.font.size=Pt(9)
  para=p(r['role']);para.paragraph_format.space_after=Pt(9)
  for run in para.runs:run.font.size=Pt(9)

path=OUT/'Satellite_AI_Fusion_3D_Dissertation_Report.docx'
for element in [doc._element, doc.styles.element]:
    for border in list(element.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
doc.save(path)
print(path)
