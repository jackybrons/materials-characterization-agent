"""Independent approximate priors, never spectra or fitted answers.

Each multiplet lists (energy, FWHM, relative weight). Fe, Co and Ni 2p3/2 (20 eV column where available), rounded
from Biesinger et al., Appl Surf Sci 257 (2011), DOI 10.1016/j.apsusc.2010.10.051.
Other families are approximate starting profiles, not certified reference scans.
Secondary 2p branches are approximate, not additional oxidation states.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Family:
    labels: tuple[str, str]
    lines: tuple
    split: float = 0
    ratio: float = 0
    asymmetric: bool = False
    kinetic: bool = False


FAMILIES = {
    "fe2p": Family(
        ("FeO 型", "Fe₂O₃ 型"),
        (
            (
                (708.4, 1.4, 24.2),
                (709.7, 1.6, 30.1),
                (710.9, 1.6, 14.5),
                (712.1, 2.9, 25.6),
                (715.4, 2.5, 5.6),
            ),
            (
                (709.8, 1.2, 27.4),
                (710.8, 1.3, 27.4),
                (711.8, 1.4, 20.3),
                (713, 1.4, 9.1),
                (714.1, 1.7, 5.1),
                (719.3, 2.2, 10),
            ),
        ),
        13.5,
        0.5,
    ),
    "ni2p": Family(
        ("NiO 型", "Ni(OH)₂ 型"),
        (
            (
                (853.7, 1.02, 14.3),
                (855.4, 3.25, 44.2),
                (860.9, 3.76, 34),
                (864, 2.04, 3.6),
                (866.3, 2.44, 3.9),
            ),
            (
                (854.9, 1.16, 7.4),
                (855.7, 2.29, 45.3),
                (857.7, 1.59, 3),
                (860.5, 1.06, 1.4),
                (861.5, 4.65, 39.2),
                (866.5, 3.01, 3.7),
            ),
        ),
    ),
    "co2p": Family(
        ("混合氧化钴型", "CoO 型"),
        (
            (
                (779.6, 1.39, 40.5),
                (780.9, 1.62, 29.1),
                (782.2, 2.18, 15.2),
                (785.2, 4.44, 8.1),
                (789.5, 3.29, 7.2),
            ),
            ((780, 2.24, 46.6), (782.1, 2.66, 25.7), (785.5, 2.29, 1.6), (786.5, 4.98, 26.1)),
        ),
        15.3,
        0.5,
    ),
    "pb4f": Family(("低结合能 Pb", "高结合能 Pb"), (((136.8, 1, 1),), ((138.5, 1.2, 1),)), 4.86, 0.75, True),
    "ru3p": Family(("低结合能 Ru", "高结合能 Ru"), (((461.7, 2, 1),), ((463.5, 2.6, 1),)), asymmetric=True),
    "ru3d": Family(("低结合能 Ru", "高结合能 Ru"), (((280, 1, 1),), ((281, 1.4, 1),)), 4.17, 2 / 3, True),
    # Biesinger, Surf. Interface Anal. 49 (2017), Cu LMM component fits.
    "culmm": Family(
        ("金属铜型", "低动能铜包络"),
        (
            (
                (918.64, 0.84, 23),
                (921.35, 1.28, 13),
                (919.70, 1.11, 10),
                (918.09, 2.32, 29),
                (916.20, 1.10, 6),
                (914.26, 2.78, 18),
                (910.94, 1.42, 1),
            ),
            ((916.86, 1.57, 23), (921.74, 2.20, 5), (917.95, 4.01, 55), (913.19, 4.10, 17)),
        ),
        kinetic=True,
    ),
    "znlmm": Family(("金属锌型", "氧化锌型"), (((992, 1.8, 1),), ((988.5, 2.3, 1),)), kinetic=True),
    "zn2p": Family(("低结合能 Zn", "高结合能 Zn"), (((1021.5, 1.3, 1),), ((1022, 1.5, 1),))),
}


# Co(0) primary and plasmon satellites from the same independent Co table.
CO_METAL = ((778.1, 0.75, 81), (781.1, 3.0, 11), (783.1, 3.0, 8))
