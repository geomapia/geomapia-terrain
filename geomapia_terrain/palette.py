# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Palette relative : les valeurs du raster ne sont jamais modifiées."""
from .language import tr as _t
import math

RELATIVE = [(0.0, '#328b53'), (0.18, '#69ad62'), (0.35, '#afca76'),
            (0.50, '#e5dc96'), (0.68, '#e4b969'), (0.85, '#cc8845'),
            (1.0, '#9b563a')]


def adaptive_stops(lo, hi, low, high):
    """Return increasing (altitude, hex color), including legend bounds."""
    if not all(math.isfinite(v) for v in (lo,hi,low,high)) or not low <= lo <= hi <= high or low >= high:
        raise ValueError(_t('gt261'))
    if lo == hi:
        return [(low, '#e5dc96'), (high, '#e5dc96')]
    stops = {lo + (hi-lo)*fraction: color for fraction,color in RELATIVE}
    stops[lo] = RELATIVE[0][1]
    stops[hi] = RELATIVE[-1][1]
    stops[low] = RELATIVE[0][1]
    stops[high] = RELATIVE[-1][1]
    return sorted(stops.items())
