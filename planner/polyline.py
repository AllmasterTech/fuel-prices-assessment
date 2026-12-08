import numpy as np

from common.geo import MILES_PER_DEGREE, FloatArray


def decode_polyline(encoded: str) -> FloatArray:
    """Decode a precision-5 polyline into an (n, 2) array of latitude and longitude."""
    if not encoded:
        return np.empty((0, 2))
    values = np.frombuffer(encoded.encode("ascii"), dtype=np.uint8).astype(np.int64) - 63
    is_last = values < 32
    starts = np.concatenate(([0], np.flatnonzero(is_last)[:-1] + 1))
    group = np.cumsum(np.concatenate(([0], is_last[:-1])))
    shifts = 5 * (np.arange(len(values)) - starts[group])
    numbers = np.add.reduceat((values & 31) << shifts, starts)
    deltas = np.where(numbers & 1, ~(numbers >> 1), numbers >> 1)
    return np.asarray(np.cumsum(deltas.reshape(-1, 2), axis=0) / 1e5, dtype=np.float64)


def cumulative_miles(coordinates: FloatArray) -> FloatArray:
    if len(coordinates) < 2:
        return np.zeros(len(coordinates))
    latitudes = np.radians((coordinates[1:, 0] + coordinates[:-1, 0]) / 2)
    deltas = np.diff(coordinates, axis=0)
    lengths = np.hypot(deltas[:, 0], deltas[:, 1] * np.cos(latitudes)) * MILES_PER_DEGREE
    return np.concatenate(([0.0], np.cumsum(lengths)))
