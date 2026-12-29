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

def completar(capas, red, osm):
    """Pone nombre a lo anonimo y deja en capas['_red'] las calles que no tienen linea pintada. Devuelve un resumen."""
    originales = [f["properties"].get("idlin") for f in capas["runwayexitline"]["features"]]
    for k in ("taxiwayelement", "taxiwayguidanceline", "runwayexitline", "taxiwayholdingposition"):
        for f in capas[k]["features"]: f["properties"]["idlin"] = limpiar(f["properties"].get("idlin"))
    guias = [f for f in capas["taxiwayguidanceline"]["features"] if f["geometry"]["type"] == "LineString" and len(f["geometry"]["coordinates"]) > 1]
    m, g = proyeccion(capas["aerodromereferencepoint"]["features"][0]["geometry"]["coordinates"][1])
    res = {"guias": 0, "salidas": 0}; sobra = []
    for fuente in (red, osm):
        fuente = [f for f in fuente if len(f["geometry"]["coordinates"]) > 1]
        if not fuente: continue
        gs = [m(shape(f["geometry"])) for f in fuente]; arbol = shapely.STRtree(gs)
        for f in guias:
            if f["properties"]["idlin"]: continue
            l = m(shape(f["geometry"])); franja = l.buffer(9, quad_segs=2); votos = {}
            for i in arbol.query(franja): k = fuente[i]["properties"]["idlin"]; votos[k] = votos.get(k, 0) + gs[i].intersection(franja).length
            k = max(votos, key=votos.get) if votos else None
            if k and votos[k] > .6 * l.length: f["properties"]["idlin"] = k; res["guias"] += 1
        ya = shapely.union_all([m(shape(f["geometry"])).buffer(15, quad_segs=2) for f in guias if f["properties"]["idlin"]] + [x.buffer(15, quad_segs=2) for _, x in sobra])
        for f, l in zip(fuente, gs):
            resto = l.difference(ya)
            sobra += [(f["properties"]["idlin"], x) for x in getattr(resto, "geoms", [resto]) if x.geom_type == "LineString" and x.length > 20]
    capas["_red"] = {"features": [_linea(n, [list(c) for c in g(l).coords]) for n, l in sobra]}
    nombres = lineas_por_nombre(capas, m)
    for f, antes in zip(capas["runwayexitline"]["features"], originales):
        p = f["properties"]
        if p["idlin"] or f["geometry"]["type"] != "LineString": continue
        if nombres:
            fin = m(Point(f["geometry"]["coordinates"][-1])); k = min(nombres, key=lambda x: nombres[x].distance(fin))
            if nombres[k].distance(fin) < 12: p["idlin"] = k; res["salidas"] += 1; continue
        p["idlin"] = antes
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
    propias = [(f["properties"]["idlin"], m(shape(f["geometry"]))) for f in capas["taxiwayguidanceline"]["features"] + capas.get("_red", {}).get("features", []) if f["properties"].get("idlin")]
    area = sum(x.area for x in gs); conn = sum(x.area for f, x in zip(pol, gs) if f["properties"].get("idlin"))
    return {"coincide": medir(propias), "osm": medir([(f["properties"]["idlin"], m(shape(f["geometry"]))) for f in osm if len(f["geometry"]["coordinates"]) > 1]), "con_nombre": round(100 * conn / area) if area else 0}
