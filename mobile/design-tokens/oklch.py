"""OKLCH <-> sRGB maths (Björn Ottosson's OKLab), gamut mapping and WCAG contrast.

Stdlib only, so the token build needs no Style Dictionary / Culori install.
"""

from __future__ import annotations

import math
from typing import Tuple

RGB = Tuple[float, float, float]


def _to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_gamma(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def oklch_to_linear_srgb(l: float, c: float, h: float) -> RGB:
    a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
    l_ = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m_ = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s_ = (l - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l_ - 3.3077115913 * m_ + 0.2309699292 * s_,
            -1.2684380046 * l_ + 2.6097574011 * m_ - 0.3413193965 * s_,
            -0.0041960863 * l_ - 0.7034186147 * m_ + 1.7076147010 * s_)


def _in_gamut(rgb: RGB) -> bool:
    return all(-1e-4 <= x <= 1 + 1e-4 for x in rgb)


def oklch_to_srgb(l: float, c: float, h: float) -> Tuple[RGB, float]:
    """sRGB 0–1 and the chroma actually used: out-of-gamut colours keep L and H and
    lose chroma (binary search) instead of clipping channels, so hue never shifts."""
    lin = oklch_to_linear_srgb(l, c, h)
    if not _in_gamut(lin):
        lo, hi = 0.0, c
        for _ in range(30):
            mid = (lo + hi) / 2
            if _in_gamut(oklch_to_linear_srgb(l, mid, h)):
                lo = mid
            else:
                hi = mid
        c = lo
        lin = oklch_to_linear_srgb(l, c, h)
    return tuple(min(1.0, max(0.0, _to_gamma(min(1.0, max(0.0, x))))) for x in lin), c


def hex_of(rgb: RGB) -> int:
    r, g, b = (round(x * 255) for x in rgb)
    return (r << 16) | (g << 8) | b


def srgb_to_oklch(hex_value: int) -> Tuple[float, float, float]:
    r, g, b = (_to_linear(((hex_value >> s) & 0xFF) / 255) for s in (16, 8, 0))
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return L, math.hypot(A, B), math.degrees(math.atan2(B, A)) % 360


def luminance(hex_value: int) -> float:
    r, g, b = (_to_linear(((hex_value >> s) & 0xFF) / 255) for s in (16, 8, 0))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: int, bg: int) -> float:
    a, b = sorted((luminance(fg), luminance(bg)), reverse=True)
    return (a + 0.05) / (b + 0.05)
