"""Completa nombres de calles y salidas con la red de rodaje del propio aeropuerto y con OpenStreetMap."""
import re
import shapely
from shapely.geometry import Point, mapping, shape
from nombres import lineas_por_nombre, proyeccion

VACIOS = re.compile(r"(TAXI ?(WAY|LANE)?|TWY|APRON|RAMP|GATE|NONE|NULL|UNNAMED|UNKNOWN|N/?A|PATH.*|NEW.*|START|END|\?+|_+|-+)( ?\d+)?")

def limpiar(n):
    """'Taxiway A' pasa a 'A'; un rotulo generico como 'taxi_12' queda vacio."""
    n = re.sub(r"\s+", " ", str(n or "").replace("_", " ")).strip().upper()
    n = re.sub(r"^(TAXIWAY|TAXILANE|TWY|TWR?Y)[ -]+(?=\S)", "", n)
    return None if not n or VACIOS.fullmatch(n) or ";" in n or len(n) > 12 else n

def _linea(n, c): return {"type": "Feature", "properties": {"idlin": n}, "geometry": {"type": "LineString", "coordinates": c}}

def de_red(red, extremos):
    """Tramos de rodaje con nombre de la red (asrnedge), sin pistas ni puestos."""
    r = []
    for e in red.get("features", []):
        p = e["properties"]; n = limpiar(p.get("idnetwrk"))
        if n and p.get("edgetype") in (0, 2) and e["geometry"]["type"] == "LineString" and n not in extremos and not re.search(r"\d\d?[LCR]?[./]\d", n): r.append(_linea(n, e["geometry"]["coordinates"]))
    return r

def estricto(n):
    """Nombre de OpenStreetMap con forma de calle de rodaje; descarta 'Parallel', 'GATE-2' y similares."""
    n = limpiar(n); n = re.sub(r"^([A-Z]+)-(\d+[A-Z]?)$", r"\1\2", n) if n else None
    return n if n and re.fullmatch(r"[A-Z]{1,3}\d{0,3}[A-Z]?|\d{1,2}[A-Z]?", n) and not n.startswith("GAT") else None

def _pares(fs, m): return [(f["properties"]["idlin"], m(shape(f["geometry"]))) for f in fs if f["properties"].get("idlin") and f["geometry"]["type"] == "LineString" and len(f["geometry"]["coordinates"]) > 1]

def _votos(l, lineas, arbol, ancho):
    franja = l.buffer(ancho, quad_segs=2); v = {}
    for i in arbol.query(franja):
        k = lineas[i][0]; v[k] = v.get(k, 0) + lineas[i][1].intersection(franja).length
    return v

def comparar(a, b):
    """Que parte de las lineas b, donde corren junto a las lineas a, lleva el mismo nombre. Devuelve (porcentaje, metros, diferencias, nombres de a que nunca coinciden)."""
    if not a or not b: return None, 0, [], set()
    arbol = shapely.STRtree([l for _, l in a]); bien = total = 0; dif, vistos, buenos = {}, set(), set()
    for n, l in b:
        v = _votos(l, a, arbol, 8)
        if not v: continue
        k = max(v, key=v.get); t = min(v[k], l.length)
        if t < 15: continue
        total += t; vistos.add(k)
        if v.get(n, 0) > .5 * t: bien += t; buenos.add(n)
        else: dif[f"{k}>{n}"] = dif.get(f"{k}>{n}", 0) + t
    return (round(100 * bien / total) if total > 300 else None), round(total), sorted(dif, key=dif.get, reverse=True)[:6], vistos - buenos

def completar(capas, red, osm):
    """Reune en capas['_lineas'] la mejor linea con nombre para cada tramo y corrige guias, salidas y red. Devuelve un resumen."""
    originales = [f["properties"].get("idlin") for f in capas["runwayexitline"]["features"]]
    for k in ("taxiwayelement", "taxiwayguidanceline", "runwayexitline", "taxiwayholdingposition"):
        for f in capas[k]["features"]: f["properties"]["idlin"] = limpiar(f["properties"].get("idlin"))
    m, g = proyeccion(capas["aerodromereferencepoint"]["features"][0]["geometry"]["coordinates"][1]); guias = capas["taxiwayguidanceline"]["features"]
    propias, deosm = _pares(guias, m) + _pares(red, m), _pares(osm, m); acuerdo, junto, dif, falsos = comparar(propias, deosm)
    # Si OpenStreetMap cubre bien el aeropuerto y contradice al mapa, manda OpenStreetMap; si coinciden, manda el mapa.
    manda = bool(acuerdo is not None and acuerdo < 85 and junto > 800 and len({n for n, _ in deosm}) >= 3 and sum(l.length for _, l in deosm) > .4 * sum(l.length for _, l in propias))
    if manda:  # nombres que OpenStreetMap contradice en todo el aeropuerto
        for f in guias + red + capas["taxiwayelement"]["features"] + capas["taxiwayholdingposition"]["features"]:
            if f["properties"].get("idlin") in falsos: f["properties"]["idlin"] = None
    lineas = []
    for fuente in ([deosm, _pares(guias, m), _pares(red, m)] if manda else [_pares(guias, m), _pares(red, m), deosm]):
        ya = shapely.union_all([l.buffer(15, quad_segs=2) for _, l in lineas]) if lineas else None
        for n, l in fuente:
            resto = l.difference(ya) if ya else l
            lineas += [(n, x) for x in getattr(resto, "geoms", [resto]) if x.geom_type == "LineString" and (x.length > 20 or not ya)]
    res = {"manda": "osm" if manda else "mapa", "acuerdo": acuerdo, "diferencias": dif, "guias": 0, "salidas": 0}
    if not lineas:
        for f, n in zip(capas["runwayexitline"]["features"], originales): f["properties"]["idlin"] = n
        return res
    capas["_lineas"] = {"features": [_linea(n, [list(c) for c in g(l).coords]) for n, l in lineas]}
    arbol = shapely.STRtree([l for _, l in lineas]); pistas = shapely.union_all([shapely.make_valid(m(shape(r["geometry"]))).buffer(3) for r in capas["runwayelement"]["features"]])
    def renombrar(fs, fuera):
        n = 0
        for f in fs:
            p = f["properties"]
            if f["geometry"]["type"] != "LineString" or len(f["geometry"]["coordinates"]) < 2 or (p.get("idlin") and not manda): continue
            l = m(shape(f["geometry"])); l = l.difference(pistas) if fuera else l
            if l.length < 5: continue
            v = _votos(l, lineas, arbol, 9); k = max(v, key=v.get) if v else None
            if k and v[k] > .5 * l.length and k != p.get("idlin"): p["idlin"] = k; n += 1
        return n
    res["guias"] = renombrar(guias, False); res["salidas"] = renombrar(capas["runwayexitline"]["features"], True); renombrar(red, True)
    nombres = lineas_por_nombre(capas, m)
    for f, antes in zip(capas["runwayexitline"]["features"], originales):
        p = f["properties"]
        if p["idlin"] or f["geometry"]["type"] != "LineString": continue
        fin = m(Point(f["geometry"]["coordinates"][-1])); k = min(nombres, key=lambda x: nombres[x].distance(fin))
        if nombres[k].distance(fin) < 12: p["idlin"] = k; res["salidas"] += 1
        else: p["idlin"] = antes
    return res

def calidad(capas, osm):
    """Porcentaje de calles con nombre cuyo pavimento dice lo mismo: contra las lineas del mapa y contra OpenStreetMap."""
    pol = [f for f in capas["taxiwayelement"]["features"]]
    if not pol: return {}
    m, _ = proyeccion(capas["aerodromereferencepoint"]["features"][0]["geometry"]["coordinates"][1])
    gs = [shapely.make_valid(m(shape(f["geometry"]))) for f in pol]; arbol = shapely.STRtree(gs)
    def medir(lineas):
        bien = total = 0
        for n, l in lineas:
            for i in arbol.query(l):
                t = l.intersection(gs[i]).length; total += t
                if pol[i]["properties"].get("idlin") == n: bien += t
        return round(100 * bien / total) if total > 100 else None
    propias = [(f["properties"]["idlin"], m(shape(f["geometry"]))) for f in (capas.get("_lineas") or capas["taxiwayguidanceline"])["features"] if f["properties"].get("idlin")]
    area = sum(x.area for x in gs); conn = sum(x.area for f, x in zip(pol, gs) if f["properties"].get("idlin"))
    return {"coincide": medir(propias), "osm": medir([(f["properties"]["idlin"], m(shape(f["geometry"]))) for f in osm if len(f["geometry"]["coordinates"]) > 1]), "con_nombre": round(100 * conn / area) if area else 0}
