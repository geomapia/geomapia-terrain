# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-or-later
"""Blockwise statistics on the original nDSM, by rasterized polygon ID."""
import numpy as np


class HeightStats:
    def __init__(self, n):
        self.count = np.zeros(n+1, dtype=np.int64)
        self.total = np.zeros(n+1, dtype=np.float64)
        self.minimum = np.full(n+1, np.inf)
        self.maximum = np.full(n+1, -np.inf)
        self.m2 = np.zeros(n+1, dtype=np.float64)
        self.mean = None

    def add(self, ids, values):
        if self.mean is not None:
            raise RuntimeError('Statistiques déjà finalisées.')
        if not len(ids):
            return
        # Unique IDs in the block avoid allocating full-length bincounts repeatedly.
        u, inv = np.unique(ids, return_inverse=True)
        self.count[u] += np.bincount(inv)
        self.total[u] += np.bincount(inv, weights=values)
        np.minimum.at(self.minimum, ids, values)
        np.maximum.at(self.maximum, ids, values)

    def finish_mean(self):
        if np.any(self.count[1:] == 0):
            raise RuntimeError('Au moins un polygone ne contient aucun pixel valide.')
        self.mean = np.zeros_like(self.total)
        np.divide(self.total, self.count, out=self.mean, where=self.count > 0)

    def add_variance(self, ids, values):
        if not len(ids):
            return
        u, inv = np.unique(ids, return_inverse=True)
        # Second pass, centered on actual mean, for numerical stability.
        self.m2[u] += np.bincount(inv, weights=(values-self.mean[ids])**2)

    def row(self, i):
        n = int(self.count[i])
        return (n, float(self.minimum[i]), float(self.maximum[i]),
                float(self.mean[i]), float(np.sqrt(self.m2[i]/n)))


def checked_block(ids, values, classes, expected_class):
    """Require a pixel-for-pixel match between vector IDs and valid raster cells."""
    valid = classes != 0
    if np.any((ids != 0) != valid):
        raise RuntimeError('Contrôle raster/vecteur : couverture des pixels différente.')
    ids = ids[valid].astype(np.int64, copy=False)
    values = values[valid].astype(np.float64, copy=False)
    if len(ids) and (ids.min() < 1 or ids.max() >= len(expected_class)):
        raise RuntimeError('Identifiant polygonal invalide.')
    if np.any(expected_class[ids] != classes[valid]):
        raise RuntimeError('Contrôle raster/vecteur : classes différentes.')
    return ids, values
