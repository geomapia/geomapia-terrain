# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single source of truth for the discrete nDSM raster and vector palette."""
import numpy as np

THRESHOLDS = (0, 1, 3, 5, 10, 20, 30)
COLORS = ('#bcbcbc','#f5f5dc','#e7ce77','#b3ce65','#65a849','#26733a','#104025','#762c89')
LABELS = ('< 0 m','0–1 m','1–3 m','3–5 m','5–10 m','10–20 m','20–30 m','≥ 30 m')


def classify(values, mask=None, nodata=None):
    """Zero = invalid; 1..8 = lower-inclusive classes, except class 1."""
    valid = np.isfinite(values)
    if mask is not None:
        valid &= mask != 0
    if nodata is not None:
        valid &= values != nodata
    out = np.zeros(values.shape, dtype=np.uint8)
    out[valid] = np.searchsorted(THRESHOLDS, values[valid], side='right') + 1
    return out
