"""Extract author-supplied numeric columns without digitization or signal alteration.

Run from repository root after obtaining the source workbooks listed in manifest.json.
Requires openpyxl. The prepared manifest retains all input points in source order.
"""
import csv
import json
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent
PAPERS = [
    dict(id='s41467-024-50019-3', doi='10.1038/s41467-024-50019-3', title='Reducing nonradiative recombination for highly efficient inverted perovskite solar cells via a synergistic bimolecular interface', authors='Shaobing Xiong et al.', journal='Nature Communications 15, 5607 (2024)', source_file='s41467-024-50019-3/source-data.xlsx', download_url='https://static-content.springer.com/esm/art%3A10.1038%2Fs41467-024-50019-3/MediaObjects/41467_2024_50019_MOESM4_ESM.xlsx'),
    dict(id='s41467-023-41853-y', doi='10.1038/s41467-023-41853-y', title='Inhibition of defect-induced α-to-δ phase transition for efficient and stable formamidinium perovskite solar cells', authors='Tian Chen et al.', journal='Nature Communications 14, 6125 (2023)', source_file='s41467-023-41853-y/original/Source Data.xlsx', download_url='https://static-content.springer.com/esm/art%3A10.1038%2Fs41467-023-41853-y/MediaObjects/41467_2023_41853_MOESM4_ESM.rar'),
]


def curve(workbook, sheet, xcol, ycol, start, technique, unit, paper, specimen, condition='as reported'):
    points = [(r[xcol-1], r[ycol-1]) for r in workbook[sheet].iter_rows(min_row=start, values_only=True)
              if isinstance(r[xcol-1], (int, float)) and isinstance(r[ycol-1], (int, float))]
    assert len(points) >= 30, (sheet, len(points))
    return dict(id=f'{paper["id"]}:{specimen}:{sheet}:{xcol}:{ycol}', technique=technique,
                x=[float(p[0]) for p in points], y=[float(p[1]) for p in points], x_unit=unit,
                y_unit='absorbance' if technique == 'UVvis' else 'a.u.',
                source_x_label=workbook[sheet].cell(start-1,xcol).value, source_y_label=workbook[sheet].cell(start-1,ycol).value,
                source=f'{paper["doi"]} | {sheet} | {get_column_letter(xcol)}/{get_column_letter(ycol)}',
                source_file=paper['source_file'], sheet=sheet, columns={'x':get_column_letter(xcol),'y':get_column_letter(ycol)}, first_data_row=start,
                specimen_id=specimen, identity_level='treatment_group', condition=condition)


def main():
    samples = []
    for paper in PAPERS:
        paper.update(url=f'https://www.nature.com/articles/{paper["id"]}', license='CC BY 4.0', license_url='https://creativecommons.org/licenses/by/4.0/', downloaded_on='2026-12-03', data_level='author-provided figure source numeric data, not instrument-native acquisition files')
        w = load_workbook(ROOT / paper['source_file'], data_only=True)
        groups = ['Control','MPA','MPA/PEAI'] if '2024' in paper['journal'] else ['Control','LOS']
        for index, group in enumerate(groups):
            specimen = f'{paper["id"]}/{group}'
            if len(groups) == 3:
                pb = curve(w,'Figure 1d',[2,9,17][index],[3,10,18][index],3,'XPS-Pb4f','eV',paper,specimen)
                evidence = [curve(w,'Figure 1e',[2,9,17][index],[3,10,18][index],3,'XPS-N1s','eV',paper,specimen),
                            curve(w,'Figure 1f',[2,9,19][index],[3,10,20][index],3,'XPS-O1s','eV',paper,specimen),
                            curve(w,'Supplementary Fig. 2',1,index+2,3,'XRD','degree',paper,specimen),
                            curve(w,'Supplementary Fig. 3',1,index+2,3,'UVvis','nm',paper,specimen)]
                # Figure caption says SBI-modified but source header labels the second PL curve MPA.
                # Keep only unambiguous Control; do not silently equate MPA to MPA/PEAI (SBI).
                if index == 0:
                    evidence.append(curve(w,'Figure 3a',[2,5][index],[3,6][index],3,'PL','nm',paper,specimen,condition='Source Data header labels Control/MPA; retained verbatim, no relabel to SBI'))
            else:
                pb = curve(w,'Figure 2',[29,35][index],[30,36][index],4,'XPS-Pb4f','eV',paper,specimen)
                evidence = [curve(w,'Figure 2',[16,21][index],[17,22][index],4,'XPS-O1s','eV',paper,specimen),
                            curve(w,'Figure 2',[1,8][index],[2,9][index],4,'XPS-C1s','eV',paper,specimen),
                            curve(w,'Figure 3',[16,18][index],[17,19][index],4,'XRD','degree',paper,specimen,condition='0 h illumination'),
                            curve(w,'Figure 3',[6,11][index],[7,12][index],4,'UVvis','nm',paper,specimen,condition='0 h illumination'),
                            curve(w,'Figure 4',[1,3][index],[2,4][index],4,'PL','nm',paper,specimen)]
            filename = group.replace('/','-') + '-Pb4f.csv'
            target = ROOT / paper['id'] / filename
            with target.open('w',newline='',encoding='utf-8') as f:
                writer=csv.writer(f);writer.writerow(['binding_energy_eV','intensity_au']);writer.writerows(zip(pb['x'],pb['y']))
            samples.append(dict(dataset_id=f'{paper["id"]}:{group}', name=f'{paper["journal"][:25]} · {group}', kind='XPS', batch=paper['id'],
                                notes=f'作者公开数值源数据，{group}处理组。仅处理组匹配，不能确认同一物理试片。Pb4f取原始信号列，无拟合列/背景列替代，不平滑、不平移能量。',
                                source=f'{paper["doi"]} · {group}', data={'x':pb['x'],'y':pb['y']}, specimen_id=specimen,
                                provenance={**paper,'identity_level':'treatment_group','sample_label':group,'Pb4f_mapping':{k:pb[k] for k in ['sheet','columns','first_data_row']},'prepared_csv':str(target.relative_to(ROOT)).replace('\\','/'),'transformations':'Numeric source columns only; omit empty cells. No smoothing, rescaling, background subtraction, fit-column substitution, extrapolation, or figure digitization.'}, evidence=evidence))
    result={'papers':PAPERS,'samples':samples,'identity_note':'Matching labels identify treatment groups only. Authors do not provide globally unique physical specimen IDs for these cross-technique panels.'}
    (ROOT/'manifest.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Prepared',len(samples),'samples;',sum(len(s['evidence']) for s in samples),'evidence curves')


if __name__ == '__main__':
    main()
