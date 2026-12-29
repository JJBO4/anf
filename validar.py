"""Mide pistas y salidas para descartar aeropuertos con datos incoherentes."""
import math, re

def puntos(g):
    def rec(c):
        if c and isinstance(c[0], (int, float)): yield c
        else:
            for x in c: yield from rec(x)
    return list(rec(g["coordinates"]))

def metros(a, b):
    k = math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot((a[0] - b[0]) * k, a[1] - b[1]) * 111320

def dentro_o_cerca(p, anillo, margen):
    k = math.cos(math.radians(p[1])); xy = [((q[0]-p[0])*k*111320, (q[1]-p[1])*111320) for q in anillo]
    d, dentro = 1e9, False
    for (x1, y1), (x2, y2) in zip(xy, xy[1:] + xy[:1]):
        l = (x2-x1)**2 + (y2-y1)**2
        t = 0 if l == 0 else max(0, min(1, -(x1*(x2-x1) + y1*(y2-y1)) / l))
        d = min(d, math.hypot(x1 + t*(x2-x1), y1 + t*(y2-y1)))
        if (y1 > 0) != (y2 > 0) and 0 < x1 - y1*(x2-x1)/(y2-y1): dentro = not dentro
    return dentro or d <= margen

def corregir_largos(capas):
    """Usa la longitud dibujada cuando coincide con la distancia entre umbrales y el dato publicado no."""
    pis = capas["runwayelement"]; con = [r for r in pis["features"] if re.fullmatch(r"\d\d?[LCRTGWS]?\.\d\d?[LCRTGWS]?", str(r["properties"].get("idrwy")))]
    if con: pis["features"] = con  # una pista sin nombre no sirve si hay otra con nombre
    umb = {t["properties"].get("idthr"): puntos(t["geometry"])[0] for t in capas["runwaythreshold"]["features"]}; tramos = {}
    for r in capas["runwayelement"]["features"]: tramos.setdefault(r["properties"].get("idrwy"), []).append(r)
    for n, rs in tramos.items():
        e = n.split(".") if isinstance(n, str) else []
        if len(e) != 2 or any(x not in umb for x in e): continue
        pts = [p for r in rs for p in puntos(r["geometry"])]; largo = max(metros(a, b) for a in pts for b in pts); dato = rs[0]["properties"].get("length")
        if (not isinstance(dato, (int, float)) or abs(dato - largo) > max(60, .03 * largo)) and .8 * largo < metros(umb[e[0]], umb[e[1]]) <= 1.01 * largo:
            for r in rs: r["properties"]["length"] = round(largo, 1)

def validar(capas):
    """Devuelve (errores, avisos). Un error deja el aeropuerto fuera. Sin salidas queda el mapa, y el BTV no ofrece salida."""
    err, avi = [], []
    f = lambda c: capas.get(c, {}).get("features", [])
    if len(f("aerodromereferencepoint")) != 1: err.append("falta el punto de referencia")
    if not f("runwayelement"): err.append("sin pistas")
    umbrales = {t["properties"].get("idthr"): t for t in f("runwaythreshold")}
    pistas = {}
    for r in f("runwayelement"):  # una pista puede venir en varios tramos
        n = r["properties"].get("idrwy")
        if not isinstance(n, str) or "." not in n: err.append(f"pista sin nombre: {n!r}"); continue
        pistas.setdefault(n, [r["properties"].get("length"), []])[1].extend(puntos(r["geometry"]))
    for n, (dato, pts) in pistas.items():
        largo = max(metros(a, b) for a in pts for b in pts)
        if not isinstance(dato, (int, float)) or abs(dato - largo) > max(60, .03 * largo):
            err.append(f"pista {n}: longitud {dato} frente a {largo:.0f} m dibujados")
        for e in n.split("."):
            if e not in umbrales: err.append(f"pista {n}: falta el umbral {e}")
    buenas = 0
    for e in f("runwayexitline"):
        n = e["properties"].get("idlin")
        if not isinstance(n, str) or not n.strip(): avi.append("salida sin nombre"); continue
        pts = puntos(e["geometry"])
        if any(dentro_o_cerca(q, (r["geometry"]["coordinates"][0] if r["geometry"]["type"] == "Polygon" else r["geometry"]["coordinates"][0][0]), 30)
               for r in f("runwayelement") for q in (pts[0], pts[-1])): buenas += 1
        else: avi.append(f"salida {n} separada de la pista")
    if not buenas: avi.append("sin salidas utilizables para BTV")
    return err, avi, buenas
