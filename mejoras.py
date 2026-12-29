"""Sigue las lineas centrales con nombre desde la pista hacia afuera, para obtener salidas utilizables por el BTV."""
import heapq
import shapely
from shapely.geometry import LineString
from shapely.ops import linemerge
from nombres import dividir, lineas_por_nombre, proyeccion
from salidas import agregar

def _camino(tramos, eje, borde, lejos):
    """Camino mas corto desde el punto mas cercano al eje hasta uno alejado de la pista."""
    red = {}
    for t in tramos:
        c = [(round(x, 1), round(y, 1)) for x, y in t.coords]
        for a, b, p in ((c[0], c[-1], c), (c[-1], c[0], c[::-1])): red.setdefault(a, []).append((b, t.length, p))
    d = {n: eje.distance(shapely.Point(n)) for n in red}; ini = min(d, key=d.get)
    if d[ini] > borde: return None
    cola, visto = [(0, ini, [ini])], set()
    while cola:
        l, n, p = heapq.heappop(cola)
        if n in visto: continue
        visto.add(n)
        if d[n] >= lejos: return p
        for b, m, q in red[n]:
            if b not in visto: heapq.heappush(cola, (l + m, b, p + q[1:]))

def _candidatas(capas):
    umb = {t["properties"]["idthr"]: t["geometry"]["coordinates"] for t in capas["runwaythreshold"]["features"]}
    pistas = {r["properties"].get("idrwy") or "": r["properties"].get("width") or 45 for r in capas["runwayelement"]["features"]}
    r = []
    for pista, ancho in pistas.items():
        e = pista.split(".")
        if len(e) != 2 or any(x not in umb for x in e): continue
        m, g = proyeccion(umb[e[0]][1]); eje = m(LineString([umb[x] for x in e])); zona = eje.buffer(ancho / 2 + 130)
        for n, l in lineas_por_nombre(capas, m).items():
            if not l.intersects(eje.buffer(ancho / 2 + 3)): continue
            c = shapely.set_precision(l, .1).intersection(zona); c = linemerge(c) if c.geom_type == "MultiLineString" else c
            grupos = []
            for t in [x for x in getattr(c, "geoms", [c]) if x.geom_type == "LineString"]:
                juntos = [k for k in grupos if any(t.distance(x) < .2 for x in k)]
                grupos = [k for k in grupos if k not in juntos] + [sum(juntos, []) + [t]]
            for k in grupos:
                p = _camino(k, eje, ancho / 2 + 3, ancho / 2 + 25)
                if not p or len(p) < 2: continue
                base = eje.interpolate(eje.project(shapely.Point(p[0]))); q = [(base.x, base.y)] + p
                r.append({"geometry": {"type": "LineString", "coordinates": [list(x) for x in g(LineString(q)).coords]}, "properties": {"idlin": n}})
    return r

def mejorar(ic, capas, topa):
    """Agrega salidas y corrige nombres. Ante un error deja el mapa como estaba y lo anota en el informe."""
    try: return {"salidas": agregar(ic, capas, topa, {"features": _candidatas(capas) + _candidatas({**capas, "_lineas": None})}), "calles": dividir(capas)}
    except Exception as e: return {"error": repr(e)}
