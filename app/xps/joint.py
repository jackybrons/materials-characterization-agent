"""Paired, multi-window least squares with profiled backgrounds and areas."""

import numpy as np
from scipy.optimize import least_squares, nnls
from scipy.signal import lfilter
from functools import lru_cache

from .response import band, oscillator, response_kernel, convolve, transport, integral, observed_fraction
from .envelopes import FAMILIES, CO_METAL
from .diagnostics import weak_signal

ROLES = ("control", "target")


def line(x, center, width, mix):
    z = (x - center) / width
    y = (1 - mix) * np.exp(-4 * np.log(2) * z * z) + mix / (1 + 4 * z * z)
    return y / np.trapezoid(y, x)


def tail(y, step, decay):
    a = np.exp(-step / decay)
    return lfilter([1 - a], [1, -a], y)


def channel(key, curves, shifts, photon, broadening=None, source=""):
    family = FAMILIES[key]
    scans = []
    for r in ROLES:
        x = np.array(curves[r]["x"]) + shifts.get(r, 0)
        y = np.array(curves[r]["y"])
        step = float(np.median(np.diff(x)))
        if not np.allclose(np.diff(x), step, atol=0.0001) or np.min(y) < 0:
            return None
        centers = [photon - s[0][0] if family.kinetic else s[0][0] for s in family.lines]
        if x[0] > min(centers) - 1 or x[-1] < max(centers) + family.split + 1:
            return None
        scans.append((x, y, step, (broadening or {}).get(r, 0)))
    return key, source, scans, photon


def envelope(
    x,
    family,
    group,
    photon,
    offset,
    scale,
    mix,
    broad,
    step,
    asym,
    split_shift=0.0,
    branch_width=1.0,
    adjustments=(),
):
    total = np.zeros_like(x)
    partner = np.zeros_like(x)
    for j, (center, width, weight) in enumerate(family.lines[group]):
        if adjustments:
            dc, dw, da = adjustments[j][:3]
            center += dc
            width *= dw
            weight *= da
        pos = (photon - center if family.kinetic else center) + offset
        w = width * scale
        profile = line(x, pos, w, mix)
        if family.split:
            shift, factor, stretch = (
                adjustments[j][3:] if adjustments and len(adjustments[j]) > 3 else (0.0, 1.0, 1.0)
            )
            partner += (
                weight
                * factor
                * line(x, pos + family.split + split_shift + shift, w * branch_width * stretch, mix)
            )
        total += weight * profile
    if family.split:
        total += family.ratio * partner * np.trapezoid(total, x) / np.trapezoid(partner, x)
    if family.asymmetric and group == 0:
        total = (1 - asym) * total + asym * tail(total, step, 1.0)
    if isinstance(broad, np.ndarray):
        total = convolve(total, broad)
    return total / np.trapezoid(total, x)


def cobalt_metal(x, offset, width, mix):
    return (
        sum(
            weight * (line(x, c + offset, w * width, mix) + 0.5 * line(x, c + offset + 15, w * width, mix))
            for c, w, weight in CO_METAL
        )
        / 150
    )


def fit(channels, decay, equal=False, variable_tail=False, holdout=False, nested_start=None):
    # One fraction per sample shared across regions. Scale, continuum and loss
    # coefficients remain local to each spectrum. No common intensity assumed.
    init, lo, hi = [], [], []

    def parameter(start, a, b):
        init.append(start)
        lo.append(a)
        hi.append(b)
        return len(init) - 1

    q = parameter(0.35, 0, 1)
    qt = q if equal else parameter(0.35, 0, 1)
    blocks = []
    shared = {}
    for key, source, scans, photon in channels:
        if key in shared:
            blocks.append((key, source, scans, photon, *shared[key]))
            continue
        family = FAMILIES[key]
        offset = parameter(0, -1.0, 1.0)
        separation = 0.35 if family.asymmetric and family.split else 0.85
        relative = parameter(0, -separation, separation)
        widths = [parameter(1, 0.4, 1.8) for _ in range(2)]
        mix = parameter(0.25, 0.01, 0.85)
        asym = parameter(0.1, 0, 0.55) if family.asymmetric else None
        other = parameter(0.1, 0, 0.55) if variable_tail and asym is not None else asym
        split = parameter(0, -0.25, 0.25) if family.split else None
        branch = parameter(1, 0.9, 1.4) if family.split else None
        response = parameter(1, 0.5, 2) if blocks and key != channels[0][0] else None
        changes = []
        # Two excitation sources help separate overlapping satellites
        # and allow non-identical multiplets in the spin-orbit partners.
        free_branch = family.split and sum(c[0] == key for c in channels) > 1
        limit = 0.8 if free_branch else 0.45
        for group in family.lines:
            changes.append(
                [
                    (parameter(0, -limit, limit), parameter(1, 0.6, 1.5), parameter(1, 0.6, 1.4))
                    + (
                        (parameter(0, -1, 1), parameter(1, 0.4, 1.6), parameter(1, 0.65, 1.5))
                        if free_branch
                        else ()
                    )
                    for _ in group[1:]
                ]
            )
        resonance = (parameter(6 if family.kinetic else 10, 3, 30), parameter(6, 1, 25))
        drift = parameter(0, -0.15, 0.15)
        carbon = (parameter(284.8, 284.2, 285.4), parameter(1.3, 0.7, 2)) if key == "ru3d" else None
        interference = (
            (parameter(786, 783, 789), parameter(3, 1, 6), parameter(0, -0.5, 0.5), parameter(1.6, 1, 3))
            if key == "co2p" and len(channels) > 1
            else None
        )
        satellite = (parameter(8, 2, 15), parameter(3, 1, 8)) if family.kinetic else None
        shared[key] = (
            offset,
            relative,
            widths,
            mix,
            (asym, other),
            split,
            branch,
            response,
            changes,
            resonance,
            drift,
            carbon,
            interference,
            satellite,
        )
        blocks.append((key, source, scans, photon, *shared[key]))

    @lru_cache(maxsize=128)
    def profile(index, i, g, center, width, mix, tail_weight, ds, bw, adjustments):
        name, _, scans, hv = channels[index]
        x, _, step, broad = scans[i]
        return envelope(
            x, FAMILIES[name], g, hv, center, width, mix, broad, step, tail_weight, ds, bw, adjustments
        )

    def residual(p, report=None):
        errors = []
        for index, (
            key,
            source,
            scans,
            hv,
            offset,
            relative,
            widths,
            mix,
            asym,
            split,
            branch,
            response,
            changes,
            resonance,
            drift,
            carbon,
            interference,
            satellite,
        ) in enumerate(blocks):
            family = FAMILIES[key]
            ds = p[split] if split is not None else 0.0
            bw = p[branch] if branch is not None else 1.0
            ratio = p[response] if response is not None else 1.0
            adjust = [
                [(0.0, 1.0, 1.0)] + [tuple(map(float, p[list(idx)])) for idx in group] for group in changes
            ]
            for i, (x, y, step, broad) in enumerate(scans):
                fraction = observed_fraction(p[(q, qt)[i]], ratio)
                centers = [p[offset] + i * p[drift], p[offset] + i * p[drift] + p[relative]]
                energy, damping = p[list(resonance)]
                profiles = [
                    profile(
                        index,
                        i,
                        g,
                        centers[g],
                        p[widths[g]],
                        p[mix],
                        p[asym[i]] if asym[i] is not None else 0,
                        ds,
                        bw,
                        tuple(adjust[g]),
                    )
                    for g in (0, 1)
                ]
                signal = (1 - fraction) * profiles[0] + fraction * profiles[1]
                cols = [
                    signal,
                    transport(signal, step, decay),
                    np.ones_like(x),
                    x - x.mean(),
                    integral(signal, step),
                    oscillator(signal, step, energy, damping),
                ]
                if family.kinetic:
                    cols.append(oscillator(signal, step, 18.0, 15.0))
                    cols.append(band(signal, step, *p[list(satellite)]))
                if key == "ru3d":
                    cols.extend(
                        line(x, c, w, 0.25)
                        for c, w in [(p[carbon[0]], p[carbon[1]]), (286.3, 1.5), (288.7, 1.6)]
                    )
                if interference:
                    center, width, metal_shift, metal_width = p[list(interference)]
                    if source == "primary":
                        cols.append(line(x, center, width, 0.3))
                    cols.append(cobalt_metal(x, metal_shift + i * p[drift], metal_width, p[mix]))
                matrix = np.column_stack(cols)
                noise = np.sqrt(np.maximum(y, 1))
                # Project out unconstrained baseline before solving positive areas.
                weighted = matrix / noise[:, None]
                train = np.arange(len(y)) % 5 != 2 if holdout else slice(None)
                base = weighted[train, 2:4]
                idx = [0, 1, *range(4, len(cols))]
                data = np.column_stack([weighted[:, idx], y / noise])[train]
                beta = np.linalg.lstsq(base, data, rcond=None)[0]
                projected = data - base @ beta
                weights = np.zeros(len(cols))
                weights[idx] = nnls(projected[:, :-1], projected[:, -1])[0]
                weights[2:4] = beta[:, -1] - beta[:, :-1] @ weights[idx]
                err = (matrix @ weights - y) / noise
                if holdout:
                    check = err[~train]
                    err = err[train]
                errors.append(err)
                if report is not None:
                    report.append(
                        dict(
                            region=key,
                            source=source,
                            role=ROLES[i],
                            area=float(weights[0]),
                            loss=float(weights[1]),
                            offsets=list(map(float, centers)),
                            kernel=broad.tolist() if isinstance(broad, np.ndarray) else None,
                            step_height=float(weights[4]),
                            split_shift=float(ds),
                            branch_width=float(bw),
                            source_peak=p[list(interference)].tolist() if interference else None,
                            response=float(ratio),
                            adjustments=adjust,
                            n=len(err),
                            validation_rms=float(np.sqrt(np.mean(check**2))) if holdout else None,
                            rms=float(np.sqrt(np.mean(err**2))),
                            lag=float(np.corrcoef(err[:-1], err[1:])[0, 1]),
                            widths=[float(p[j]) for j in widths],
                            mix=float(p[mix]),
                            tail=float(p[asym[i]]) if asym[i] is not None else 0.0,
                            background=weights[2:4].tolist(),
                            resonance=[float(energy), float(damping), float(weights[5])],
                            carbon=p[list(carbon)].tolist() if carbon else None,
                            continuum=float(weights[6]) if family.kinetic else 0.0,
                            satellite=[*p[list(satellite)], float(weights[7])] if satellite else None,
                            interference=weights[8 if family.kinetic else 6 :].tolist(),
                        )
                    )
            if source == "Mg":
                continue
            errors.append(np.array([p[drift] / 0.05, p[relative] / 0.3, p[offset] / 0.4]))

            # Approximate standards constrain unresolved satellite lines.
            for group in adjust:
                for dc, dw, da, *branch_terms in group[1:]:
                    if branch_terms:
                        errors.append(
                            np.array(
                                [
                                    branch_terms[0] / 0.4,
                                    (branch_terms[1] - 1) / 0.3,
                                    (branch_terms[2] - 1) / 0.2,
                                ]
                            )
                        )
                    errors.append(np.array([dc / 0.2, (dw - 1) / 0.2, (da - 1) / 0.15]))
            if response is not None:
                errors.append(np.array([np.log(ratio) / 0.25]))
        return np.concatenate(errors)

    if equal and nested_start is not None:
        # Keep all nuisance parameters in the same basin when collapsing q0,q1.
        init = [np.mean(nested_start[:2]), *nested_start[2:]]
    result = least_squares(residual, init, bounds=(lo, hi), max_nfev=160, ftol=1e-5, x_scale="jac")
    rows = []
    err = residual(result.x, rows)
    fractions = [float(result.x[j] * 100) for j in (q, qt)]
    gradient = np.zeros(len(init))
    gradient[qt] += 100
    gradient[q] -= 100
    cov = np.linalg.pinv(result.jac.T @ result.jac)
    se = np.sqrt(max(float(gradient @ cov @ gradient), 0)) * max(1, np.std(err))
    return dict(
        equal=equal,
        decay=decay,
        fractions=fractions,
        delta=fractions[1] - fractions[0],
        se=float(se),
        rss=sum(r["n"] * r["rms"] ** 2 for r in rows),
        n=sum(r["n"] for r in rows),
        scans=rows,
        converged=bool(result.success),
        sensitive=variable_tail,
        parameters=result.x.tolist(),
    )


def solve(key, obs, axes, read):
    if key not in FAMILIES or key == "zn2p":
        return
    names = {
        "ru3p": "Ru 3p3/2",
        "ru3d": "Ru 3d + C 1s",
        "znlmm": "Zn LMM",
        "zn2p": "Zn 2p3/2",
        "pb4f": "Pb 4f",
        "culmm": "Cu LMM",
        "fe2p": "Fe 2p",
        "co2p": "Co 2p",
        "ni2p": "Ni 2p3/2 and satellites",
    }

    def pair(name, suffix=""):
        roles = obs.get(name, {})
        if not all(r + suffix in roles for r in ROLES):
            return
        return {r: read(name, r + suffix) for r in ROLES}

    main = names[key]
    if not all(r in obs.get(main, {}) and not weak_signal(obs[main][r]) for r in ROLES):
        return
    settings = [obs[main][r]["acquisition"] for r in ROLES]
    if not all("count" in str(s.get("intensity_unit", "")).lower() for s in settings):
        return
    if any(settings[0].get(k) != settings[1].get(k) for k in ("exposure_start", "photon_energy_eV")):
        return
    photon = settings[0].get("photon_energy_eV")
    if FAMILIES[key].kinetic and not photon:
        return
    shifts = dict(axes.get(key, {}).get("shifts", {}))
    extra = {}
    if key == "znlmm":
        if not pair(names["zn2p"]) or not pair("VB"):
            return
        for role in ROLES:
            if weak_signal(obs[names["zn2p"]][role]):
                return
        shifts["target"] = (
            shifts.get("control", 0)
            + obs[names["zn2p"]]["control"]["maximum_eV"]
            - obs[names["zn2p"]]["target"]["maximum_eV"]
        )
    cal = pair("Instrument calibration")
    if cal:
        extra = {
            r: response_kernel(cal[r], np.mean(obs[main][r]["window_eV"]), settings[i]["energy_step_eV"])
            for i, r in enumerate(ROLES)
        }
    elif settings[0].get("pass_energy_eV") != settings[1].get("pass_energy_eV"):
        return
    channels = [channel(key, pair(main), shifts, photon, extra, "primary")]
    if key == "ru3p" and pair(names["ru3d"]):
        channels.append(channel("ru3d", pair(names["ru3d"]), shifts, photon))
    if key == "znlmm":
        channels.append(channel("zn2p", pair(names["zn2p"]), shifts, photon))
    if key == "co2p" and pair(main, "_mg"):
        channels.append(
            channel(
                key,
                pair(main, "_mg"),
                shifts,
                obs[main]["control_mg"]["acquisition"]["photon_energy_eV"],
                source="Mg",
            )
        )
    if not all(channels):
        return
    varying = FAMILIES[key].asymmetric
    models = [fit(channels, d, variable_tail=varying) for d in (3.0, 6.0)]
    best = min(models, key=lambda m: m["rss"])
    prediction = fit(channels, 6.0, variable_tail=varying, holdout=True)
    null = fit(channels, best["decay"], equal=True, variable_tail=varying, nested_start=best["parameters"])
    gain = best["n"] * np.log(max(null["rss"], 1e-12) / max(best["rss"], 1e-12)) - np.log(best["n"])
    lower = min(m["delta"] - 2 * m["se"] for m in models)
    upper = max(m["delta"] + 2 * m["se"] for m in models)
    label = FAMILIES[key].labels[1]
    rows = best["scans"]
    reasons = []
    if not all(m["converged"] for m in models + [null]) or any(s["area"] <= 0 for s in rows):
        reasons.append("未收敛或主体面积为零")
    prediction_rms = max(r["validation_rms"] for r in prediction["scans"])
    if not prediction["converged"] or prediction_rms > 1.5:
        reasons.append("留点预测未通过")
    if any(s["rms"] > 1.5 or abs(s["lag"]) > 0.4 for s in rows):
        reasons.append("计数残差偏大或有连续结构")
    if any(min(m["fractions"]) < 0.01 or max(m["fractions"]) > 99.99 for m in models):
        reasons.append("组分份额触界")
    notes = [
        f"主窗为份额基准，各窗独立强度和基线，积分背景、振子损失与两步非弹性损失尺度 3、6 eV。等份额模型相对自由模型 ΔBIC {gain:.1f}。"
    ]
    notes.append(
        f"逐窗最大加权残差 RMS {max(r['rms'] for r in rows):.2f}，最大一阶相关绝对值 {max(abs(r['lag']) for r in rows):.2f}。每五点留一重拟合，预测 RMS 最大 {prediction_rms:.2f}。"
    )
    notes.append("两态份额以主窗信号计，依赖参考谱形与损失分离。响应系数为联合估计，不能直接换算原子百分比。")
    if key == "znlmm":
        auger = [
            z[0][0] + rows[2]["offsets"][j] - rows[0]["offsets"][j] + a[0][0]
            for j, (z, a) in enumerate(zip(FAMILIES["zn2p"].lines, FAMILIES["znlmm"].lines))
        ]
        # The tabulated Auger centers are kinetic energies.
        notes.append(
            f"同态配对 BE + KE 为 {auger[0]:.2f}、{auger[1]:.2f} eV。假设局部电势稳定、两样品的相对响应可比。"
        )
    if key == "ni2p":
        notes.append("氧化镍与氢氧化镍均为二价镍，配位变化不能直接解读为升价。")
    if key == "culmm":
        notes.append("低动能侧包络仅为一价铜候选。Cu 2p 卫星和损失未独立分离，不能定为唯一物种。")
    if cal:
        notes.append("分段校准峰扣底、去漂移后按能量插值，逐样品卷积。校准线本征宽度未独立扣除。")
    for row in rows[2::2]:
        if row["region"] == key:
            continue
        notes.append(f"{row['region']} 第二态相对第一态的响应系数 {row['response']:.3f}（相对主窗）。")
    if key == "ru3p":
        notes.append(
            "重叠窗碳峰独立拟合。跨轨道换算假设深度分布和响应比在两片间可比。"
            if len(channels) > 1
            else "缺少独立重叠窗核查。"
        )
    if key == "co2p":
        if not reasons and rows[0]["source_peak"]:
            notes.append(
                f"双光源共享多重态，主光源额外峰 {rows[0]['source_peak'][0]:.2f} eV，干扰面积与主体面积比 {rows[0]['interference'][0] / max(rows[0]['area'], 1):.3f} → {rows[1]['interference'][0] / max(rows[1]['area'], 1):.3f}。"
            )
            total = [
                q * r["area"] / max(r["area"] + r["interference"][-1], 1e-12)
                for q, r in zip(best["fractions"], rows)
            ]
            notes.append(
                f"两态拟合分母仅含两种氧化物。另计金属钴型信号后，CoO 型占主窗钴信号 {total[0]:.2f}% → {total[1]:.2f}%，差 {total[1] - total[0]:+.2f} 个百分点。"
            )
        notes.append("二价型仅指 CoO 参考谱形贡献，混合氧化物也可能含二价钴。")
    status = "unresolved"
    if reasons:
        status = "rejected"
        text = "联合模型未通过诊断 · " + "、".join(reasons)
    elif gain > 0 and lower * upper > 0:
        status = "conditional_signal"
        text = f"{label}模型内份额变化 {best['delta']:+.2f} 个百分点。"
    else:
        text = f"{label}未分辨出稳定的份额变化，不能断言不变。"
    if not reasons:
        notes.append(
            f"处理减对照，模型及局部误差敏感范围 {lower:+.2f} 至 {upper:+.2f} 个百分点，不代表总体置信区间。"
        )
    absolute_reasons = reasons.copy()
    differential = [contrast(channels, m) for m in models] if reasons else []
    mode = "absolute"
    span = None
    direction_only = False
    if differential and all(differential) and all(m["converged"] for m in models):
        if all(s["rms"] <= 1.5 and abs(s["lag"]) <= 0.4 for m in differential for s in m["scans"]):
            mode = "contrast"
            lower = min(m["delta"] - 2 * m["se"] for m in differential)
            upper = max(m["delta"] + 2 * m["se"] for m in differential)
            change = np.mean([m["delta"] for m in differential])
            individual = [s for m in differential for s in m["scans"]]
            # A shared amplitude is not identifiable when independently fitted
            # channels disagree beyond their local errors.
            discordant = max(s["delta"] - 2 * s["se"] for s in individual) > min(
                s["delta"] + 2 * s["se"] for s in individual
            )
            coherent = all(s["delta"] * change > 0 for s in individual)
            resolved = coherent and lower * upper > 0 and all(m["gain"] > 0 for m in differential)
            status = "conditional_signal" if resolved else "unresolved"
            text = (
                f"{label}差谱投影 {change:+.2f} 个百分点。" if resolved else f"{label}差谱未分辨出稳定变化。"
            )
            direction_only = bool(discordant and resolved)
            if not coherent:
                text += "不同谱区方向不一致，不能据此确认变化或不变。"
            elif discordant:
                text += "各谱区幅度不相容，只保留方向判断。"
            notes[0] = "绝对包络被拒绝。差谱拟合假设同源线形误差可抵消，不能报告两片的绝对份额。"
            notes.append(
                f"只考虑联合拟合及损失尺度时，差谱模型敏感范围 {lower:+.2f} 至 {upper:+.2f} 个百分点。仅在指定两态模型内有效。"
            )
            if len(channels) > 1:
                span = [min(s["delta"] for s in individual), max(s["delta"] for s in individual)]
                notes.append(
                    f"各窗独立投影跨度 {span[0]:+.2f} 至 {span[1]:+.2f} 个百分点。联合值依赖同一权重假设。"
                )
            if any(m["gain"] <= 0 for m in differential):
                notes.append("至少一种损失模型不支持释放份额差参数，不能排除等份额。")
            for row in differential[models.index(best)]["scans"]:
                notes.append(
                    f"{row['region']} {row['source']} 独立投影 {row['delta']:+.2f} 个百分点，联合残差均方根 {row['rms']:.2f}，一阶相关 {row['lag']:.2f}。"
                )
            reasons = []
    return dict(
        status=status,
        conclusion=text,
        checks=notes,
        labels=FAMILIES[key].labels,
        mode=mode,
        differential=differential,
        absolute_reasons=absolute_reasons,
        validation=prediction,
        independent_span=span,
        direction_only=direction_only,
        shifts=shifts,
        models=models,
        null=null,
        gain=float(gain),
        sensitivity=[lower, upper],
        fractions=best["fractions"] if mode == "absolute" and not reasons else None,
        reasons=reasons,
    )


def contrast(channels, model):
    """Test the change independently of the absolute common line-shape error.

    Project out each window's control, baseline, loss and interfering lines.
    Estimate one common coefficient on the remaining state difference.
    """
    from scipy.ndimage import gaussian_filter1d

    blocks = []
    for index, (key, source, scans, hv) in enumerate(channels):
        family = FAMILIES[key]
        a, b = model["scans"][2 * index : 2 * index + 2]
        x0, y0, step0, w0 = scans[0]
        x, y, step, w = scans[1]
        # Cross-convolve so both spectra see the same line spread.
        kernel = 0
        if isinstance(w, np.ndarray) and isinstance(w0, np.ndarray):

            def resample(k, dx, step):
                u = (np.arange(len(k)) - len(k) // 2) * dx
                n = int(u[-1] / step)
                v = np.interp(np.arange(-n, n + 1) * step, u, k)
                return v / v.sum()

            other = resample(w0, step0, step)
            y0 = convolve(y0, resample(w, step, step0))
            y = convolve(y, other)
            kernel = np.convolve(w, other)
        use = (x >= x0[0]) & (x <= x0[-1])
        x, y = x[use], y[use]
        ref = np.interp(x, x0, y0)
        decay = model["decay"]
        states = [
            envelope(
                x,
                family,
                g,
                hv,
                b["offsets"][g],
                b["widths"][g],
                b["mix"],
                kernel,
                step,
                b["tail"],
                b["split_shift"],
                b["branch_width"],
                b["adjustments"][g],
            )
            for g in (0, 1)
        ]
        if min(a["area"], b["area"]) <= 0:
            return None
        scale = b["area"] / a["area"]
        noise = np.sqrt(np.maximum(1, y + scale**2 * ref))
        direction = (states[1] - states[0]) * b["area"]
        direction += b["loss"] * transport(states[1] - states[0], step, decay)
        direction += b["step_height"] * integral(states[1] - states[0], step)
        energy, damping, amp = b["resonance"]
        direction += amp * oscillator(states[1] - states[0], step, energy, damping)
        if family.kinetic:
            direction += b["continuum"] * oscillator(states[1] - states[0], step, 18.0, 15.0)
            center, width, area = b["satellite"]
            direction += area * band(states[1] - states[0], step, center, width)
        q0, q1 = np.array(model["fractions"]) / 100
        rho = b["response"]
        direction *= rho / ((1 + (rho - 1) * q0) * (1 + (rho - 1) * q1))
        base = [
            ref,
            np.ones_like(x),
            x - x.mean(),
            (x - x.mean()) ** 2,
            transport(states[0] + states[1], step, decay),
            np.cumsum(ref - np.min(ref)),
        ]
        # First-order nuisance for residual rigid translation of the control.
        base.append(np.gradient(gaussian_filter1d(ref, max(1, 0.15 / step))))
        if family.kinetic:
            # Tangents to the peak profiles absorb small line shifts and width
            # differences but carry no additional integrated area.
            for profile in states:
                for order in (1, 2):
                    tangent = np.diff(profile, n=order, prepend=[profile[0]] * order)
                    base.append(tangent - np.trapezoid(tangent, x) * profile)
        if family.asymmetric:
            base.append(tail(states[0], step, 1.0) - states[0])
        if key == "ru3d":
            base.extend(line(x, c, w, 0.25) for c, w in [b["carbon"], (286.3, 1.5), (288.7, 1.6)])
        if b["source_peak"]:
            base.append(cobalt_metal(x, *b["source_peak"][2:], b["mix"]))
        if key == "co2p" and source == "primary" and len(channels) > 1:
            # Localize source-specific excess in the difference of differences.
            other = channels[1][2]
            matched = [np.interp(x, s[0], s[1]) for s in other]
            diff = y - scale * ref
            reference = matched[1] - scale * matched[0]
            excess = gaussian_filter1d(diff - reference * np.ptp(ref) / np.ptp(matched[0]), 0.4 / step)
            center = x[np.argmax(excess)]
            peak = line(x, center, 3, 0.25)
            base.extend([peak, np.gradient(peak), line(x, center + 2, 3, 0.25)])
        m = np.column_stack(base) / noise[:, None]
        z = np.column_stack([y, direction]) / noise[:, None]
        r, d = (z - m @ np.linalg.lstsq(m, z, rcond=None)[0]).T
        if d @ d < 1:
            return None
        blocks.append((key, source, r, d))
    precision = sum(d @ d for _, _, r, d in blocks)
    change = sum(r @ d for _, _, r, d in blocks) / precision
    rows = []
    for key, source, r, d in blocks:
        e = r - change * d
        rows.append(
            dict(
                region=key,
                source=source,
                delta=float(100 * (r @ d) / (d @ d)),
                se=float(100 / np.linalg.norm(d)),
                rms=float(np.sqrt(np.mean(e**2))),
                lag=float(np.corrcoef(e[1:], e[:-1])[0, 1]),
            )
        )
    rms = max(b["rms"] for b in rows)
    return dict(
        delta=float(change * 100),
        se=float(100 * max(1, rms) / np.sqrt(precision)),
        gain=float(change**2 * precision - np.log(sum(len(r) for _, _, r, d in blocks))),
        scans=rows,
    )


def exposure_series(obs, read):
    """One independent estimate per fresh spot. Never pair spots by row order."""
    name = "Pb 4f fresh"
    samples = {r: [] for r in ROLES}
    doses = set()
    family = FAMILIES["pb4f"]
    for label, m in obs[name].items():
        role = label.split("_")[0]
        if role not in samples or weak_signal(m):
            return None
        acq = m["acquisition"]
        doses.add((acq.get("exposure_start"), acq.get("exposure_end")))
        c = read(name, label)
        x, y = map(np.asarray, (c["x"], c["y"]))

        def residual(p):
            low, high, width, split, mix, amp, f, b, s, q, low_width = p
            u = x - x.mean()
            pred = b + s * u + q * u * u
            for center, weight, width in [(low, f, low_width), (high, 1 - f, width)]:
                pred += (
                    amp
                    * weight
                    * (line(x, center, width, mix) + family.ratio * line(x, center + split, width, mix))
                )
            return (pred - y) / np.sqrt(np.maximum(y, 1))

        result = least_squares(
            residual,
            [136.8, 138.5, 1.2, family.split, 0.2, np.ptp(y), 0.1, min(y), 0, 0, 1.0],
            bounds=(
                [136, 137.8, 0.5, family.split - 0.1, 0, 0, 0, 0, -np.inf, -np.inf, 0.5],
                [137.7, 139.4, 3, family.split + 0.1, 1, np.inf, 1, np.inf, np.inf, np.inf, 3],
            ),
            x_scale="jac",
        )
        rms = float(np.sqrt(np.mean(result.fun**2)))
        lag = float(np.corrcoef(result.fun[1:], result.fun[:-1])[0, 1])
        samples[role].append(
            dict(
                spot=label,
                low_percent=float(100 * result.x[6]),
                rms=rms,
                lag=lag,
                split=float(result.x[3]),
                converged=bool(result.success),
            )
        )
    if len(doses) != 1 or None in next(iter(doses)) or min(map(len, samples.values())) < 2:
        return None
    a, b = ([s["low_percent"] for s in samples[r]] for r in ROLES)
    changes = [
        float(np.mean(np.delete(b, j)) - np.mean(np.delete(a, i)))
        for i in range(len(a))
        for j in range(len(b))
    ]
    return dict(
        spots=samples,
        delta=float(np.mean(b) - np.mean(a)),
        interval=[min(changes), max(changes)],
        passed=all(
            s["converged"] and s["rms"] <= 1.5 and abs(s["lag"]) <= 0.4
            for group in samples.values()
            for s in group
        ),
    )
