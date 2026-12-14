"""Planar polygon values and operations on MATLAB coordinates."""
import numpy as np
import shapely as sh
from shapely import affinity

from matlab_values import StructVector, NumericalError, Unsupported


def parts(g):
    if g.is_empty:
        return []
    if isinstance(g, sh.Polygon):
        return [g]
    return [p for child in getattr(g, "geoms", ()) for p in parts(child)]


def rings(g):
    polygons = parts(g)
    return [p.exterior for p in polygons] + [h for p in polygons for h in p.interiors]


def vertices(loops, closed):
    rows = []
    for ring in loops:
        if rows:
            rows.append([[np.nan, np.nan]])
        xy = np.asarray(ring.coords)
        rows.append(xy if closed else xy[:-1])
    return np.vstack(rows) if rows else np.empty((0, 2))


class Polygon(dict):
    def __init__(self, geometry):
        pieces = parts(geometry)
        g = pieces[0] if len(pieces) == 1 else sh.MultiPolygon(pieces)
        self.geometry = sh.orient_polygons(g, exterior_cw=True)
        loops = rings(self.geometry)
        super().__init__(Vertices=vertices(loops, False), NumRegions=len(pieces),
                         NumHoles=len(loops) - len(pieces))

    def __deepcopy__(self, memo):
        # Shapely geometries are immutable. Keep the public coordinate array independent.
        result = Polygon.__new__(Polygon)
        result.geometry = self.geometry
        dict.__init__(result, self, Vertices=self["Vertices"].copy())
        return result

    def __setitem__(self, name, value):
        if name != "Vertices":
            raise NumericalError("Only polygon vertices are writable")
        updated = polyshape(value, Simplify=False, KeepCollinearPoints=True)
        self.geometry = updated.geometry
        self.update(updated)

    def boundaries(self):
        return [np.asarray(r.coords) for r in rings(self.geometry)]

    def triangles(self):
        return triangulation(self)

    def intersection(self, other):
        return Polygon(self.geometry.intersection(single(other).geometry))


def single(value):
    if isinstance(value, StructVector) and len(value) == 1:
        value = value[0]
    if not isinstance(value, Polygon):
        raise Unsupported("Expected one polyshape")
    return value


def polyshape(x=None, y=None, *, Simplify=True, KeepCollinearPoints=False):
    if x is None:
        return Polygon(sh.Polygon())
    xy = np.asarray(x) if y is None else np.column_stack((np.ravel(x), np.ravel(y)))
    if xy.ndim != 2 or xy.shape[1] != 2 or np.isinf(xy).any():
        raise NumericalError("Expected two finite coordinate columns with NaN separators")
    g = sh.Polygon()
    for block in np.split(xy, np.flatnonzero(np.isnan(xy).any(axis=1))):
        block = block[np.isfinite(block).all(axis=1)]
        if len(block) < 3:
            continue
        piece = sh.Polygon(block)
        if Simplify and not piece.is_valid:
            piece = sh.make_valid(piece)
        g = piece if g.is_empty else g.symmetric_difference(piece)
    if Simplify and not KeepCollinearPoints:
        g = g.simplify(0)
    return Polygon(g)


def area(p):
    return single(p).geometry.area


def centroid(p):
    c = single(p).geometry.centroid
    return (np.nan, np.nan) if c.is_empty else (c.x, c.y)


def boundingbox(p):
    shapes = p if isinstance(p, StructVector) else [p]
    bounds = sh.total_bounds([single(v).geometry for v in shapes])
    return bounds[::2], bounds[1::2]


def numboundaries(p):
    return len(rings(single(p).geometry))


def boundary(p, index=None):
    loops = rings(single(p).geometry)
    if index is not None:
        if not 1 <= index <= len(loops) or int(index) != index:
            raise NumericalError("Invalid boundary index")
        loops = [loops[int(index)-1]]
    xy = vertices(loops, True)
    return xy[:, :1], xy[:, 1:]


def regions(p):
    return StructVector([Polygon(g) for g in parts(single(p).geometry)], column=True)


def holes(p):
    return StructVector([Polygon(sh.Polygon(h)) for g in parts(single(p).geometry)
                         for h in g.interiors], column=True)


def issimplified(p):
    return single(p).geometry.is_valid


def isinterior(p, x, y):
    return sh.intersects_xy(single(p).geometry, x, y)


def overlaps(p, q):
    if isinstance(q, StructVector):
        return np.array([overlaps(p, other) for other in q]).reshape(q.shape)
    return single(p).geometry.intersection(single(q).geometry).area > 0


def subtract(p, q):
    return Polygon(single(p).geometry.difference(single(q).geometry))


def union(p, q):
    return Polygon(single(p).geometry.union(single(q).geometry))


def translate(p, offset):
    return Polygon(affinity.translate(single(p).geometry, *np.ravel(offset)))


def rotate(p, angle, pivot=(0, 0)):
    return Polygon(affinity.rotate(single(p).geometry, float(angle), origin=tuple(np.ravel(pivot))))


def scale(p, factor, pivot=(0, 0)):
    return Polygon(affinity.scale(single(p).geometry, factor, factor, origin=tuple(np.ravel(pivot))))


def triangulation(p):
    triangles = sh.constrained_delaunay_triangles(single(p).geometry)
    return np.asarray([np.asarray(t.exterior.coords)[:3] for t in triangles.geoms]).reshape(-1, 3, 2)


def incenter(triangles):
    a, b, c = triangles.transpose(1, 0, 2)
    edges = np.stack((b-c, c-a, a-b), axis=1)
    lengths = np.linalg.norm(edges, axis=2)
    perimeter = lengths.sum(axis=1, keepdims=True)
    centers = (triangles * lengths[:, :, None]).sum(axis=1) / perimeter
    twice_area = np.abs(np.linalg.det(edges[:, :2]))
    return centers, twice_area[:, None] / perimeter
