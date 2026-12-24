"""Restyle only the cover with the credited external Althorp photograph."""
import argparse
from io import BytesIO
from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree


def body_after_abstract(document):
    children=list(document.element.body)
    start=next(i for i,e in enumerate(children) if e.tag==qn('w:p') and ''.join(e.xpath('.//w:t/text()'))=='Abstract')
    return [etree.tostring(e) for e in children[start:]],children[start]


def redesign(source,destination):
    doc=Document(source)
    original,abstract=body_after_abstract(doc)
    photo=(Path(__file__).resolve().parents[1]/'docs/reports/cover_althorp_house.jpg').read_bytes()
    # Only remove cover elements before the original Abstract paragraph.
    for element in list(doc.element.body):
        if element is abstract:break
        doc.element.body.remove(element)

    def para(text='',style=None,size=12,bold=False,color='000000',before=0,after=0,font='Cambria'):
        p=doc.add_paragraph(style=style)
        abstract.addprevious(p._p)
        pf=p.paragraph_format;pf.space_before=Pt(before);pf.space_after=Pt(after)
        pf.line_spacing=1.08;pf.keep_with_next=False;pf.keep_together=True
        pf.page_break_before=False
        # Clear inherited title rules on this paragraph without restyling the body.
        borders=OxmlElement('w:pBdr');bottom=OxmlElement('w:bottom');bottom.set(qn('w:val'),'nil');borders.append(bottom);p._p.get_or_add_pPr().append(borders)
        if text:
            r=p.add_run(text);r.font.name=font;r.font.size=Pt(size);r.font.bold=bold;r.font.color.rgb=RGBColor.from_string(color)
            r.font.italic=False
        return p

    p=para('POSTGRADUATE PROJECT REPORT',size=9.5,bold=True,color='1D615A',before=20,after=18,font='Arial')
    spacing=OxmlElement('w:spacing');spacing.set(qn('w:val'),'24');p.runs[0]._r.get_or_add_rPr().append(spacing)
    # A cover-only floating logo leaves the existing text flow untouched.
    logo=Path(__file__).resolve().parents[1]/'docs/reports/uwe_bristol_logo.png'
    shape=p.add_run().add_picture(str(logo),width=Inches(1.58))
    inline=shape._inline
    anchor=OxmlElement('wp:anchor')
    for key,value in {'distT':'0','distB':'0','distL':'0','distR':'0','simplePos':'0','relativeHeight':'251658240','behindDoc':'0','locked':'0','layoutInCell':'1','allowOverlap':'1'}.items():anchor.set(key,value)
    simple=OxmlElement('wp:simplePos');simple.set('x','0');simple.set('y','0');anchor.append(simple)
    for direction,offset in [('H',6.0),('V',0.0)]:
        pos=OxmlElement('wp:position'+direction);pos.set('relativeFrom','page')
        val=OxmlElement('wp:posOffset');val.text=str(int(Inches(offset)));pos.append(val);anchor.append(pos)
    anchor.append(inline.find(qn('wp:extent')))
    anchor.append(OxmlElement('wp:wrapNone'))
    prop=inline.find(qn('wp:docPr'));prop.set('descr','Official UWE Bristol logo, sourced from uwe.ac.uk');anchor.append(prop)
    frame=inline.find(qn('wp:cNvGraphicFramePr'))
    if frame is not None:anchor.append(frame)
    anchor.append(inline.find(qn('a:graphic')))
    inline.getparent().replace(inline,anchor)

    para('Satellite Image to 3D\nScene Reconstruction',style='Title',size=31,bold=True,after=14)
    para('Computational geometry and procedural reconstruction\nof buildings and vegetation',size=13.5,color='465C62',after=27)
    table=doc.add_table(rows=1,cols=2)
    abstract.addprevious(table._tbl);table.autofit=False
    for cell in table.rows[0].cells:cell.width=Inches(3.215)
    sources=[(BytesIO(photo),'REFERENCE PHOTOGRAPH','Althorp House photographed by Daderot; cover reference only',{'l':'10000','r':'10000'}),
             (str(Path(__file__).resolve().parents[1]/'docs/reports/cover_althorp_outcome.png'),'3D RECONSTRUCTION','Actual Althorp procedural reconstruction output; inferred details',{'l':'67334','t':'17341','b':'19798'})]
    for cell,(source,label,alt,crop) in zip(table.rows[0].cells,sources):
        p=cell.paragraphs[0];p.paragraph_format.space_after=Pt(7)
        r=p.add_run(label);r.font.name='Arial';r.font.size=Pt(9);r.font.bold=True;r.font.color.rgb=RGBColor.from_string('1D615A')
        p=cell.add_paragraph();p.paragraph_format.space_after=Pt(0)
        shape=p.add_run().add_picture(source,width=Inches(3.10),height=Inches(2.36))
        shape._inline.xpath('.//wp:docPr')[0].set('descr',alt)
        fill=shape._inline.xpath('.//pic:blipFill')[0]
        rect=OxmlElement('a:srcRect')
        for key,value in crop.items():rect.set(key,value)
        fill.insert(1,rect)
        tcPr=cell._tc.get_or_add_tcPr();margins=OxmlElement('w:tcMar')
        for side in ['top','left','bottom','right']:
            margin=OxmlElement('w:'+side);margin.set(qn('w:w'),'0');margin.set(qn('w:type'),'dxa');margins.append(margin)
        tcPr.append(margins)
    para('Althorp House: reference photograph and reconstructed outcome',size=9,color='465C62',before=8,after=3,font='Arial')
    credit=para(after=22)
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    link=OxmlElement('w:hyperlink');link.set(qn('r:id'),credit.part.relate_to('https://commons.wikimedia.org/wiki/File:Althorp_House_-_Northamptonshire,_England_-_DSC09297.jpg',RT.HYPERLINK,is_external=True))
    run=OxmlElement('w:r');pr=OxmlElement('w:rPr')
    font=OxmlElement('w:rFonts');font.set(qn('w:ascii'),'Arial');font.set(qn('w:hAnsi'),'Arial');pr.append(font)
    size=OxmlElement('w:sz');size.set(qn('w:val'),'16');pr.append(size)
    colour=OxmlElement('w:color');colour.set(qn('w:val'),'607176');pr.append(colour)
    run.append(pr);label=OxmlElement('w:t');label.text='Cover photograph: Daderot / Wikimedia Commons. CC0 1.0.';run.append(label);link.append(run);credit._p.append(link)
    para('Houssam Machmech',size=20,bold=True,color='1D615A',after=13)
    p=para(size=11)
    fields=[('Student number','25058902'),('Project module','UFCF9Y-60-M'),('Supervisor','Ramya Anandan')]
    p.paragraph_format.tab_stops.add_tab_stop(Inches(1.4))
    for i,(label,value) in enumerate(fields):
        if i:p.add_run('\n')
        a=p.add_run(label+'\t');a.font.name='Arial';a.font.size=Pt(10);a.font.color.rgb=RGBColor.from_string('607176')
        b=p.add_run(value);b.font.name='Arial';b.font.size=Pt(11);b.font.color.rgb=RGBColor.from_string('142B34')
    p.paragraph_format.line_spacing=1.55
    para('University of the West of England, Bristol',size=10,color='607176',before=25,font='Arial')
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True);doc.save(destination)
    restored=Document(destination);after,_=body_after_abstract(restored)
    assert after==original,'Content after the cover changed'
    print(f'Created {destination}; all XML from Abstract onward is unchanged')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();redesign(args.input,args.output)
