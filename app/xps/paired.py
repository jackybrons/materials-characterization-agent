"""Tests of measured envelopes. No chemical templates or task identifiers."""
import numpy as np
from scipy.optimize import least_squares

from .diagnostics import weak_signal


def fit_transfer(pair, shift, *, copies=0, fixed=None, curved=False):
    """Fit a translated control plus affine baseline on the common interior.

    For a single-environment marker infer one shifted replica. Transfer its
    weights to the analyte before testing an extra copy of the entire envelope.
    """
    (x,y),(u,v) = [(np.asarray(pair[r]['x']),np.asarray(pair[r]['y'])) for r in ('control','target')]
    dx = float(np.median(np.diff(x)))
    margin = abs(shift)+max(3*dx,.25)
    keep = (u>=x[0]+margin)&(u<=x[-1]-margin)
    u,v = u[keep],v[keep]
    scale = np.ptp(v)/np.ptp(y)
    def translated(d):
        return np.interp(u-d,x,y)
    def residual(p):
        a,b,c,d = p[:4]
        def base(t):
            if fixed is None:
                return translated(t)
            f,g = fixed
            return (1-f)*translated(t)+f*translated(t+g)
        pred = base(d)
        if copies:
            f,g = p[4:]
            pred = (1-f)*pred+f*base(d+g)
        background = b+c*(u-u.mean())
        if curved:
            background += p[-1]*(u-u.mean())**2
        return (a*pred+background-v)/np.sqrt(np.maximum(v+a*a*pred,1))
    initial = [scale,0.,0.,shift]
    lo = [0,-np.inf,-np.inf,shift-2*dx]
    hi = [np.inf,np.inf,np.inf,shift+2*dx]
    if copies:
        lo.extend([0,3*dx])
        hi.extend([.5,np.ptp(u)/4])
        starts = [initial+[.1,t] for t in np.linspace(4*dx,np.ptp(u)/4,5)]
    else:
        starts = [initial]
    if curved:
        lo.append(-np.inf)
        hi.append(np.inf)
        starts = [start+[0.] for start in starts]
    fit = min((least_squares(residual,start,bounds=(lo,hi)) for start in starts),key=lambda f:f.cost)
    width = max(3,round(.5/dx))
    block = np.convolve(fit.fun,np.ones(width)/np.sqrt(width),'valid')
    return dict(max_block=float(np.max(abs(block))),at_offset_limit=bool(copies and fit.active_mask[-1]),shift=float(fit.x[3]),copy=fit.x[4:].tolist(),rss=float(2*fit.cost),
                noise_ratio=float(np.sqrt(np.mean(fit.fun**2))),n=len(u),ok=bool(fit.success))


def marker_test(pairs):
    results = []
    for suffix in ('','-repeat'):
        if 'S 2p'+suffix not in pairs or 'O 1s'+suffix not in pairs:
            continue
        marker = pairs['O 1s'+suffix]
        sample = pairs['S 2p'+suffix]
        plain = fit_transfer(marker,0)
        charge = fit_transfer(marker,0,copies=1)
        if not charge['ok'] or charge['noise_ratio']>1.5 or plain['rss']-charge['rss']<=2*np.log(charge['n']):
            return []
        common = fit_transfer(sample,charge['shift'],fixed=charge['copy'])
        extra = fit_transfer(sample,charge['shift'],fixed=charge['copy'],copies=1)
        gain = common['rss']-extra['rss']-2*np.log(extra['n'])
        results.append(dict(marker=charge,common=common,extra=extra,gain=float(gain)))
    return results


def assess(obs, pairs, axes, focus=None):
    """Classify limited, independently testable claims separately from assignments."""
    def answer(status,text,details,**values):
        return dict(status=status,conclusion=text,checks=details,parameters=values)
    if focus=='o1s' and 'Sn 3d' in pairs and 'residue' in pairs.get('C 1s',{}):
        blank = blank_comparison(pairs)
        if blank:
            a,b = blank['samples']
            notes = [f"Sn 主支相对位移 {b['shift']:+.3f} eV。以实测基底及残留氧约束肩部，允许 ±0.25 eV 平移，"
                     f"空白氧与高结合能碳面积比 {blank['ratio']:.2f}，两片氧谱计数加权残差均方根 {a['noise']:.2f}、{b['noise']:.2f}。"]
            if max(a['noise'],b['noise'])>1.5:
                return answer('observations_only','空白迁移拟合残差过大，舍弃扣除后的净差。不能用肩部比例判断额外氧增减。',notes,rejected_blank=blank)
            notes.append(f"同尺度假设下净差 {blank['delta']:+.2f} 强度·eV。两片空白响应独立反向偏离 {blank['break_even']:.1%} 可使其归零。")
            delta,margin=blank['delta'],2*blank['se']
            notes.append(f'采用二次背景，含共同空白比值的局部误差传播范围 {delta-margin:+.1f} 至 {delta+margin:+.1f} 强度·eV。未计入参考峰型系统误差。')
            resolved=abs(delta)>margin
            trend=('增加' if delta>0 else '减少') if resolved else '未分辨出稳定变化'
            return answer('conditional_signal' if resolved else 'unresolved',f'同尺度及空白可迁移条件下，扣除残留的额外氧净面积{trend}。不能唯一指认表面物种。',notes,blank=blank)
    if focus in (None,'s2p') and 'S 2p' in pairs and 'O 1s' in pairs and all('一种氧环境' in str(m['acquisition'].get('marker',''))
                                                for m in obs['O 1s'].values()):
        rows = marker_test(pairs)
        notes = []
        for i,row in enumerate(rows):
            f,g = row['marker']['copy']
            q,t = row['extra']['copy']
            if row['extra']['at_offset_limit']:
                notes.append('附加包络位移贴边，舍弃其权重，不能作为独立环境。')
            estimate = '附加位移不可辨识' if row['extra']['at_offset_limit'] else f"附加位移 {t:+.2f} eV，权重 {100*q:.2f}%"
            notes.append(f"第{i+1}轮氧标记复制位移 {g:+.2f} eV，权重 {100*f:.2f}%。将复制比例和间距施加于整条对照硫谱，"
                         f"{estimate}，计数加权残差均方根 "
                         f"{row['common']['noise_ratio']:.2f} → {row['extra']['noise_ratio']:.2f}。")
        if rows and all(r['common']['ok'] and r['common']['noise_ratio']<=1.5 and (r['gain']<=0 or r['extra']['at_offset_limit']) for r in rows):
            return answer('unresolved','在标记与硫共用电势分布的条件下，荷电复制可解释肩部，未分辨出新增硫环境。',notes,rounds=rows)
        if len(rows)>1 and all(r['gain']>0 and not r['extra']['at_offset_limit'] and r['extra']['ok'] and r['extra']['noise_ratio']<=1.5 for r in rows):
            amounts, offsets = np.array([r['extra']['copy'] for r in rows]).T
            if np.ptp(offsets)<.25:
                return answer('conditional_signal',f'扣除共分布荷电后，两次仍支持额外硫包络，模型权重 {min(amounts)*100:.1f}%–{max(amounts)*100:.1f}%。同点复测不独立，不能锁定物种。',notes,rounds=rows)
        if rows:
            return answer('observations_only','荷电校正后仍需核查差谱和复测一致性。',notes,rounds=rows)
    for name,key in [('Ru 3p3/2','ru3p'),('Ni 2p3/2 and satellites','ni2p')]:
        axis=axes.get(key,{})
        if focus not in (None,key) or name not in pairs or '相对对照' not in axis.get('method','') or '插值' in axis['method']:
            continue
        shift=-axis['shifts']['target']
        fit=fit_transfer(pairs[name],shift)
        alternative = fit_transfer(pairs[name],shift,curved=True)
        if not fit['ok'] or not alternative['ok']:
            continue
        same = all(m['max_block']<=4 and m['noise_ratio']<=1.5 for m in (fit,alternative))
        return answer('unresolved' if same else 'conditional_signal',
            name+(' 校正后未分辨出超出计数噪声的包络差异，不能排除更小变化。' if same else
                  ' 校正后仍有包络差异，平移和二次背景仍不足以解释。需独立参照判断物种份额。'),
            [f"{axis['method']}，允许两个采样步长的浮动。拟合位移 {fit['shift']:+.3f} eV，计数加权残差均方根 {fit['noise_ratio']:.2f}，0.5 eV 滑窗标准化残差和峰值 {fit['max_block']:.2f}，二次背景下为 {alternative['max_block']:.2f}（筛查界限 4）。"],transfer=fit,curved=alternative)
    if focus in (None,'pb4f','i3d') and all(set(('target','control'))<=obs.get(n,{}).keys() for n in ('Pb 4f','I 3d')) and all(weak_signal(obs[n]['target']) and not weak_signal(obs[n]['control']) for n in ('Pb 4f','I 3d')):
        notes=[f"{n} 原测点处理样信噪比 {obs[n]['target']['snr']}，未检出不能按零计。" for n in ('Pb 4f','I 3d')]
        if {'Sn 3d','Pb 4f respot','I 3d respot'}<=obs.keys() and 'target' in obs['Sn 3d'] and not weak_signal(obs['Sn 3d']['target']) and all(
                not weak_signal(obs[n+' respot']['target_respot']) for n in ('Pb 4f','I 3d')):
            return answer('conditional_signal','原点 Sn 可检出且换点后 Pb、I 恢复，支持局部测点异常。不能外推整膜铅减少或价态变化。',notes)
        if {'C 1s','C 1s cap','Pb 4f bare','I 3d bare'}<=obs.keys() and all(not weak_signal(obs[n]['reference']) for n in ('C 1s cap','Pb 4f bare','I 3d bare')):
            carbon=obs['C 1s']['target']
            offset=carbon['maximum_eV']-obs['C 1s cap']['reference']['maximum_eV']
            if not weak_signal(carbon) and abs(offset)<.5:
                return answer('conditional_signal','裸膜 Pb、I 可检出，处理样碳峰与覆盖层参照相近，信号弱与覆盖衰减相容。不能确定膜厚、铅含量或价态。',notes+[f'处理样与覆盖层碳峰顶差 {offset:+.2f} eV。'])
    if {'Pb 4f fresh','Pb 4f repeat','Pb 4f'}<=obs.keys():
        a,b = [np.array([m['low_side_percent'] for role,m in obs['Pb 4f fresh'].items() if role.startswith(r)]) for r in ('control','target')]
        changes = [np.mean(np.delete(b,j))-np.mean(np.delete(a,i)) for i in range(len(a)) for j in range(len(b))]
        if all(obs['Pb 4f repeat'][r+'_repeat']['low_side_percent']>obs['Pb 4f'][r]['low_side_percent'] for r in ('control','target')):
            return answer('conditional_signal','两片同点复扫低能侧均增强，支持束照演化。有限曝光的新点不能反推零剂量工艺差。',[f'新点低能侧平均份额差 {np.mean(b)-np.mean(a):+.2f} 个百分点，两组各删一个测点遍历组合后为 {min(changes):+.2f} 至 {max(changes):+.2f} 个百分点。'])
    if {'Zn LMM','Zn 2p3/2','VB'}<=obs.keys() and all('high_side_percent' in obs['Zn LMM'].get(r,{}) for r in ('control','target')):
        a,b=[np.array(obs['Zn LMM'][r]['high_side_percent']) for r in ('control','target')]
        if min(b-a)<=0<=max(b-a):
            return answer('unresolved','相对峰顶的高能侧份额差随积分边界变号，未分辨出稳定变化。未完成同态配对，不能据此认定氧化物不变。',[])
        direction='增加' if min(b-a)>0 else '下降'
        return answer('conditional_signal','相对峰顶的 LMM 高能侧份额在测试窗口中均'+direction+'。需同态指认及损失模型才能转换为氧化物份额。',[])
    if 'Co 2p' in obs and 'Fe 2p' in obs:
        iron = obs['Fe 2p']
        if 'target_mg' in iron and 'control_mg' in iron and weak_signal(iron['control_mg']) and not weak_signal(iron['target_mg']):
            return answer('conditional_signal','更换激发源后处理样仍有 Fe 窗信号，对照未通过检出。需排查铁来源和俄歇重叠，尚不能据此确定钴价态份额。',
                          [f"换源 Fe 窗信噪比，对照 {iron['control_mg']['snr']}，处理 {iron['target_mg']['snr']}。"])
    if focus in (None,'culmm','cu2p') and 'Cu 2p3/2' in obs and 'Cu LMM' not in obs:
        return answer('insufficient','缺少 Cu LMM，仅凭 Cu 2p 不能区分金属与一价铜。变化方向无法确定，也不能判为不变。',[])
    return None


def blank_comparison(curves):
    """Fit isolated measured blanks first, then hold their shapes fixed in mixtures."""
    def line(x,center,width,mix):
        z=(x-center)/width
        y=(1-mix)*np.exp(-4*np.log(2)*z*z)+mix/(1+4*z*z)
        return y/np.trapezoid(y,x)

    errors=[]
    def fit(data, fixed=(), carbon=False, offset=0):
        x,y = (np.asarray(data[k]) for k in ('x','y'))
        x=x-offset
        center=x[y.argmax()]
        area=np.ptp(y)
        init=[min(y),0,center,1.2,.25,area]+[area*.2]*len(fixed)
        lo=[0,-np.inf,center-.6,.45,0,0]+[0]*len(fixed)
        hi=[np.inf,np.inf,center+.6,3,1,np.inf]+[np.inf]*len(fixed)
        if fixed:
            init.extend([0.]*len(fixed))
            lo.extend([-.25]*len(fixed))
            hi.extend([.25]*len(fixed))
        if carbon:
            init += [center+3,1.4,.25,area*.2]
            lo += [center+1.5,.45,0,0]
            hi += [center+5,3,1,np.inf]
        init.append(0.)
        lo.append(-np.inf)
        hi.append(np.inf)
        def error(params):
            v=params[:-1]
            z=v[0]+v[1]*(x-x.mean())+params[-1]*(x-x.mean())**2+v[5]*line(x,*v[2:5])
            for j,shape in enumerate(fixed):
                z+=v[6+j]*line(x,shape[0]+v[6+len(fixed)+j],*shape[1:])
            if carbon:
                z+=v[-1]*line(x,*v[-4:-1])
            return (z-y)/np.sqrt(np.maximum(y,1))
        result=least_squares(error,init,bounds=(lo,hi),x_scale='jac')
        cov=np.linalg.pinv(result.jac.T@result.jac)
        errors.append(np.sqrt(np.maximum(np.diag(cov)[:-1],0))*max(1,np.std(result.fun)))
        return result.x[:-1],float(np.sqrt(np.mean(result.fun**2))),result.success

    substrate,_,ok1=fit(curves['O 1s']['substrate'])
    residue,_,ok2=fit(curves['O 1s']['residue'])
    carbon,_,ok3=fit(curves['C 1s']['residue'],carbon=True)
    if not (ok1 and ok2 and ok3) or carbon[-1]<=0:
        return None
    ratio=residue[5]/carbon[-1]
    rows=[]
    for role in ('control','target'):
        raw = curves['Sn 3d'][role]
        sx = np.asarray(raw['x'])
        mask = abs(sx-sx[np.argmax(raw['y'])])<4
        sn,_,ok=fit({k:np.asarray(raw[k])[mask] for k in ('x','y')})
        if not ok:
            return None
        if not rows:
            anchor=sn[2]
        shift=sn[2]-anchor
        oxygen,noise,ok=fit(curves['O 1s'][role],(substrate[2:5],residue[2:5]),offset=shift)
        c,_,valid=fit(curves['C 1s'][role],carbon=True,offset=shift)
        if not ok or not valid:
            return None
        rows.append(dict(shift=float(shift),shoulder=float(oxygen[7]),residue=float(c[-1]*ratio),noise=noise))
    a,b=rows
    change=b['shoulder']-a['shoulder']-b['residue']+a['residue']
    total=a['residue']+b['residue']
    if total<=0:
        return None
    # Propagate the shared blank ratio once, not as two independent blanks.
    ratio_se=ratio*np.hypot(errors[1][5]/residue[5],errors[2][-1]/carbon[-1])
    variance=sum(errors[i][7]**2 for i in (4,7))+ratio**2*sum(errors[i][-1]**2 for i in (5,8))
    se=np.sqrt(variance+((b['residue']-a['residue'])*ratio_se/ratio)**2)
    return dict(samples=rows,delta=change,ratio=float(ratio),break_even=abs(change)/total,se=float(se))
