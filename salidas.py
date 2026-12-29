"""Agrega salidas de pista que faltan en las lineas pintadas, tomadas de la red de rodaje con nombre."""
import math

def agregar(ic, capas, topa, red):
    """red: capa asrnedge. Modifica runwayexitline en capas y en topa. Devuelve los nombres agregados."""
    pistas = {}
    for r in capas["runwayelement"]["features"]:
        pistas.setdefault(r["properties"].get("idrwy") or "", r["properties"].get("width") or 45)
    umb = {t["properties"]["idthr"]: t["geometry"]["coordinates"] for t in capas["runwaythreshold"]["features"]}
    lineas = [e for e in red.get("features", []) if e["geometry"]["type"] == "LineString"]
    if not lineas: return []
    lat0 = lineas[0]["geometry"]["coordinates"][0][1]; kx = 111320 * math.cos(math.radians(lat0))
    xy = lambda c: (c[0] * kx, c[1] * 111320)
    ya = capas["runwayexitline"]["features"]; nuevas = []
    for pista, ancho in pistas.items():
        ends = pista.split(".")
        if len(ends) != 2 or any(e not in umb for e in ends): continue
        (ax, ay), (bx, by) = xy(umb[ends[0]]), xy(umb[ends[1]]); largo = math.hypot(bx - ax, by - ay)
        if largo < 100: continue
        ux, uy = (bx - ax) / largo, (by - ay) / largo
        def eje(c):  # distancia a lo largo y al costado del eje
            x, y = xy(c); return (x - ax) * ux + (y - ay) * uy, (y - ay) * ux - (x - ax) * uy
        def punto(s, l): return [round((ax + ux * s - uy * l) / kx, 7), round((ay + uy * s + ux * l) / 111320, 7)]
        usadas = [(eje(f["geometry"]["coordinates"][0]), eje(f["geometry"]["coordinates"][-1]), f["properties"].get("idlin")) for f in ya + nuevas]
        for e in lineas:
            n = (e["properties"].get("idlin") or "").strip(); pts = e["geometry"]["coordinates"]
            if not n or n in ends or "/" in n or "." in n: continue
            for c in (pts, pts[::-1]):
                (s0, l0), (s1, l1) = eje(c[0]), eje(c[-1])
                # nace en el eje de la pista y termina fuera del pavimento, sin recorrer la pista
                if abs(l0) > 12 or not -30 <= s0 <= largo + 30 or abs(l1) < ancho / 2 + 5: continue
                if any(un == n and abs(u0[1]) < 40 and abs(u0[0] - s0) < 150 and u1[1] * l1 > 0 for u0, u1, un in usadas): continue
                g = [punto(s0, 0)] + [q for q in c[1:]]
                medio = g[len(g) // 2] if len(g) > 2 else [(g[0][0] + g[1][0]) / 2, (g[0][1] + g[1][1]) / 2]
                nuevas.append({"type": "Feature", "geometry": {"type": "LineString", "coordinates": g}, "properties": {
                    "color": 0, "direc": 0, "exittype": 1, "feattype": 19, "id": 19500001 + len(nuevas), "idarpt": ic, "idlin": n,
                    "idthr": ends[0] if s1 >= s0 else ends[1], "longest_segment": 0.0, "midpoint": {"type": "Point", "coordinates": medio}, "status": 1, "style": 0}})
                usadas.append(((s0, 0), (s1, l1), n)); break
    ya.extend(nuevas)
    if topa["runwayexitline"]["features"] is not ya: topa["runwayexitline"]["features"].extend(nuevas)
    return [f["properties"]["idlin"] for f in nuevas]
