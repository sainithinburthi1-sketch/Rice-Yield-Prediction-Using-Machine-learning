"""Validate small, simple GeoJSON field rings without extra dependencies."""
import math


def _cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])


def _intersects(a, b, c, d):
    def on_segment(p, q, r):
        return (abs(_cross(p, q, r)) < 1e-14
                and min(p[0], q[0]) <= r[0] <= max(p[0], q[0])
                and min(p[1], q[1]) <= r[1] <= max(p[1], q[1]))
    if any((on_segment(a, b, c), on_segment(a, b, d),
            on_segment(c, d, a), on_segment(c, d, b))):
        return True
    return (_cross(a,b,c)*_cross(a,b,d) < 0 and _cross(c,d,a)*_cross(c,d,b) < 0)


def validate_field(vertices, latitude, longitude):
    """GeoJSON coordinate order [longitude, latitude]; return an open ring."""
    if vertices is None:
        return None
    if not 3 <= len(vertices) <= 100:
        raise ValueError("Draw a field with 3–100 vertices")
    ring = [tuple(point) for point in vertices]
    if any(len(point) != 2 or not all(math.isfinite(v) for v in point)
           or not -180 <= point[0] <= 180 or not -90 <= point[1] <= 90 for point in ring):
        raise ValueError("Invalid field coordinates")
    if ring[0] == ring[-1]:
        ring.pop()
    if len(ring) < 3 or len(set(ring)) != len(ring):
        raise ValueError("Field vertices must be distinct")
    if any(abs(x - longitude) > 0.05 or abs(y - latitude) > 0.05 for x, y in ring):
        raise ValueError("Field boundary must be within 0.05° of its selected location")
    n = len(ring)
    for i in range(n):
        for j in range(i+2, n):
            if i == 0 and j == n-1:
                continue
            if _intersects(ring[i], ring[(i+1)%n], ring[j], ring[(j+1)%n]):
                raise ValueError("Field boundary must not intersect itself")
    # Shift coordinates first to avoid cancellation for small polygons.
    local = [(x-longitude, y-latitude) for x,y in ring]
    signed_area = sum(x*local[(i+1)%n][1] - y*local[(i+1)%n][0] for i,(x,y) in enumerate(local))/2
    area_ha = abs(signed_area) * 111_320**2 * math.cos(math.radians(latitude)) / 10_000
    if not 0.01 <= area_ha <= 500:
        raise ValueError("Field must cover approximately 0.01–500 hectares")
    return [list(point) for point in (ring if signed_area > 0 else reversed(ring))]
