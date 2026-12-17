"""Create the evidence-based dissertation using the bundled document runtime."""
from pathlib import Path
import json,re,textwrap
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH,WD_TAB_ALIGNMENT,WD_TAB_LEADER
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dissertation_revision_2026-12-11_submitted_version';OUT.mkdir(parents=True,exist_ok=True)
DEST=OUT/'Satellite_Image_to_3D_Reconstruction_With_Submitted_Records.docx'
PAGE_MAP=json.loads((OUT/'page_map.json').read_text()) if (OUT/'page_map.json').exists() else {}
FONT='/System/Library/Fonts/Supplemental/Arial.ttf'

# Recompose real screenshot panels for print; never synthesize scene content.
def panels(source,crops,labels,name):
    with Image.open(ROOT/source) as image:
        parts=[image.crop(crop).convert('RGB') for crop in crops]
    width=sum(p.width for p in parts)+18*(len(parts)-1)
    output=Image.new('RGB',(width,max(p.height for p in parts)+65),'white');draw=ImageDraw.Draw(output);x=0
    for part,label in zip(parts,labels):
        output.paste(part,(x,0));draw.text((x+8,part.height+12),label,font=ImageFont.truetype(FONT,31),fill='black');x+=part.width+18
    output.save(OUT/name)

panels('outputs/althorp_roof_refinement/comparison.png',[(27,180,597,750),(615,180,1185,750),(1203,180,1773,750)],['Satellite reference','Uniform height baseline','Initial LiDAR refinement'],'fig_althorp.png')
for kind in ['above','angle']:
    panels(f'outputs/roof_geometry_upgrade/ditchley_{kind}_geometry.png',[(0,53,571,623),(589,53,1160,623),(1177,53,1748,623)],['Satellite reference','Previous geometry','Updated geometry'],f'fig_ditchley_{kind}.png')
panels('outputs/roof_geometry_upgrade/pavilion_geometry.png',[(589,53,1160,623),(1177,53,1748,623)],['Previous pavilion roof','Updated pavilion roof'],'fig_pavilion.png')
with Image.open(ROOT/'outputs/tree_realism/real_tree_closeup.png') as image:image.save(OUT/'fig_tree.png')
image=Image.new('RGB',(1200,560),'white');draw=ImageDraw.Draw(image);font=ImageFont.truetype(FONT,24)
boxes=[(25,25,385,175,'Place or input image\nCentre and physical extent'),(420,25,780,175,'Satellite and map sources\nObserved reference data'),(815,25,1175,175,'Optional DSM and DTM\nSurface and ground evidence'),(25,315,385,465,'Geographic crop\nMapped objects and topology'),(420,315,780,465,'Roof and tree geometry\nEvidence and explicit inference'),(815,315,1175,465,'GLB and source records\nInteractive comparison')]
for x0,y0,x1,y1,label in boxes:
    draw.rounded_rectangle((x0,y0,x1,y1),radius=9,outline='#425567',width=2,fill='#f1f4f6')
    lines=label.splitlines()
    for i,line in enumerate(lines):
        box=draw.textbbox((0,0),line,font=font);draw.text(((x0+x1-(box[2]-box[0]))/2,y0+43+i*34),line,font=font,fill='black')
def arrow(a,b):
    import math
    draw.line((a,b),fill='#425567',width=3);angle=math.atan2(b[1]-a[1],b[0]-a[0]);length=11
    draw.polygon([b,(b[0]-length*math.cos(angle-.5),b[1]-length*math.sin(angle-.5)),(b[0]-length*math.cos(angle+.5),b[1]-length*math.sin(angle+.5))],fill='#425567')
for a,b in [((205,175),(205,315)),((600,175),(275,315)),((995,175),(670,315)),((385,390),(420,390)),((780,390),(815,390))]:arrow(a,b)
draw.text((48,510),'Retain original sources   Record assumptions   Verify exported geometry',font=font,fill='black');image.save(OUT/'fig_architecture.png')

FIGURES={
'architecture':('fig_architecture.png','Figure 1 Workflow architecture','Geographic observations and optional elevation evidence feed shared reconstruction and inspection stages. Diagram based on the implemented pipeline.'),
'althorp':('fig_althorp.png','Figure 2 Althorp height refinement','Historical comparison from 7 November 2026. Source heights replace uniform assumptions; this predates later roof corrections. Imagery: Esri and contributors. Geometry: OpenStreetMap contributors and Environment Agency, OGL v3.0.'),
'tree':('fig_tree.png','Figure 3 Realistic reference tree','Actual rendered adapted Tree Small 02 asset. Creator: Rico Cilliers, Poly Haven, CC0. The shared asset is illustrative vegetation, not a scan of an identified tree.'),
'ditchley_above':('fig_ditchley_above.png','Figure 4 Ditchley roof geometry from above','Satellite, preceding GLB and updated GLB from 10 November 2026. Roof imagery is disabled. Imagery: Esri and contributors. Geometry: OpenStreetMap contributors and Environment Agency, OGL v3.0.'),
'ditchley_angle':('fig_ditchley_angle.png','Figure 5 Ditchley roof geometry at an angle','The same models at synchronized oblique camera positions. Roofs use neutral materials. Imagery: Esri and contributors. Geometry: OpenStreetMap contributors and Environment Agency, OGL v3.0.'),
'pavilion':('fig_pavilion.png','Figure 6 Pavilion geometry detail','Previous and updated pavilion roofs without roof imagery. Slopes and internal valleys remain source-limited approximations. Geometry: OpenStreetMap contributors and Environment Agency, OGL v3.0.')}
TABLES={
'requirements':('Table 1 Requirements and acceptance evidence',['Requirement','Acceptance evidence'],[
('R1 Repeatable generation','Distinct runs and input and artifact hashes'),('R2 Preserve mapped buildings','Courtyards, parts and height tags retained'),('R3 Improve roof geometry','Changed elevations and explicit crease tests'),('R4 Plausible vegetation','Saved proposals, grounded assets and size control'),('R5 Inspect evidence','Satellite, geometry and before/after views'),('R6 Test portability','Additional locations and explicit failure limits'),('R7 Communicate uncertainty','Source status and inferred content recorded')]),
'verification':('Table 2 Verification boundaries',['Check','Recorded result','What it establishes'],[
('Final regression suite','62 tests passed','Specified software behaviours'),('GLB and artifact checks','Finite meshes and matching hashes','Export validity and file identity'),('Browser comparisons','Both views and texture toggle passed','Actual model loading and controls'),('Cross-location runs','Sydney, New York and Althorp passed','Functional portability in selected crops'),('Independent accuracy study','Not performed','No overall accuracy percentage'),('Participant study','Not performed','No measured usability outcome')]),
'coverage':('Table 3 Scoped Street View observations',['Place','Coordinate and zoom','Dated observation'],[
('Althorp grounds','52.2802, −1.001944; z17','No visible markers in inspected view, 6 Nov'),('Ditchley grounds','51.8879, −1.4344; z17','No visible markers, 6 and 9 Nov'),('Minaret of Jam','34.3964, 64.5158; z18','No visible markers, 6 and 9 Nov'),('Westminster control','51.5007, −0.1246; z17','Routes and panorama dots visible')])}

from report_revision_content import revise
revise(ROOT,OUT,FIGURES,TABLES)
body=(OUT/'report_body.txt').read_text().replace('(OpenStreetMap contributors, n.d.)','(OpenStreetMap contributors, n.d.b)').replace("Google's metadata documentation distinguishes", "Google's metadata documentation distinguishes").replace('(Google, n.d.)','(Google, n.d.a)')
blocks=[]
for block in body.strip().split('\n\n'):
    # Headings and markers sometimes share a block with a following paragraph.
    lines=block.splitlines();pending=[]
    for line in lines:
        if line.startswith('#') or line.startswith('[['):
            if pending:blocks.append(('p',' '.join(pending)));pending=[]
            if line.startswith('## '):blocks.append(('h2',line[3:]))
            elif line.startswith('# '):blocks.append(('h1',line[2:]))
            else:blocks.append(('marker',line))
        else:pending.append(line)
    if pending:blocks.append(('p',' '.join(pending)))

main_text=[]
for kind,value in blocks:
    if kind!='marker':main_text.append(value)
    elif value.startswith('[[TABLE'):
        key=value.split()[1].rstrip(']');title,headers,rows=TABLES[key];main_text.extend([title,*headers,*[str(c) for row in rows for c in row]])
    elif value.startswith('[[FIG'):
        key=value.split()[1].rstrip(']');file,title,caption=FIGURES[key];main_text.extend([title,caption])
def count(text):return len(re.findall(r"\b[\w]+(?:[-’'][\w]+)*\b",text))
word_count=count('\n'.join(main_text));assert 5000<=word_count<=6000,word_count
(OUT/'word_count.json').write_text(json.dumps({'main_words':word_count,'counting_scope':'Abstract, chapter headings, chapter text, main tables and figure captions. Excludes title page, contents, lists, bibliography and appendices.','prose_and_headings_only':count('\n'.join(v for k,v in blocks if k!='marker'))},indent=2))

# Reference registry retains original background sources separately from executed components.
references=json.loads((ROOT/'docs/sources.json').read_text())
fixes={'R03':('Zhao, Z. et al.','2025'),'R04':('Yang, X. et al.','2024'),'R09':('Bochkovskii, A. et al.','2024'),'R20':('Google','n.d.a'),'R21':('Google','n.d.b'),'R24':('Google','n.d.c'),'R18':('OpenStreetMap contributors','n.d.a'),'R23':('Fan, Z., Feng, C.-C. and Biljecki, F.','2025')}
for entry in references:
    if entry['id'] in fixes:entry['author'],entry['year']=fixes[entry['id']]
    if entry['id']=='R23':entry.update(url='https://doi.org/10.1016/j.compenvurbsys.2025.102253',role='Published London case study; corrects earlier Singapore description. Not a field check at the project sites.')
    if entry['id']=='R09':entry['role']='Monocular depth background; preprint 2024, published ICLR 2025; not executed.'
extra=[
('COLMAP','n.d.','Tutorial on structure from motion and multi view stereo','https://colmap.github.io/tutorial.html'),
('Althorp Estate','n.d.','Althorp official estate website','https://althorp.com/'),
('UNESCO World Heritage Centre','n.d.','Minaret and Archaeological Remains of Jam','https://whc.unesco.org/en/list/211/'),
('ISPRS','n.d.','2D Semantic Labeling Vaihingen data','https://www.isprs.org/resources/datasets/benchmarks/UrbanSemLab/2d-sem-label-vaihingen.aspx'),
('Wuhan University GPCV','n.d.','WHU Building Dataset','https://gpcv.whu.edu.cn/data/building_dataset.html'),
('Biljecki, F. and Ito, K.','2021','Street view imagery in urban analytics and GIS A review','https://doi.org/10.1016/j.landurbplan.2021.104217'),
('Environment Agency','2022a','LIDAR Composite Digital Surface Model Last Return 1m 2022','https://environment.data.gov.uk/dataset/9ba4d5ac-d596-445a-9056-dae3ddec0178'),
('Environment Agency','2022b','LIDAR Composite Digital Terrain Model 1m 2022','https://environment.data.gov.uk/dataset/13787b9a-26a4-4775-8523-806d13af58fc'),
('Environment Agency','2022c','LIDAR Composite Digital Surface Model First Return 1m 2022','https://environment.data.gov.uk/dataset/df4e3ec3-315e-48aa-aaaf-b5ae74d7b2bb'),
('Open-Meteo','n.d.','Elevation API using Copernicus DEM GLO-90','https://open-meteo.com/en/docs/elevation-api'),
('European Space Agency','n.d.','Copernicus Digital Elevation Model','https://doi.org/10.5270/ESA-c5d3d65'),
('Historic England','n.d.','Ditchley House Including Flanking Pavilions List Entry 1251422','https://historicengland.org.uk/listing/the-list/list-entry/1251422'),
('OpenStreetMap contributors','n.d.b','Simple 3D Buildings','https://wiki.openstreetmap.org/wiki/Simple_3D_Buildings'),
('Poly Haven','n.d.a','Tree Small 02 by Rico Cilliers','https://polyhaven.com/a/tree_small_02'),
('Poly Haven','n.d.b','Asset license','https://polyhaven.com/license'),
('Quaternius','n.d.','Stylized Nature MegaKit','https://quaternius.com/packs/stylizednaturemegakit.html'),
('UWE Bristol','2023','Guidance on drafting a Student Research Participant Information Sheet Version 2 April 2023',''),
('UWE Bristol','n.d.a','Research ethics','https://www.uwe.ac.uk/research/policies-and-standards/research-ethics'),
('UWE Bristol','n.d.b','Data Protection Guidance for UWE Bristol students','https://www.uwe.ac.uk/-/media/uwe/documents/research/student-research-data-protection-guidance.pdf'),
('Project records','2026','Satellite AI Fusion 3D source manifests validation records and screenshots 5 to 10 November 2026','')]
# R22 duplicates the literature review source; use the DOI reference just added.
references=[r for r in references if r['id']!='R22']
all_refs=[(r['author'],r['year'],r['title'],r['url']) for r in references]+extra
all_refs.sort(key=lambda r:(r[0].casefold(),r[1],r[2]))

D=Document();section=D.sections[0];section.page_width=Inches(8.27);section.page_height=Inches(11.69)
section.top_margin=section.bottom_margin=Inches(.88);section.left_margin=section.right_margin=Inches(.92);section.footer_distance=Inches(.35)
for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Caption','TOC 1','TOC 2']:
    if name not in D.styles:continue
    st=D.styles[name];st.font.name='Cambria';st.font.color.rgb=RGBColor(0,0,0)
normal=D.styles['Normal'];normal.font.size=Pt(11.5);normal.paragraph_format.line_spacing=1.17;normal.paragraph_format.space_after=Pt(7)
normal.paragraph_format.widow_control=True
for name,size in [('Title',26),('Subtitle',15),('Heading 1',17),('Heading 2',12.5),('Caption',9.5)]:
    st=D.styles[name];st.font.size=Pt(size);st.paragraph_format.keep_with_next=name!='Caption';st.paragraph_format.space_before=Pt(11 if name=='Heading 2' else 0);st.paragraph_format.space_after=Pt(8)
D.styles['Caption'].font.italic=False;D.styles['Caption'].font.bold=False;D.styles['Caption'].paragraph_format.line_spacing=1.05
footer=section.footer.paragraphs[0];footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');footer._p.append(field)
D.core_properties.title='Satellite Image to 3D Scene Reconstruction';D.core_properties.author='Houssam Machmech';D.core_properties.subject='Evidence aware reconstruction of buildings and vegetation';D.core_properties.author='Houssam Machmech';D.core_properties.keywords='satellite reconstruction roofs vegetation provenance'
nav=[];heading_n=0

def bookmark(p,name):
    global heading_n
    heading_n+=1;a=OxmlElement('w:bookmarkStart');a.set(qn('w:id'),str(heading_n));a.set(qn('w:name'),name);b=OxmlElement('w:bookmarkEnd');b.set(qn('w:id'),str(heading_n));p._p.insert(0,a);p._p.append(b)
def heading(title,level=1,newpage=False):
    p=D.add_heading(title,level);p.paragraph_format.page_break_before=newpage
    anchor='heading_'+str(len(nav)+1);bookmark(p,anchor);nav.append({'title':title,'level':level,'anchor':anchor});return p

def paragraph(text,style=None):return D.add_paragraph(text,style)
def hyperlink(p,label,url=None,anchor=None):
    link=OxmlElement('w:hyperlink')
    if anchor:link.set(qn('w:anchor'),anchor)
    else:link.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True))
    run=OxmlElement('w:r');properties=OxmlElement('w:rPr');color=OxmlElement('w:color');color.set(qn('w:val'),'203e57' if url else '000000');properties.append(color);run.append(properties);parts=label.split('\t')
    for i,part in enumerate(parts):
        if i:run.append(OxmlElement('w:tab'))
        text=OxmlElement('w:t');text.set(qn('xml:space'),'preserve');text.text=part;run.append(text)
    size=OxmlElement('w:sz');size.set(qn('w:val'),'20');properties.append(size)
    link.append(run);p._p.append(link)

def table(headers,rows,widths=None):
    t=D.add_table(rows=1,cols=len(headers));t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False
    total=6.43;widths=widths or [total/len(headers)]*len(headers)
    for col,width in zip(t.columns,widths):col.width=Inches(width)
    for row_index,row in enumerate([headers,*rows]):
        cells=t.rows[0].cells if row_index==0 else t.add_row().cells
        for i,(cell,value) in enumerate(zip(cells,row)):
            cell.width=Inches(widths[i]);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            cell.text=str(value);tcpr=cell._tc.get_or_add_tcPr();borders=OxmlElement('w:tcBorders')
            for edge in ['top','bottom','left','right']:
                node=OxmlElement('w:'+edge);node.set(qn('w:val'),'single');node.set(qn('w:sz'),'4');node.set(qn('w:color'),'D9D9D9');borders.append(node)
            tcpr.append(borders);shade=OxmlElement('w:shd');shade.set(qn('w:fill'),'E8EEF3' if row_index==0 else ('F7F8F9' if row_index%2==0 else 'FFFFFF'));tcpr.append(shade)
            margins=OxmlElement('w:tcMar')
            for edge in ['top','bottom','left','right']:
                node=OxmlElement('w:'+edge);node.set(qn('w:w'),'80');node.set(qn('w:type'),'dxa');margins.append(node)
            tcpr.append(margins)
            for p in cell.paragraphs:
                p.paragraph_format.space_before=Pt(1);p.paragraph_format.space_after=Pt(2);p.paragraph_format.line_spacing=1.08
                for r in p.runs:r.font.size=Pt(9.5);r.bold=row_index==0
        pr=cells[0]._tc.getparent().get_or_add_trPr();pr.append(OxmlElement('w:cantSplit'))
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    paragraph('');return t

# Cover page.
p=paragraph('Satellite Image to 3D Scene Reconstruction','Title');p.paragraph_format.space_before=Pt(100)
paragraph('Computational geometry and procedural reconstruction of buildings and vegetation','Subtitle')
paragraph('Project report')
paragraph('Student name  Houssam Machmech\nStudent ID  25058902\nProgramme  PGT project, module UFCF9Y-60-M\nSupervisor  Ramya Anandan')
paragraph('11 December 2026')
paragraph(f'Main report word count  {word_count:,}')
paragraph('Word count includes the abstract, chapters, main tables and figure captions. References and appendices are excluded.').runs[0].font.size=Pt(9.5)
# Abstract inserted before the contents.
abstract_blocks=blocks[:next(i for i,b in enumerate(blocks) if b==('h1','Chapter 1 Introduction'))]
for kind,value in abstract_blocks:
    if kind=='h1':heading(value,1,True)
    else:paragraph(value)
# Reserve deterministic TOC and figure/table lists. Populate after all headings exist.
D.add_page_break();toc_title=paragraph('Table of contents','Heading 1');toc_holder=paragraph('')
D.add_page_break();lists_title=paragraph('Figures and tables','Heading 1');list_holder=paragraph('')

fig_titles=[];table_titles=[]
start=next(i for i,b in enumerate(blocks) if b==('h1','Chapter 1 Introduction'))
for kind,value in blocks[start:]:
    if kind=='h1':heading(value,1,True)
    elif kind=='h2':heading(value,2)
    elif kind=='p':paragraph(value)
    elif value.startswith('[[FIG'):
        key=value.split()[1].rstrip(']');file,title,caption=FIGURES[key]
        p=paragraph('');p.paragraph_format.keep_with_next=True
        width=3.65 if key=='tree' else 6.43;p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        run=p.add_run();run.add_picture(str(OUT/file),width=Inches(width));run._r.xpath('.//wp:docPr')[0].set('descr',title+' '+caption)
        p=paragraph('','Caption');p.add_run(title+'. ').bold=True;p.add_run(caption);bookmark(p,'fig_'+key);fig_titles.append((title,'fig_'+key))
    elif value.startswith('[[TABLE'):
        key=value.split()[1].rstrip(']');title,headers,rows=TABLES[key]
        p=paragraph(title,'Caption');p.paragraph_format.keep_with_next=True;bookmark(p,'table_'+key);table_titles.append((title,'table_'+key))
        widths={'requirements':[2.35,4.08],'verification':[1.85,2.05,2.53],'coverage':[1.5,2.2,2.73],'approaches':[.85,1.05,1.15,1.0,1.2,1.18],'contribution':[1.05,2.05,3.33],'parameters':[1.7,2.35,2.38],'roof_numeric':[1.15,1.3,1.99,1.99],'synthetic':[1.0,.8,1.15,1.15,1.15,1.18],'tree_sensitivity':[.65,1.7,1.36,1.36,1.36],'locations':[1.5,.9,.6,.95,.68,1.8]}[key];t=table(headers,rows,widths)
        if key in ['approaches','synthetic','locations']:
            for row in t.rows:
                for cell in row.cells:
                    for pp in cell.paragraphs:
                        for rr in pp.runs:rr.font.size=Pt(9)

heading('Bibliography',1,True)
for author,year,title,url in all_refs:
    p=paragraph(f'{author} ({year}). {title}.')
    p.paragraph_format.line_spacing=1.06;p.paragraph_format.space_after=Pt(7)
    p.paragraph_format.left_indent=Inches(.18);p.paragraph_format.first_line_indent=Inches(-.18)
    for run in p.runs:run.font.size=Pt(10)
    if url:hyperlink(p,' '+url,url)
    elif author=='UWE Bristol':p.add_run(' Guidance supplied with the project.').font.size=Pt(10)
    elif author=='Project records':p.add_run(' Local evidence inventory in Appendix E.').font.size=Pt(10)
paragraph('Original sources checked in November 2026; comparative-method sources rechecked on 11 December 2026. Original acquisition dates and source hashes remain in the project records. Background references retained from the original registry do not imply that their models were executed.').runs[0].font.size=Pt(10)

heading('Appendix A Supervisor meeting record',1,True)
from copy import deepcopy
submitted_path=Path('/Users/houssammachmechh/Desktop/Satellite_AI_Fusion_3D_Project_Report_With_Research_Evidence.docx')
submitted=Document(submitted_path)
meeting_table=next(t for t in submitted.tables if t.cell(0,0).text=='Date' and 'Agreed actions' in t.cell(0,2).text)
paragraph('The following meeting records reproduce the dates, discussion points and agreed actions in the report supplied by the student. The original submitted document remains unchanged.')
D._body._body.insert(len(D._body._body)-1,deepcopy(meeting_table._tbl))
paragraph('Supervisor name  Ramya Anandan')
paragraph('Written feedback supplied on 11 December 2026 informed the research, methodology and evaluation revisions. It is separate from the two meetings.')

heading('Appendix B Ethical approval record',1,True)
paragraph('Student Ethical Review Record 14674 is supported by the application and submission acknowledgement supplied by the student. The acknowledgement does not state an approval decision. The record below preserves that distinction.')
table(['Record field','Evidence supplied'],[('Project title','Satellite Image to 3D Scene Reconstruction'),('Student','Houssam Machmech, student number 25058902'),('Supervisor','Ramya Anandan'),('Institutional unit','College of Arts, Technology and Environment; School of Computing and Creative Technologies'),('Level and module','PGT; UFCF9Y-60-M'),('Record reference','14674'),('Submission date','18 September 2026 reported by the student; verify against the original email header'),('Approval decision and date','Not stated in the supplied acknowledgement; insert the actual decision'),('Submitted scope','No human participants; Research Data Management Training completed'),('Changes to scope','Notify the supervisor; changed participant groups, protocols or duration may require updated review'),('Original supporting record','Insert the complete application copy and acknowledgement email; retain the separate approval decision when obtained')],[2.2,4.23])
p=paragraph('Original institutional record: ')
hyperlink(p,'UWE Student Ethical Review Record 14674','https://uweacuk.sharepoint.com/teams/RBI-StudentEthicalReviewRecord/_layouts/15/listform.aspx?PageType=4&ListId=8db69c45-78bc-4d0f-ac6b-6c6144ff8928&ID=14674')
paragraph('The application leaves several category fields as Select one. These entries remain unspecified and are not recoded as No. The April 2023 participant-information guidance remains supporting guidance rather than an approval record.')

heading('Appendix C Participant documentation checklist',1,True)
paragraph('For a proposed future participant evaluation, confirm each item against the approved protocol and current university templates. The completed evaluation reported in Chapter 6 contains no recruited participant results.')
table(['Document or content','Required preparation'],[
('Information sheet','Plain-language title; no UWE logo; invitation and reason for selection; project explanation and activities; duration; voluntary participation; withdrawal conditions; risks and benefits; publication; researcher and supervisor contacts; genuine approval details; concerns procedure; thanks.'),
('Privacy notice','Provide the research participant privacy notice alongside the information sheet. Specify data, purpose, approved access, secure storage, retention and withdrawal limits.'),
('Consent process','Use the approved consent form and retain its record. Supply the participant with the information sheet and signed consent copy.'),
('Data handling','Distinguish identifiable, pseudonymised and anonymised information. Specify any key, recording/transcription process, deletion and permitted disclosures.'),
('Review of guidance','The supplied version was issued April 2023 with review scheduled April 2024. Confirm current requirements before recruitment.')],[1.5,4.93])
paragraph('Source: UWE Bristol (2023), supplied Guidance on drafting a Student Research Participant Information Sheet. No researcher or supervisor contact, retention deadline or approval reference has been invented.')

heading('Appendix D Original sources and their implementation status',1,True)
paragraph('The original project source registry is preserved in docs/sources.json. The following audit distinguishes recorded inspiration from executed components. Bibliographic metadata is corrected where verified; no optional neural branch is credited as successful inference without a run record.')
original=json.loads((ROOT/'docs/sources.json').read_text())
for r in original:
    title=r['title'];role=r['role']
    if r['id']=='R23':role='Published 2025 London study; earlier Singapore description corrected. Motivation, not a coverage check at these sites.'
    if r['id']=='R03':role='Original reference corrected to arXiv 2501.12202. Optional adapter; no validated inference in evaluated runs.'
    if r['id']=='R14':role='Crossref confirms title, authors, 2026 publication and pages 14820–14833. Local procedural option does not reproduce iterative RGB-D completion; full publisher text not analysed here.'
    p=paragraph(f"{r['id']}  {title}");p.runs[0].bold=True;p.paragraph_format.keep_with_next=True
    paragraph(role).runs[0].font.size=Pt(10)
paragraph('Additional implemented-source references include Environment Agency DSM/DTM inputs and first-return canopy data, OpenStreetMap roof conventions, Poly Haven assets and licences, Historic England interpretation and UWE ethics guidance. Their roles are explained in the main chapters and bibliography.')

heading('Appendix E Reproducibility and evidence inventory',1,True)
paragraph('The following paths are relative to the project root. Preserved manifests describe the files and source code used for each historical experiment; the latest code is not retrospectively substituted into earlier records.')
table(['Evidence','Location'],[
('Initial workflow audit and offline check','outputs/workflow_review/ and docs/INITIAL_WORKFLOW_AUDIT.md'),('Coverage observations','outputs/workflow_review/maps_search_2026-11-06/ and outputs/famous_place_test_2026-11-09/'),('Althorp source and refinement','outputs/althorp_roof_refinement/ and docs/ALTHORP_LIDAR_REFINEMENT.md'),('Realistic tree preparation and checks','outputs/tree_realism/ and assets/trees/manifest.json'),('Ditchley preceding model','outputs/runs/20261109_ditchley_overhead/'),('Ditchley final roof model','outputs/runs/20261110_ditchley_roof_geometry/'),('Final validation and comparisons','outputs/roof_geometry_upgrade/'),('Revision experiments and current tests','outputs/dissertation_revision_2026-12-11/evaluation_results.json and tests_20261211.log'),('Reproducible evaluation script','scripts/evaluate_dissertation_20261211.py'),('Shared workflow documentation','docs/LOCATION_WORKFLOW.md and docs/ROOF_GEOMETRY_RECONSTRUCTION.md')],[2.05,4.38])
paragraph('Reproduce the Ditchley run in a new output directory after supplying the locally archived elevation inputs. The first-return raster is used for tree proposals, while roofs use the supplied last-return DSM.')
commands=""".venv/bin/python3 src/main.py \\
  --lat 51.8879 --lon -1.4344 \\
  --area-width-m 500 --area-height-m 500 \\
  --building-source osm --ai-object-detector none \\
  --lidar-dsm outputs/famous_place_test_2026-11-09/lidar/dsm.tif \\
  --lidar-dtm outputs/famous_place_test_2026-11-09/lidar/dtm.tif \\
  --lidar-canopy-dsm outputs/tree_realism/ditchley_canopy_dsm.tif \\
  --output-dir outputs/runs/my_new_ditchley_run

.venv/bin/python3 -m unittest discover -s tests -v"""
p=paragraph(commands);p.paragraph_format.line_spacing=1.0
for run in p.runs:run.font.name='Courier New';run.font.size=Pt(8.5)
paragraph('For a new image, provide its north-up reference, centre and physical extent. Current LiDAR loading requires aligned EPSG:27700 grids. Files used as independent future references must be excluded from fitting and parameter tuning.')

heading('Appendix F Required report elements',1,True)
table(['Required element','Report location'],[
('Title abstract and contents','Cover, Abstract and Table of contents'),('Context rationale problem and scope','Chapter 1'),('Aim objectives and report structure','Chapter 1'),('Research and user needs','Chapter 2'),('Proposed artefact and relation to aims','Chapter 3'),('Development methodology tools and rationale','Chapter 4'),('Ethics and sampling','Chapter 5'),('Artefact and approach evaluation','Chapter 6'),('Summary results achievement and remaining problem','Chapter 7'),('Bibliography','Bibliography'),('Supervisor meetings','Appendix A supplied meeting records'),('Ethical approval form','Appendix B submission record and approval status'),('Participant information guidance','Chapter 5 and Appendix C')],[3.45,2.98])
paragraph('The separate assessment specification should be used for the final criterion-by-criterion submission check. This matrix maps the supplied mandatory report structure; it does not reproduce an unseen marking rubric.')

from report_research_evidence import append_research_evidence
append_research_evidence(globals())

heading('Appendix I Evaluation protocol and retained records',1,True)
evaluation=json.loads((OUT/'evaluation_results.json').read_text())
paragraph('The revision experiment executes the unchanged roof-selection module on four idealised analytic families, five noise seeds per family and 2,000 new test coordinates per trial. Settings were declared in the script before execution; no parameter tuning follows these results. The same analytic families are available to the model, so this is controlled component verification rather than an independent real-world benchmark. Each family mean in Table 8 averages five trial metrics rather than pooling all points as independent buildings.')
trial_table=table(['Truth','Seed','Selected family','Bays','Plane RMSE m','Proposed RMSE m'],[(r['kind'].replace('_',' '),str(r['seed']),r['selected'],str(r['bays']) if r['bays'] else 'None',f"{r['baseline']['rmse_m']:.4f}",f"{r['proposed']['rmse_m']:.4f}") for r in evaluation['synthetic_runs']],[1.12,.48,1.24,.46,1.56,1.57])
for row in trial_table.rows:
    for cell in row.cells:
        for pp in cell.paragraphs:
            for rr in pp.runs:rr.font.size=Pt(9)
paragraph('Retained records: evaluation_results.json, tests_20261211.log and scripts/evaluate_dissertation_20261211.py. The script records its execution time and source hashes. Cap sensitivity holds the 541 proposals and reference mesh fixed. These experiments leave the historical November GLBs unchanged.')
index_path=OUT/'research_evidence_index.json';index=json.loads(index_path.read_text());index['compiled_on']='2026-12-11';index['revision_experiments']={'results':'outputs/dissertation_revision_2026-12-11_submitted_version/evaluation_results.json','script':'scripts/evaluate_dissertation_20261211.py','tests':'outputs/dissertation_revision_2026-12-11_submitted_version/tests_20261211.log','synthetic_reference':'independent analytic formula, not an external geographic dataset','external_benchmarks_executed':False};index_path.write_text(json.dumps(index,indent=2))

# Populate the static internal navigation with page numbers verified from render.
for item in nav:
    p=paragraph('');p.paragraph_format.space_after=Pt(2);p.paragraph_format.line_spacing=1.0
    p.paragraph_format.left_indent=Inches(.18 if item['level']==2 else 0)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(6.2),WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
    label=item['title'];page=PAGE_MAP.get(label,'—');hyperlink(p,label+'\t'+str(page),anchor=item['anchor'])
    for r in p.runs:r.font.size=Pt(10)
    # The runs are inside hyperlinks; set their explicit size as well.
    for r in p._p.xpath('.//w:r'):
        pr=r.find(qn('w:rPr'))
        if pr is None:pr=OxmlElement('w:rPr');r.insert(0,pr)
        sz=OxmlElement('w:sz');sz.set(qn('w:val'),'20');pr.append(sz)
    toc_holder._p.addprevious(p._p)
toc_holder._p.getparent().remove(toc_holder._p)
for title,anchor in [*fig_titles,*table_titles]:
    p=paragraph('');p.paragraph_format.space_after=Pt(9);page=PAGE_MAP.get(title,'—');hyperlink(p,title+'  '+str(page),anchor=anchor);list_holder._p.addprevious(p._p)
list_holder._p.getparent().remove(list_holder._p)
for style_name in ['Title','Subtitle']:
    for border in list(D.styles[style_name].element.xpath('.//w:pBdr')):border.getparent().remove(border)
    D.styles[style_name].font.underline=False
D.save(DEST)
(OUT/'navigation.json').write_text(json.dumps({'headings':nav,'figures':[t for t,_ in fig_titles],'tables':[t for t,_ in table_titles]},indent=2))
(OUT/'bibliography_registry.json').write_text(json.dumps(all_refs,indent=2))
print(json.dumps({'docx':str(DEST),'main_words':word_count,'references':len(all_refs),'headings':len(nav)},indent=2))
