"""Editable single-column Word layout distilled from the user-supplied PDF."""
from pathlib import Path
from datetime import datetime
import re,json,argparse,os
from docx import Document
from docx.shared import Mm,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH,WD_LINE_SPACING,WD_TAB_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from lxml import etree
from latex2mathml.converter import convert
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
XSL=Path(os.environ.get('MML2OMML_XSL','C:/Program Files/Microsoft Office/root/Office16/MML2OMML.XSL'))
TRANSFORM=etree.XSLT(etree.parse(str(XSL)))
WIDTH=164.48
EQ_PREFIX=''
INLINE_MT=[]

SYMBOLS={
    'lambda':'λ','pi':'π','tau':'τ','Delta':'Δ','Omega':'Ω','Pi':'Π','Xi':'Ξ',
    'delta':'δ','ell':'ℓ','alpha':'α','beta':'β','gamma':'γ','theta':'θ','eta':'η',
    'times':'×','cdot':'·','leq':'≤','geq':'≥','le':'≤','ge':'≥','ne':'≠',
    'in':'∈','notin':'∉','subseteq':'⊆','cap':'∩','cup':'∪','emptyset':'∅',
    'varnothing':'∅','lceil':'⌈','rceil':'⌉','rightarrow':'→','leftarrow':'←',
    'Vert':'‖','ast':'*','quad':'  ','qquad':'    ','pm':'±',
    'exists':'∃','forall':'∀','neg':'¬','land':'∧','lor':'∨','infty':'∞','partial':'∂',
}
ROMAN_COMMANDS={'mathrm','text','operatorname','max','min','log'}


def needs_mathtype(latex):
    """Long or structurally complex inline formulae use genuine MathType OLE."""
    structural=('\\frac','\\sum','\\mathcal','\\varnothing','\\exists','\\subseteq','\\Vert')
    # Short inline max/min/ceiling expressions remain ordinary Times New Roman
    # with true scripts; MathType is reserved for long or structural objects.
    return len(latex)>60 or any(token in latex for token in structural)


def _plain_tokens(latex,index,italic,script=None,one=False):
    """Recursively flatten simple LaTeX while preserving Roman groups and scripts."""
    tokens=[]
    while index<len(latex):
        ch=latex[index]
        if ch=='}':
            return tokens,index+1
        if ch=='{':
            inner,index=_plain_tokens(latex,index+1,italic,script)
            tokens.extend(inner)
            if one:return tokens,index
            continue
        if ch in '_^':
            next_script='subscript' if ch=='_' else 'superscript'
            index+=1
            if index>=len(latex):raise ValueError(f'Missing script in {latex}')
            if latex[index]=='{':
                inner,index=_plain_tokens(latex,index+1,italic,next_script)
            else:
                inner,index=_plain_tokens(latex,index,italic,next_script,one=True)
            tokens.extend(inner)
            if one:return tokens,index
            continue
        if ch=='\\':
            match=re.match(r'\\([A-Za-z]+|.)',latex[index:])
            if not match:raise ValueError(f'Invalid LaTeX command at {latex[index:]}')
            command=match.group(1);nxt=index+len(match.group(0))
            if command in ('left','right','mathcal','mathbb','mathbf'):
                index=nxt
                if one:return tokens,index
                continue
            if command in (' ', ',', ';', ':'):
                tokens.append((' ',False,script));index=nxt
                if one:return tokens,index
                continue
            if command in ('{', '}'):
                tokens.append((command,False,script));index=nxt
                if one:return tokens,index
                continue
            if command in ('max','min','operatorname') and nxt<len(latex) and latex[nxt]=='{':
                inner,index=_plain_tokens(latex,nxt+1,False,script)
                tokens.extend(inner)
                if one:return tokens,index
                continue
            if command in ROMAN_COMMANDS and nxt<len(latex) and latex[nxt]=='{':
                inner,index=_plain_tokens(latex,nxt+1,False,script)
                tokens.extend(inner)
                if one:return tokens,index
                continue
            if command in ('max','min'):
                tokens.append((command,False,script));index=nxt
                if one:return tokens,index
                continue
            if command in SYMBOLS:
                value=SYMBOLS[command]
                is_italic=italic and command in ('lambda','pi','tau','Delta','Omega','Pi','Xi','delta','ell','alpha','beta','gamma','theta')
                tokens.append((value,is_italic,script));index=nxt
                if one:return tokens,index
                continue
            raise ValueError(f'Unsupported plain-math command: {command} in {latex}')
        tokens.append((ch,italic and ch.isalpha(),script));index+=1
        if one:return tokens,index
    return tokens,index


def plain_math(p,latex,size=None,in_code=False):
    """Simple variables become ordinary Times New Roman runs with real scripts."""
    tokens,end=_plain_tokens(latex,0,not in_code)
    if end!=len(latex):raise ValueError(f'Unbalanced plain math in {latex}')
    for value,is_italic,script in tokens:
        if not value:continue
        run=p.add_run(value);run.font.name='Times New Roman'
        run._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'Times New Roman')
        if size:run.font.size=Pt(size)
        run.italic=is_italic and not in_code
        if script:
            run.font.subscript=script=='subscript';run.font.superscript=script=='superscript'


def mathtype_placeholder(p,latex,size):
    token=f'MTINLINE{len(INLINE_MT)+1:04d}'
    INLINE_MT.append({'token':token,'latex':latex,'requested_size_pt':size})
    run=p.add_run(token)
    if size:run.font.size=Pt(size)
    return run

def math(latex,size=8.5):
    root=TRANSFORM(etree.fromstring(convert(latex).encode())).getroot()
    for run in root.iter(qn('m:r')):
        pr=run.find(qn('w:rPr'))
        if pr is None:
            pr=OxmlElement('w:rPr');run.insert(1 if len(run) and run[0].tag==qn('m:rPr') else 0,pr)
        fonts=OxmlElement('w:rFonts');fonts.set(qn('w:ascii'),'Cambria Math');fonts.set(qn('w:hAnsi'),'Cambria Math');pr.insert(0,fonts)
        for tag in ['sz','szCs']:
            e=OxmlElement('w:'+tag);e.set(qn('w:val'),str(round(size*2)));pr.append(e)
    return root
def hyperlink(p,label,url,size=None):
    """Retain the visible source locator and a genuine external Word link."""
    link=OxmlElement('w:hyperlink')
    link.set(qn('r:id'),p.part.relate_to(url,RT.HYPERLINK,is_external=True))
    link.set(qn('w:history'),'1')
    run=OxmlElement('w:r');pr=OxmlElement('w:rPr')
    fonts=OxmlElement('w:rFonts');fonts.set(qn('w:ascii'),'Times New Roman');fonts.set(qn('w:hAnsi'),'Times New Roman');pr.append(fonts)
    color=OxmlElement('w:color');color.set(qn('w:val'),'000000');pr.append(color)
    if size is not None:
        for name in ['sz','szCs']:
            element=OxmlElement('w:'+name);element.set(qn('w:val'),str(round(size*2)));pr.append(element)
    run.append(pr);t=OxmlElement('w:t');t.text=label;run.append(t);link.append(run);p._p.append(link)

def text(p,value,size=None,in_code=False):
    # Parse links before prose emphasis so URL underscores remain literal.
    tokens=r'(\[[^\]]+\]\(https?://[^)]+\)|https?://[^\s<>]+|\$[^$]+\$|\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)'
    for part in re.split(tokens,value):
        if not part:continue
        mdlink=re.fullmatch(r'\[([^\]]+)\]\((https?://[^)]+)\)',part)
        if mdlink:hyperlink(p,mdlink.group(1),mdlink.group(2),size);continue
        if part.startswith(('https://','http://')):
            target=part.rstrip('.,;!?')
            # Do not make a sentence's unmatched closing parenthesis clickable.
            while target.endswith(')') and target.count(')')>target.count('('):target=target[:-1]
            hyperlink(p,target,target,size)
            if len(target)<len(part):p.add_run(part[len(target):])
            continue
        if part.startswith('$'):
            latex=part[1:-1]
            if not in_code and needs_mathtype(latex):mathtype_placeholder(p,latex,size)
            else:plain_math(p,latex,size,in_code=False)
            continue
        bold=part.startswith('**');italic=part.startswith('*') and not bold
        label=part[2:-2] if bold else part[1:-1] if italic or part.startswith('`') else part
        r=p.add_run(label);r.bold=bold;r.italic=italic
        if size:r.font.size=Pt(size)
        if in_code:
            r.font.name='Times New Roman';r._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'Times New Roman')

def border(p,side='bottom',size=3):
    pr=p._p.get_or_add_pPr();b=pr.find(qn('w:pBdr'))
    if b is None:b=OxmlElement('w:pBdr');pr.append(b)
    e=OxmlElement('w:'+side);e.set(qn('w:val'),'single');e.set(qn('w:sz'),str(size));e.set(qn('w:color'),'000000');e.set(qn('w:space'),'3');b.append(e)

def table_borders(t,three=True):
    pr=t._tbl.tblPr;b=OxmlElement('w:tblBorders')
    for side in ['top','left','bottom','right','insideH','insideV']:
        e=OxmlElement('w:'+side);e.set(qn('w:val'),'single' if three and side in ['top','bottom'] else 'nil');e.set(qn('w:sz'),'12' if side in ['top','bottom'] else '3');e.set(qn('w:color'),'000000');b.append(e)
    pr.append(b)

def compact(p,size=7.3,after=0):
    p.paragraph_format.first_line_indent=Pt(0);p.paragraph_format.space_after=Pt(after)
    p.paragraph_format.space_before=Pt(0);p.paragraph_format.line_spacing=1.0
    for r in p.runs:r.font.size=Pt(size)

def cell_padding(cell,vertical=20,horizontal=50):
    pr=cell._tc.get_or_add_tcPr();m=OxmlElement('w:tcMar')
    for side,value in [('top',vertical),('bottom',vertical),('left',horizontal),('right',horizontal)]:
        e=OxmlElement('w:'+side);e.set(qn('w:w'),str(value));e.set(qn('w:type'),'dxa');m.append(e)
    pr.append(m)

def setup():
    d=Document();s=d.sections[0];s.page_width=Mm(192);s.page_height=Mm(262)
    s.left_margin=s.right_margin=Mm(13.76);s.top_margin=Mm(18.3);s.bottom_margin=Mm(19.5)
    s.header_distance=Mm(11.4);s.footer_distance=Mm(10.4);s.different_first_page_header_footer=True
    for name in ['Normal','Title','Subtitle','Heading 1','Heading 2','Heading 3','Caption']:
        style=d.styles[name];style.font.name='Times New Roman';style.font.color.rgb=RGBColor(0,0,0)
        fonts=style.element.get_or_add_rPr().get_or_add_rFonts()
        for a in ['ascii','hAnsi']:fonts.set(qn('w:'+a),'Times New Roman')
        fonts.set(qn('w:eastAsia'),'宋体')
        for attr in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:
            if qn('w:'+attr) in fonts.attrib:del fonts.attrib[qn('w:'+attr)]
        style.paragraph_format.space_after=Pt(0)
        for e in list(style.element.iter(qn('w:pBdr'))):e.getparent().remove(e)
    n=d.styles['Normal'];n.font.size=Pt(8.5);n.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    n.paragraph_format.first_line_indent=Mm(4.22);n.paragraph_format.line_spacing=1.0;n.paragraph_format.line_spacing_rule=WD_LINE_SPACING.SINGLE
    n.paragraph_format.widow_control=True
    for name,size,bold,italic in [('Title',13.45,False,False),('Heading 1',8.5,True,False),('Heading 2',8.5,False,True),('Heading 3',8.5,False,True)]:
        st=d.styles[name];st.font.size=Pt(size);st.font.bold=bold;st.font.italic=italic
        st.paragraph_format.first_line_indent=Pt(0);st.paragraph_format.alignment=WD_ALIGN_PARAGRAPH.LEFT
        st.paragraph_format.space_before=Pt(7 if name!='Title' else 10);st.paragraph_format.space_after=Pt(3)
        st.paragraph_format.line_spacing=1.0;st.paragraph_format.keep_with_next=True
    d.styles['Caption'].font.size=Pt(7.3);d.styles['Caption'].paragraph_format.first_line_indent=Pt(0)
    d.styles['Caption'].paragraph_format.line_spacing=1.0
    d.styles['Caption'].paragraph_format.alignment=WD_ALIGN_PARAGRAPH.CENTER
    d.styles['Header'].paragraph_format.tab_stops.clear_all()
    p=s.header.paragraphs[0];compact(p,6.38);p.alignment=WD_ALIGN_PARAGRAPH.LEFT;p.paragraph_format.tab_stops.add_tab_stop(Mm(WIDTH),WD_TAB_ALIGNMENT.RIGHT)
    r=p.add_run('Xiong and Zhang\tAirport turnaround simulation');r.italic=True;r.font.size=Pt(6.38)
    f=s.footer.paragraphs[0];compact(f,6.38);f.alignment=WD_ALIGN_PARAGRAPH.CENTER
    field=OxmlElement('w:fldSimple');field.set(qn('w:instr'),'PAGE');f._p.append(field)
    d.core_properties.author='Aoxin Xiong; Wei Zhang';d.core_properties.subject='Research manuscript in the supplied journal article format'
    d.core_properties.last_modified_by='Aoxin Xiong; Wei Zhang'
    d.core_properties.created=datetime(2026,11,25);d.core_properties.modified=datetime(2026,11,26)
    settings=d.settings.element;u=OxmlElement('w:updateFields');u.set(qn('w:val'),'true');settings.append(u)
    return d

def front(d,source):
    title=source[0][2:].strip();d.core_properties.title=title
    p=d.add_paragraph();compact(p,7.2,3);p.alignment=WD_ALIGN_PARAGRAPH.LEFT;p.add_run('Simulation Modelling Practice and Theory').italic=True
    p=d.add_paragraph(title,style='Title')
    p=d.add_paragraph('Aoxin Xiong a, Wei Zhang b,c,*');compact(p,10.56,4);p.alignment=WD_ALIGN_PARAGRAPH.LEFT
    affils=['a College of Safety Science and Engineering, Civil Aviation University of China, No. 2898 Jinbei Road, Dongli District, Tianjin 300300, China',
            'b Institute of Science and Technology Innovation, Civil Aviation University of China, No. 2898 Jinbei Road, Dongli District, Tianjin 300300, China',
            'c Aviation Ground Special Equipment Research Base, Civil Aviation University of China, No. 2898 Jinbei Road, Dongli District, Tianjin 300300, China']
    for j,aff in enumerate(affils):
        p=d.add_paragraph(aff);compact(p,6.8,0 if j<2 else 2);p.runs[0].italic=True
    p=d.add_paragraph('*Corresponding author. E-mail: weizhang@cauc.edu.cn');compact(p,6.8,8);p.alignment=WD_ALIGN_PARAGRAPH.LEFT
    a=source.index('## Abstract');k=next(i for i,x in enumerate(source) if x.startswith('Keywords:'))
    abstract=' '.join(x.strip() for x in source[a+1:k] if x.strip());keywords=source[k].split(':',1)[1].strip().split(';')
    t=d.add_table(rows=1,cols=3);t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False;table_borders(t,False)
    for column,cell,w in zip(t.columns,t.rows[0].cells,[47.05,9.03,108.4]):column.width=Mm(w);cell.width=Mm(w);cell_padding(cell,0,0);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP
    for cell,label in [(t.cell(0,0),'A R T I C L E   I N F O'),(t.cell(0,2),'A B S T R A C T')]:
        p=cell.paragraphs[0];text(p,label,8.0);compact(p,8.0,0);border(p)
    p=t.cell(0,0).add_paragraph();text(p,'Keywords:',7.3);compact(p,7.3)
    for word in keywords:p=t.cell(0,0).add_paragraph();text(p,word.strip(),7.3);compact(p,7.3)
    p=t.cell(0,2).add_paragraph();text(p,abstract,7.6);compact(p,7.6);p.alignment=WD_ALIGN_PARAGRAPH.JUSTIFY
    trpr=t.rows[0]._tr.get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
    p=d.add_paragraph();compact(p,2,0)
    return k+1

def data_table(d,lines):
    records=[[x.strip() for x in line.strip('|').split('|')] for line in lines]
    separators=next((r for r in records if all(re.fullmatch(r':?-+:?',x.replace(' ','')) for x in r)),None)
    records=[r for r in records if not all(re.fullmatch(r':?-+:?',x.replace(' ','')) for x in r)]
    cols=len(records[0]);t=d.add_table(rows=0,cols=cols);t.alignment=WD_TABLE_ALIGNMENT.CENTER;t.autofit=False;table_borders(t)
    numeric=[all(re.fullmatch(r'[\[+\-\u2212\d][\d\s.,+\-\u2212\u2013eE%/\[\]]*',r[c]) for r in records[1:]) for c in range(cols)]
    weights=[max(8,min(35,max(len(r[c]) for r in records)))**.65 for c in range(cols)];widths=[WIDTH*w/sum(weights) for w in weights]
    for column,w in zip(t.columns,widths):column.width=Mm(w)
    for i,row in enumerate(records):
        cells=t.add_row().cells
        for c,cell in enumerate(cells):
            cell.width=Mm(widths[c]);cell_padding(cell);cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p=cell.paragraphs[0];compact(p,7.2,0);text(p,row[c],7.2)
            # Keep the header with at least two body rows when a table begins;
            # otherwise a single numeric row can be stranded at the page foot.
            p.paragraph_format.keep_with_next=i<min(2,len(records)-1)
            p.alignment=WD_ALIGN_PARAGRAPH.LEFT
            rule=separators[c].replace(' ','') if separators else ''
            if rule.startswith(':') and rule.endswith(':'):p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            elif rule.endswith(':') or (i>0 and numeric[c] and not rule.startswith(':')):p.alignment=WD_ALIGN_PARAGRAPH.RIGHT
            if i==0:
                pr=cell._tc.get_or_add_tcPr();b=OxmlElement('w:tcBorders');e=OxmlElement('w:bottom');e.set(qn('w:val'),'single');e.set(qn('w:sz'),'6');b.append(e);pr.append(b)
        trpr=cells[0]._tc.getparent().get_or_add_trPr();trpr.append(OxmlElement('w:cantSplit'))
        if i==0:trpr.append(OxmlElement('w:tblHeader'))
    d.add_paragraph().paragraph_format.space_after=Pt(1)

def caption(d,label,rest):
    p=d.add_paragraph(style='Caption');p.paragraph_format.space_before=Pt(2);p.paragraph_format.space_after=Pt(3)
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_together=True
    r=p.add_run(label);r.bold=True;text(p,rest,7.3);return p

def build(source,output):
    INLINE_MT.clear()
    lines=source.read_text(encoding='utf8').splitlines()
    d=setup();i=front(d,lines);equations=0;figures=0;tables=0
    while i<len(lines):
        line=lines[i].strip();i+=1
        if not line:continue
        if '@@' in line:raise ValueError('Unresolved manuscript token')
        if line.startswith('$$'):
            equations+=1;latex=line[2:-2] if line.endswith('$$') else line[2:]
            if not line.endswith('$$'):
                while i<len(lines) and '$$' not in lines[i]:latex+=' '+lines[i];i+=1
                latex+=' '+lines[i].split('$$')[0];i+=1
            t=d.add_table(rows=1,cols=3);t.autofit=False;table_borders(t,False)
            for column,cell,w in zip(t.columns,t.rows[0].cells,[12,WIDTH-24,12]):column.width=Mm(w);cell.width=Mm(w);cell_padding(cell,30,0)
            p=t.cell(0,1).paragraphs[0];compact(p,9);p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p._p.append(math(latex))
            p=t.cell(0,2).paragraphs[0];compact(p,8.5);p.alignment=WD_ALIGN_PARAGRAPH.RIGHT;p.add_run(f'({EQ_PREFIX}{equations})');continue
        if line.startswith('|'):
            block=[line]
            while i<len(lines) and lines[i].strip().startswith('|'):block.append(lines[i].strip());i+=1
            data_table(d,block);tables+=1;continue
        image=re.fullmatch(r'!\[(.*?)\]\((.*?)\)',line)
        if image:
            path=(source.parent/image.group(2)).resolve()
            with Image.open(path) as im:w,h=im.size
            width=155.0
            p=d.add_paragraph();compact(p,1);p.alignment=WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.keep_with_next=True
            p.paragraph_format.space_before=Pt(2);p.paragraph_format.space_after=Pt(1)
            pic=p.add_run().add_picture(str(path),width=Mm(width));pic._inline.docPr.set('descr',image.group(1))
            c=image.group(1);match=re.match(r'((?:Fig\.|Figure)\s+\d+\.)\s*(.*)',c)
            caption(d,match.group(1)+' ',match.group(2)) if match else caption(d,'',c)
            figures+=1;continue
        head=re.match(r'^(#{2,4})\s+(.+)',line)
        if head:
            d.add_paragraph(head.group(2),style=f'Heading {min(len(head.group(1))-1,3)}');continue
        cap=re.match(r'^(Table\s+S?\d+)\.\s*(.*)',line)
        if cap:
            p=caption(d,cap.group(1)+'. ',cap.group(2));p.paragraph_format.keep_with_next=True;p.paragraph_format.space_after=Pt(3);continue
        algorithm=re.match(r'^(Algorithm\s+\d+)[.:]\s*(.*)',line)
        if algorithm:
            p=caption(d,algorithm.group(1)+': ',algorithm.group(2));border(p,'top');border(p,'bottom');p.paragraph_format.keep_with_next=True;continue
        if line.startswith('```'):
            block=[]
            while i<len(lines) and not lines[i].strip().startswith('```'):block.append(lines[i]);i+=1
            i+=1
            for n,row in enumerate(block):
                p=d.add_paragraph();compact(p,7.2,0);p.paragraph_format.keep_with_next=n<len(block)-1
                expanded=row.expandtabs(4).replace('\u2003','    ')
                indent=len(expanded)-len(expanded.lstrip(' '))
                p.paragraph_format.left_indent=Mm(7+5*(indent//4))
                p.paragraph_format.first_line_indent=Mm(-7)
                p.paragraph_format.line_spacing=Pt(8.6);p.paragraph_format.line_spacing_rule=WD_LINE_SPACING.EXACTLY
                text(p,expanded.lstrip(' '),7.2,in_code=True)
                for run in p.runs:
                    run.font.name='Times New Roman'
                    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'),'Times New Roman')
                if n==len(block)-1:border(p,'bottom')
            continue
        reference=bool(re.match(r'^\[\d+\]',line))
        p=d.add_paragraph();text(p,line,7.0 if reference else None)
        if reference:
            compact(p,7.0,0.5);p.paragraph_format.left_indent=Mm(5);p.paragraph_format.first_line_indent=Mm(-5)
            p.alignment=WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.keep_together=True
    output.parent.mkdir(parents=True,exist_ok=True);d.save(output)
    report=dict(source=source.name,document=output.name,body_font='Times New Roman 8.5 pt; SIMPAT template layout',page_mm=[192,262],side_margins_mm=13.76,
        display_equations=equations,native_display_omml_pending_mathType=sum(1 for _ in d.element.iter(qn('m:oMath'))),inline_mathtype=INLINE_MT.copy(),plain_math_policy='Single variables and short expressions use Times New Roman runs with true subscripts/superscripts; long or structural inline formulae use MathType OLE placeholders; pseudocode uses Times New Roman',data_tables=tables,figures=figures,
        user_reference='Manuscript_M21_SIMPAT_Template.docx; M21 full-text editorial polish with single-document integration, real-run figures and repair-scaling evidence',intentional_adaptations=['No publisher logo, DOI, volume, acceptance or copyright metadata','8.5pt Times New Roman fallback for unavailable Charis SIL','Numbered display OMML converted to MathType by verified donor transplantation','Centered table and figure captions','Single-spaced body, tables, captions and pseudocode','155 mm print-width figure insertion','Numeric table entries align right; explicit Markdown alignment retained'],
        runtime='Managed dependency loader unavailable; explicit Windows python-docx, installed Office math transform, LibreOffice/PyMuPDF render fallback')
    output.with_suffix('.build.json').write_text(json.dumps(report,indent=2),encoding='utf8');print(json.dumps(report,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();build(a.source,a.output)
