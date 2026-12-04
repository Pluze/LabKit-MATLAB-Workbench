"""Structured surface data and orthographic projection for the Qt target."""
import numpy as np

from matlab_values import NumericalError, Unsupported


def surface_coordinates(x, y, z, colors):
    z = np.asarray(z)
    if z.dtype.kind not in "iuf" or z.ndim != 2 or min(z.shape) < 2:
        raise NumericalError("Surface ZData requires a real matrix with at least two rows and columns.")
    x, y, colors = (np.asarray(value) for value in (x, y, colors))
    if any(value.dtype.kind not in "iuf" for value in (x, y, colors)):
        raise NumericalError("Surface coordinates and CData must be real numeric values.")
    rows, columns = z.shape
    if x.shape != z.shape and x.shape in ((columns,), (1, columns), (columns, 1)):
        x = np.broadcast_to(x.reshape(1, columns), z.shape)
    if y.shape != z.shape and y.shape in ((rows,), (1, rows), (rows, 1)):
        y = np.broadcast_to(y.reshape(rows, 1), z.shape)
    if x.shape != z.shape or y.shape != z.shape:
        raise NumericalError("Surface coordinate vectors or grids must match ZData.")
    if colors.shape not in (z.shape, (*z.shape, 3)):
        raise Unsupported("Surface CData requires one scalar or RGB color per vertex")
    if colors.ndim == 3 and not np.all((colors >= 0) & (colors <= 1)):
        raise Unsupported("Surface truecolor CData requires RGB values in [0, 1]")
    return np.stack((x, y, z), axis=-1).astype(float), colors.copy()


def project_surface(vertices, colors, azimuth, elevation, palette, limits=None):
    azimuth, elevation = np.deg2rad((azimuth, elevation))
    horizontal = np.array([np.cos(azimuth), np.sin(azimuth), 0.])
    camera = np.array([np.sin(azimuth) * np.cos(elevation),
                       -np.cos(azimuth) * np.cos(elevation), np.sin(elevation)])
    vertical = np.cross(camera, horizontal)
    projected = vertices @ np.stack((horizontal, vertical, camera), axis=-1)
    faces = np.stack((projected[:-1, :-1], projected[:-1, 1:],
                      projected[1:, 1:], projected[1:, :-1]), axis=-2)
    flat_colors = colors[:-1, :-1]
    valid = np.isfinite(faces).all(axis=(-2, -1))
    if colors.ndim == 2:
        if palette is None:
            raise Unsupported("Scalar surface CData requires an explicit axes colormap")
        valid &= np.isfinite(flat_colors)
        finite = colors[np.isfinite(colors)]
        if not finite.size:
            return ()
        low, high = (finite.min(), finite.max()) if limits is None else limits
        scaled = np.zeros(np.count_nonzero(valid)) if low == high else (flat_colors[valid] - low) / (high - low)
        indices = np.minimum((np.clip(scaled, 0, 1) * len(palette)).astype(int), len(palette) - 1)
        rgb = palette[indices]
    else:
        rgb = flat_colors[valid]
    faces = faces[valid]
    if not len(faces):
        return ()
    order = np.argsort(faces[:, :, 2].mean(axis=1), kind="stable")
    return tuple((faces[index, :, :2], rgb[index]) for index in order)
