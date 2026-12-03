"""Deterministic, source-linked checks; never infer specimen identity from batch."""
import math
import numpy as np
from scipy.ndimage import gaussian_filter1d
from pydantic import BaseModel, Field, model_validator


class Evidence(BaseModel):
    id: str
    technique: str
    specimen_id: str
    identity_level: str = 'specimen'
    source: str
    x: list[float] = Field(default_factory=list)
    y: list[float] = Field(default_factory=list)
    x_unit: str = ''
    y_unit: str = ''
    value: float | None = None
    unit: str = ''

    @model_validator(mode='after')
    def validate_values(self):
        if self.identity_level not in ['specimen','treatment_group']:
            raise ValueError('identity_level 须为 specimen 或 treatment_group')
        if not self.specimen_id.strip() or not self.source.strip():
            raise ValueError('必须提供样品身份和证据来源')
        if len(self.x) != len(self.y) or (self.x and len(self.x) < 3):
            raise ValueError('曲线 x/y 应等长且至少三个点')
        if not all(math.isfinite(v) for v in self.x + self.y) or (self.value is not None and not math.isfinite(self.value)):
            raise ValueError('数值必须有限')
        return self


def cross_checks(sample):
    evidence = sample.get('evidence', [])
    output = []
    valid = []
    for e in evidence:
        if not sample.get('specimen_id') or e['specimen_id'] != sample['specimen_id']:
            output.append({'title':'证据身份未匹配','status':'unmatched','detail':'证据未关联到当前样品，未用于数值核验。','sources':[e['source']]})
        else:
            valid.append(e)
    pl, edges = [], []
    for e in valid:
        group = e.get('identity_level') == 'treatment_group' or sample.get('provenance',{}).get('identity_level') == 'treatment_group'
        suffix = '；仅确认同一处理组，不能证明来自同一物理试片。' if group else ''
        x,y = np.array(e.get('x',[])),np.array(e.get('y',[]))
        if e['technique'] == 'PL' and e.get('x_unit') == 'nm' and len(x):
            peak = float(x[np.argmax(y)])
            if peak > 0:
                pl.append((e, 1239.841984 / peak, group))
                output.append({'title':'PL 发射峰','status':'observation','detail':f'原始曲线最大值位于 {peak:.2f} nm，对应 {1239.841984/peak:.3f} eV。不是吸收带隙'+suffix,'sources':[e['source']]})
        elif e['technique'] == 'UVvis' and e.get('x_unit') == 'nm' and e.get('y_unit','').startswith('absorbance') and len(x):
            order = np.argsort(x)
            grid = np.arange(max(650,float(x.min())), min(850,float(x.max()))+1)
            if len(grid)>20:
                signal = gaussian_filter1d(np.interp(grid,x[order],y[order]),2)
                index = int(np.argmin(np.gradient(signal,grid)))
                if 3 < index < len(grid)-4 and np.ptp(signal)>0:
                    edge = float(grid[index])
                    edges.append((e,1239.841984/edge,group))
                    output.append({'title':'UV-vis 吸收边数值提取','status':'observation','detail':f'650–850 nm 窗口内，1 nm 重采样和 σ=2 nm 高斯平滑后负导数极值在 {edge:.1f} nm。对应 {1239.841984/edge:.3f} eV；此为吸收边拐点，不能替代 Tauc 带隙'+suffix,'sources':[e['source']]})
                else:
                    output.append({'title':'UV-vis 吸收边不可定位','status':'review','detail':'导数极值位于窗口边缘或无强度变化，未给出吸收边估计'+suffix,'sources':[e['source']]})
        elif e['technique'] == 'XRD' and e.get('x_unit') in ['degree','deg','2theta'] and len(x):
            regions = [(x>=12.2)&(x<=13.0), (x>=13.7)&(x<=14.7)]
            if all(np.count_nonzero(r)>=3 for r in regions):
                amplitudes = [float(np.max(y[r])-np.percentile(y,10)) for r in regions]
                ratio = max(0,amplitudes[0])/max(amplitudes[1],1e-12)
                output.append({'title':'XRD 低角度信号与 Pb 4f 的互补证据','status':'observation','detail':f'12.2–13.0° / 13.7–14.7° 局部峰高比为 {ratio:.3f}（扣全曲线10%分位基线）。前者可作为 PbI₂ 线索，需结合晶相确认；不是物相含量，不能与表面 XPS 面积比直接等同'+suffix,'sources':[e['source']]})
        elif e['technique'] == 'XPS-I3d' and e.get('x_unit') == 'eV' and len(x):
            a,b=(x>=617)&(x<=622),(x>=629)&(x<=634)
            if a.any() and b.any():
                splitting = float(x[b][np.argmax(y[b])]-x[a][np.argmax(y[a])])
                output.append({'title':'I 3d 双峰自洽核验','status':'consistent' if abs(splitting-11.5)<=.6 else 'review','detail':f'原始峰最大值间距 {splitting:.2f} eV；与原型参考 11.5 ± 0.6 eV 比较。此项检查辅助谱区自洽，不自动推断 I/Pb 原子比'+suffix,'sources':[e['source']]})
    for emission, energy, group in pl:
        for absorption, edge_energy, edge_group in edges:
            difference = edge_energy-energy
            output.append({'title':'UV-vis 吸收边 / PL 发射峰交叉核验','status':'review' if difference < -.1 or difference > .3 else ('compatible_group' if group or edge_group else 'consistent'), 'detail':f'吸收边拐点能量减 PL 峰能量 = {difference:.3f} eV，原型参考窗口 −0.1 至 0.3 eV。窗口外需核对发光机制、基线、波长校准和样品关联；不是带隙精修。'+('仅同处理组一致性，不能确认同片。' if group or edge_group else ''),'sources':[absorption['source'],emission['source']]})
        for gap in valid:
            if gap['technique'] == 'UVvis-gap' and gap.get('unit') == 'eV' and gap.get('value') is not None:
                difference = gap['value'] - energy
                output.append({'title':'吸收带隙 / PL 发射能交叉核验','status':'review' if difference < -.1 or difference > .3 else 'consistent','detail':f'UV-vis 带隙 {gap["value"]:.3f} eV，PL 峰 {energy:.3f} eV，差值 {difference:.3f} eV。原型检查窗口 −0.1 至 0.3 eV；超出时核对拟合窗口、缺陷发光和样品身份。阈值需按材料调整。'+('同处理组证据，不能确认同片。' if group or gap.get('identity_level')=='treatment_group' else ''),'sources':[gap['source'],emission['source']]})
    if not evidence:
        output.append({'title':'缺少关联证据','status':'missing','detail':'导入带 specimen_id 的其他表征数据后自动核验；批次相同不会自动关联。','sources':[]})
    return output
