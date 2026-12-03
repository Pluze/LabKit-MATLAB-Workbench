"""Synthetic Intan RHS records shared by build and deployment checks."""
from struct import pack

import numpy as np


def qstring(value):
    encoded = value.encode("utf-16-le")
    return pack("<I", len(encoded)) + encoded


def synthetic_header():
    header = pack("<Ihhfh8fhffhhfff", 0xD69127AC, 3, 4, 30000, 1,
                  0, 1, 1, 7500, 0, 1, 1, 7500, 1, 1000, 1000, 0, 0, 1e-6, 0, 0)
    header += qstring("Synthetic") + qstring("") + qstring("") + pack("<hh", 1, 0) + qstring("n/a")
    channels = [("Σ1", 0, 1), ("ADC1", 3, 1), ("DAC1", 4, 1),
                ("DIN1", 5, 1), ("DIN2", 5, 1), ("DOUT1", 6, 1), ("Disabled", 0, 0)]
    header += pack("<h", 1) + qstring("Port A") + qstring("A") + pack("<hhh", 1, len(channels), 2)
    for position, (name, kind, enabled) in enumerate(channels):
        header += qstring(name) * 2 + pack("<11hff", position, position, kind, enabled,
                                           position, 0, 0, 0, 0, 0, 0, 0., 0.)
    return header


def synthetic_waveforms():
    return synthetic_header() + b"".join(
        np.arange(block * 128, (block + 1) * 128, dtype="<i4").tobytes()
        + np.vstack((
            np.full(128, 32768 + 3 + block), np.full(128, 512 + 2 + block),
            np.full(128, 0x8102 if block == 0 else 3), np.full(128, 32768 + 5),
            np.full(128, 32768 - 5), np.full(128, 1 << (3 if block == 0 else 4)),
            np.full(128, 1 << 5),
        )).astype("<u2").tobytes() for block in range(2)
    ) + b"partial"
