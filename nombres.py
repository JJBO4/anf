"""Divide el pavimento de rodaje segun las lineas centrales con nombre, para que el ND indique la calle correcta."""
import copy, math
import shapely
from shapely.geometry import MultiPoint, mapping, shape
from shapely.ops import unary_union

def proyeccion(lat0):
    k = [111320 * math.cos(math.radians(lat0)), 111320]
    return (lambda g: shapely.transform(g, lambda c: c * k)), (lambda g: shapely.transform(g, lambda c: (c / k).round(7)))

def lineas_por_nombre(capas, m):
    """Lineas centrales en metros, agrupadas por nombre."""
    r = {}
    for f in capas["taxiwayguidanceline"]["features"] + capas.get("_red", {}).get("features", []):
        n = (f["properties"].get("idlin") or "").strip()
        if n and f["geometry"]["type"] == "LineString" and len(f["geometry"]["coordinates"]) > 1:
            r.setdefault(n, []).append(m(shape(f["geometry"])))
    return {n: unary_union(v) for n, v in r.items()}

def _partes(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 0.5]

def _dividir(pol, dentro):
    puntos, dueno = [], {}
    for n, g in dentro.items():
        for l in getattr(g, "geoms", [g]):
            pasos = max(1, int(l.length / 4))
            for i in range(pasos + 1):
                p = l.interpolate(i / pasos, normalized=True); c = (round(p.x, 2), round(p.y, 2))
                if c not in dueno: dueno[c] = n; puntos.append(c)
    celdas = shapely.voronoi_polygons(MultiPoint(puntos), extend_to=pol, ordered=True)
    zona = {}
    for c, celda in zip(puntos, celdas.geoms): zona.setdefault(dueno[c], []).append(celda)
    piezas = [(n, p) for n, cs in zona.items() for p in _partes(unary_union(cs).intersection(pol))]
    grandes = [[n, p] for n, p in piezas if p.area >= 400]
    if not grandes: return []
    for n, p in piezas:  # un retazo suelto se une a la pieza con la que comparte mas borde
        if p.area >= 400: continue
        j = max(range(len(grandes)), key=lambda i: grandes[i][1].buffer(.05).intersection(p.buffer(.05)).area)
        u = unary_union([grandes[j][1], p])
        if u.geom_type == "Polygon": grandes[j][1] = u
        else: grandes.append([n, p])
    limpias = shapely.coverage_simplify([p for _, p in grandes], 4, simplify_boundary=False); grandes = [[n, p] for (n, _), p in zip(grandes, limpias)]; limpias = shapely.coverage_simplify([p for _, p in grandes], 0.4)
    return [(n, q) for (n, _), g in zip(grandes, limpias) for q in _partes(g)]

def dividir(capas):
    """Modifica taxiwayelement. Devuelve cuantos poligonos habia y cuantos quedan."""
    capa = capas["taxiwayelement"]; fs = capa["features"]
    if not fs: return [0, 0]
    m, g = proyeccion(shape(fs[0]["geometry"]).centroid.y)
    lineas = lineas_por_nombre(capas, m); nuevas = []
    for f in fs:
        pol = shapely.make_valid(m(shape(f["geometry"])))
        dentro = {n: l.intersection(pol) for n, l in lineas.items() if l.intersects(pol)}
        dentro = {n: l for n, l in dentro.items() if l.length > 12}; dentro = {n: unary_union([x for x in getattr(l, "geoms", [l]) if x.geom_type == "LineString"]) for n, l in dentro.items()}
        res = _dividir(pol, dentro) if len(dentro) > 1 else []
        if not res:
            if len(dentro) == 1 and next(iter(dentro.values())).length > 25: f["properties"]["idlin"] = next(iter(dentro))
            nuevas.append(f); continue
        for n, p in res:
            q = copy.deepcopy(f); q["geometry"] = mapping(g(p)); c = g(p.representative_point())
            q["geometry"]["coordinates"] = [[list(x) for x in a] for a in q["geometry"]["coordinates"]]
            q["properties"].update(idlin=n, centroid={"type": "Point", "coordinates": [c.x, c.y]}); nuevas.append(q)
    antes = len(fs)
    for i, f in enumerate(nuevas): f["properties"]["id"] = 14000001 + i
    capa["features"] = nuevas
    return [antes, len(nuevas)]
