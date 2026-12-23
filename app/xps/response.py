"""Instrument line-spread and inelastic transport on ascending binding energy."""

import numpy as np
from scipy.signal import lfilter


def response_kernel(curve, energy, step):
    """Interpolate local, area-normalized calibration lines after drift removal."""
    x, y = map(np.asarray, (curve["x"], curve["y"]))
    segments = np.split(np.arange(len(x)), np.flatnonzero(np.diff(x) > 1) + 1)
    radius = int(min(np.ptp(x[i]) for i in segments) / 2 / step)
    grid = np.arange(-radius, radius + 1) * step
    centers = []
    profiles = []
    for i in segments:
        edge = max(2, len(i) // 10)
        u = x[i]
        z = y[i] - np.linspace(np.mean(y[i[:edge]]), np.mean(y[i[-edge:]]), len(i))
        core = np.maximum(z - 0.01 * z.max(), 0)
        center = np.average(u, weights=core)
        profile = np.interp(grid, u - center, np.maximum(z, 0), left=0, right=0)
        profiles.append(profile / profile.sum())
        centers.append(center)
    kernel = np.array([np.interp(energy, centers, col) for col in zip(*profiles)])
    return kernel / kernel.sum()


def convolve(y, kernel):
    pad = len(kernel) // 2
    return np.convolve(np.pad(y, pad, mode="edge"), kernel, mode="valid")


def transport(y, step, scale):
    # Two successive exponential energy transfers give a gamma density.
    # Exclude zero-loss counts, already in the elastic term.
    a = np.exp(-step / scale)
    return lfilter([0, (1 - a) ** 2], [1, -2 * a, a * a], y)


def integral(y, step):
    return step * (np.cumsum(y) - 0.5 * y)


def observed_fraction(q, response):
    return response * q / (1 + (response - 1) * q)


def oscillator(y, step, energy, damping):
    """Causal three-parameter Tougaard form, amplitude profiled separately."""
    loss = np.arange(len(y)) * step
    kernel = loss / ((energy**2 - loss**2) ** 2 + (damping * loss) ** 2)
    return np.convolve(y, kernel / kernel.sum())[: len(y)]


def band(y, step, energy, width):
    """Finite-width excitation at positive energy loss."""
    loss = np.arange(len(y)) * step
    kernel = np.exp(-4 * np.log(2) * ((loss - energy) / width) ** 2)
    kernel[0] = 0.0
    return np.convolve(y, kernel / kernel.sum())[: len(y)]
