"""Rebuild the expert worksheet in docs; optional dependency: python-docx."""
from pathlib import Path
import sys
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT

sys.stdout.reconfigure(encoding='utf-8')
root = Path(__file__).resolve().parents[1]
out = root / 'docs' / 'XPS专家分峰经验采集_示例与填写模板.docx'
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Inches(8.5), Inches(11)
sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Inches(1)
sec.header_distance = sec.footer_distance = Inches(.45)

for name in ['Normal', 'Title', 'Heading 1', 'Heading 2', 'Caption', 'Header', 'Footer']:
    st = doc.styles[name]
    st.font.name = 'Times New Roman'
    st.font.color.rgb = RGBColor(0,0,0)
    rf = st.element.get_or_add_rPr().get_or_add_rFonts()
    for key in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:
        rf.attrib.pop(qn('w:'+key), None)
    rf.set(qn('w:eastAsia'), 'SimSun')
    st.paragraph_format.line_spacing = 1.1
    st.paragraph_format.space_after = Pt(6)
doc.styles['Normal'].font.size = Pt(12)
doc.styles['Title'].font.size = Pt(18)
doc.styles['Title'].paragraph_format.space_after = Pt(12)
doc.styles['Heading 1'].font.size = Pt(15)
doc.styles['Heading 1'].paragraph_format.space_before = Pt(12)
doc.styles['Heading 2'].font.size = Pt(12)
doc.styles['Heading 2'].paragraph_format.space_before = Pt(8)
for n in ['Heading 1','Heading 2']:
    doc.styles[n].paragraph_format.keep_with_next = True
for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
    border.set(qn('w:val'), 'nil')

hp = sec.header.paragraphs[0]
hp.text = '材料表征协同解析工作台'
hp.runs[0].font.size = Pt(9)
hp.runs[0].font.color.rgb = RGBColor.from_string('666666')
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
fp.add_run('XPS 专家经验采集    ')
field = OxmlElement('w:fldSimple'); field.set(qn('w:instr'), 'PAGE'); fp._p.append(field)
for r in fp.runs: r.font.size = Pt(9)

def p(text, bold=False, small=False):
    x = doc.add_paragraph()
    r=x.add_run(text); r.bold=bold
    if small: r.font.size=Pt(10)
    return x

def h(text): doc.add_heading(text, 2)

def table(headers, rows, widths):
    t=doc.add_table(rows=1, cols=len(headers)); t.alignment=WD_TABLE_ALIGNMENT.CENTER
    t.autofit=False
    for c,w in zip(t.columns,widths): c.width=Inches(w)
    for c,v in zip(t.rows[0].cells,headers): c.text=v
    repeat=OxmlElement('w:tblHeader'); t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for vals in rows:
        for c,v in zip(t.add_row().cells,vals): c.text=v
    for i,row in enumerate(t.rows):
        trpr=row._tr.get_or_add_trPr()
        ns=OxmlElement('w:cantSplit'); trpr.append(ns)
        for c,w in zip(row.cells,widths):
            c.width=Inches(w); c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.TOP
            cp=c._tc.get_or_add_tcPr()
            mar=OxmlElement('w:tcMar')
            for side in ['top','left','bottom','right']:
                x=OxmlElement('w:'+side); x.set(qn('w:w'),'85'); x.set(qn('w:type'),'dxa'); mar.append(x)
            cp.append(mar)
            if i==0:
                sh=OxmlElement('w:shd'); sh.set(qn('w:fill'),'EDEDED'); cp.append(sh)
            for para in c.paragraphs:
                para.paragraph_format.space_after=Pt(3)
                para.paragraph_format.line_spacing=1.05
                if i==0: para.paragraph_format.keep_with_next=True
                for r in para.runs:
                    r.font.size=Pt(11); r.bold=(i==0)
    borders=OxmlElement('w:tblBorders')
    for side in ['top','left','bottom','right','insideH','insideV']:
        el=OxmlElement('w:'+side); el.set(qn('w:val'),'single'); el.set(qn('w:sz'),'4'); el.set(qn('w:color'),'D9D9D9'); borders.append(el)
    t._tbl.tblPr.append(borders)
    return t

def page(title):
    doc.add_page_break()
    doc.add_heading(title, 1)

doc.add_heading('XPS 分峰经验采集示例与模板', 0)
p('请专家结合一条熟悉的谱图，说明做了什么选择、为什么这样选，以及哪些结论仍不能确定。无需编写程序或先整理完整规则库。')
p('使用方式：前两页展示已知案例和填写方法；后两页可直接复制填写。每次先完成一个案例，允许填写“不确定”或“两个方案均可接受”。', small=True)
h('一、案例事实：SnO₂ 配对 O 1s')
p('以下为现有资料记录，不代表专家已确认化学归属。来源：实验任务 XPS-EXP-WZR1-SNO2 的 evaluator/truth.json，sample_mapping、scan_provenance 与 historical_fits 字段。', small=True)
table(['项目','已有记录'],[
 ('样品与谱区','对照：#2 SnO₂；目标：#6 CB-1 修饰 SnO₂。分析 O 1s。'),
 ('采集条件','两条 O 1s 谱均记录通能 69 eV、步长 0.125 eV；各含 121 个采样点。'),
 ('对照历史模型','o1s_control：2 个导出分量；拟合窗 525.8893–540.8893 eV。'),
 ('目标历史模型 A','o1s_target：3 个导出分量；拟合窗 526.2206–541.2206 eV。'),
 ('目标历史模型 B','o1s_target_alternate：2 个导出分量；拟合窗 527.6406–535.2656 eV；拟合轴比输入导出轴偏移 −0.08 eV。'),
 ('仍缺少的信息','各分量的化学归属、背景及峰形选择理由、加删峰依据、能量参考依据，以及专家对 A/B 的接受意见。'),
], [1.25,5.25])
h('首先请专家回答')
p('同一目标样品为什么出现两个和三个分量的版本？是为了比较不同假设，还是其中一个版本已被放弃？请说明决定的依据。')
p('特别说明：历史拟合窗口和能量轴处理不同，应先统一比较条件再评价模型；现有记录没有给出独立化学态和比例真值。', small=True)

page('二、专家解释如何写成可用规则')
p('本页是拟定的示例写法，不是该案例专家的真实陈述，也未据此判断双组分或三组分哪个更合理。专家可以修改或否定。', small=True)
h('1. 一段完整的判断记录')
p('“我会先在一致的能量参考和拟合窗口下比较两个方案。如果双组分模型留下连续的肩峰残差，我会把三组分列为候选，同时检查背景、峰形和峰宽是否合适。仅凭拟合误差下降，我还不会给第三个分量命名；需要结合样品组成或参考谱。若两个方案都合理，就都保留。”')
h('2. 将这段话拆成规则')
table(['规则','条件和动作','待专家明确'],[
 ('R01\n比较条件','比较同一条谱的两个模型时，使用相同的能量参考、观测点和窗口；历史版本先对齐，再重新拟合比较。','本案例采用什么参考与窗口？依据是什么？'),
 ('R02\n增加组分','出现有结构的残差时，检查已有模型；有理由时将多一个组分加入候选。不能直接认定出现新化学态。','如何判断残差值得处理？可指认图中区间，无需强行给数值阈值。'),
 ('R03\n化学归属','只有在参考谱、样品组成等证据支持时，给组分赋予化学名称；证据不足则保留匿名组分。','支持哪种归属？对应哪个文件、图或文献位置？'),
], [0.85,3.55,2.10])
h('3. 参数规则的填写示范')
p('适用对象：当前样品 O 1s 的【某个已确认组分】。\n允许峰位：【下限】至【上限】eV；能量参考：【方法】。\n允许 FWHM：【下限】至【上限】eV；依据：【参考谱或经验条件】。\n性质：【必须满足／优先采用／仅提示复核】；例外：【填写或无】。')
p('方括号内由专家填写。没有依据的数值留空，不能把软件默认值直接写成专家规则。', small=True)

page('三、填写模板：一个案例的分峰过程')
p('案例名称：【填写】    专家：【填写】    日期：【填写】')
h('1. 数据与任务')
table(['项目','专家填写'],[
 ('研究问题','【想判断什么变化或区分什么假设？】'),
 ('样品与处理','【样品编号、组成、处理过程、对照和参考样关系】'),
 ('数据与采集','【原始文件、谱区、通能、步长；未知项写未知】'),
 ('能量与预处理','【能量参考、施加偏移及正负号；是否平滑或裁剪、为什么】'),
], [1.25,5.25])
h('2. 实际做过的关键选择')
p('按实际发生顺序填写。步骤可增删；一次只记录一个改变。')
table(['观察到什么','做了什么选择','依据及结果'],[
 ('【谱形、肩峰、噪声等】','【窗口、背景、峰形或初始组分】','【为什么；对应证据】'),
 ('【初次拟合的问题】','【改参数、加峰或删峰】','【改变后是否解决；有无新问题】'),
 ('【仍存在的分歧】','【保留或放弃哪个方案】','【决定原因；暂不能判断也可】'),
], [1.75,2.15,2.60])
h('3. 分量与约束')
table(['分量或峰组','允许参数与关系','归属及依据'],[
 ('【名称或编号】','【峰位范围 eV；FWHM 范围 eV；峰形；参数是否绑定】','【化学名称或暂未归属；来源】'),
 ('【名称或编号】','【同上；若为双峰，说明支峰关系】','【同上】'),
], [1.3,3.1,2.1])
p('可直接附拟合软件参数导出代替重复抄写。请注明导出的列代表支峰、峰组还是化学环境。', small=True)

page('四、填写模板：规则与结果判断')
h('1. 一条专家规则（需要时复制此表）')
table(['字段','专家填写'],[
 ('适用范围','【当前样品／同类材料；适用谱区和采集条件】'),
 ('观察与证据','【满足什么条件时使用？依据文件或图中哪里？】'),
 ('判断与动作','【如果……，则限制／排除／保留／重新拟合……】'),
 ('约束强度','【必须满足／优先采用／仅提示复核】'),
 ('数值与例外','【阈值或范围及单位；依据；不适用情形。没有数值也可】'),
 ('证据不足时','【暂缓归属／保留多个方案／需要补充什么资料】'),
], [1.25,5.25])
h('2. 对最终和替代方案的意见')
table(['方案','意见','理由与允许报告的结论'],[
 ('【方案 A／文件名】','【接受／排除／待定】','【为什么；可报告什么，什么暂不能确定】'),
 ('【方案 B／文件名】','【接受／排除／待定】','【同上；若都接受，说明仍有的分歧】'),
], [1.55,1.35,3.60])
h('3. 随文提供的材料')
p('原始数值谱：【文件名】\n最终及替代拟合、参数表或软件工程：【文件名】\n参考谱、样品记录或文献位置：【填写】\n可选的操作录屏／批注截图：【文件名及关键时间或位置】')
p('专家核对：哪些规则已确认可用于该案例？【填写】\n哪些仅为经验建议或仍需核验？【填写】')
p('示例资料定位：项目“参考资料/examples/xps-exp/”下的“wzr-1-sno2-interface/evaluator/truth.json”；历史曲线位于同任务的 evaluator/fits/。共享给专家时，可同时附上对应原始谱与历史曲线。', small=True)

doc.core_properties.title='XPS 分峰经验采集示例与填写模板'
doc.core_properties.subject='SnO₂ O 1s 案例、专家规则示例和可填写模板'
doc.core_properties.author='材料表征协同解析工作台'
out.parent.mkdir(parents=True, exist_ok=True)
doc.save(out)
print(out)
