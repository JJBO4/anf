"""Convierte aeropuertos en los archivos que pide el ND, corrige nombres, agrega salidas y valida cada uno.
Uso: python exportar.py <grupo.txt> <carpeta out> <carpeta sitio> <programa amdb-bridge> <calles.json.gz>"""
import copy, gzip, json, multiprocessing, subprocess, sys, time, urllib.request
from pathlib import Path
import shapely
from completar import calidad, completar, cubre, de_red, estricto, limpiar_osm, _linea
from mejoras import mejorar; from salidas import agregar; from validar import corregir_largos, puntos, validar

PARTES = ["aerodromereferencepoint,runwayelement,runwayintersection,runwaythreshold,runwaydisplacedarea,stopway,blastpad,paintedcenterline",
          "runwaymarking,runwayshoulder,runwayexitline", "taxiwayelement", "taxiwayshoulder", "apronelement,parkingstandarea",
          "parkingstandlocation,verticalpolygonalstructure", "taxiwayguidanceline", "taxiwayholdingposition,standguidanceline", "serviceroad"]
# Propiedades que lee el A350 en cada capa; el resto solo ocupa espacio.
LEE = {"aerodromereferencepoint": "idarpt iata name elev", "taxiwayelement": "idlin", "runwayelement": "idrwy length width", "parkingstandarea": "idstd", "runwayexitline": "idlin",
       "verticalpolygonalstructure": "plysttyp ident", "runwaythreshold": "idthr tora lda", "runwaydisplacedarea": "idthr longest_segment", "apronelement": "name", "parkingstandlocation": "idstd",
       "taxiwayshoulder": "", "runwayintersection": "idrwy", "runwaymarking": "type", "runwayshoulder": "", "taxiwayguidanceline": "idlin", "taxiwayholdingposition": "idlin", "standguidanceline": "idstd",
       "serviceroad": "", "blastpad": "idrwy", "stopway": "idrwy", "paintedcenterline": "idthr"}
TOPA = {"runwayelement": "idrwy length width centroid", "asrnnode": "idthr idnetwrk nodetype"}
FINAS = {"runwayelement", "runwaythreshold", "runwayexitline", "paintedcenterline", "runwaydisplacedarea", "aerodromereferencepoint"}
CAMBIAN = {"taxiwayelement", "taxiwayguidanceline", "runwayexitline", "taxiwayholdingposition"}
API = "http://127.0.0.1:8770/v1/"; MAX_MB = 8
CALLES = ARBOL = None

def get(ruta):
    with urllib.request.urlopen(API + ruta, timeout=400) as r: return json.loads(r.read())

def redondear(c, n): return round(c, n) if isinstance(c, (int, float)) else [redondear(x, n) for x in c]

def ligera(capa, nombre, leidas):
    ps = ["id"] + leidas.split(); n = 7 if nombre in FINAS else 6
    return {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": {"type": f["geometry"]["type"], "coordinates": redondear(f["geometry"]["coordinates"], n)},
            "properties": {k: f["properties"][k] for k in ps if k in f["properties"]}} for f in capa["features"]]}

def fila(ic, capas):
    """Entrada de la lista de aeropuertos, con los tipos que lee el A350 (textos y numeros)."""
    f = capas["aerodromereferencepoint"]["features"][0]; p = f["properties"]; lon, lat = puntos(f["geometry"])[0][:2]
    num = lambda v: float(v) if isinstance(v, (int, float)) and v > -30000 else 0.0
    return {"idarpt": ic, "iata": p.get("iata") or "", "name": p.get("name") or ic, "elev": num(p.get("elev")), "coordinates": {"lat": round(lat, 6), "lon": round(lon, 6)}}

def osm_cerca(lon, lat):
    r = []
    for i in ARBOL.query(shapely.box(lon - .08, lat - .06, lon + .08, lat + .06)):
        n = estricto(CALLES[i][0])
        if n: r.append(_linea(n, CALLES[i][1]))
    return limpiar_osm(r)

def hacer(tarea):
    ic, sitio = tarea
    try:
        capas = get(f"{ic}?projection=EPSG:4326&format=geojson&include={','.join(PARTES)},asrnnode,asrnedge")
        if not capas["aerodromereferencepoint"]["features"]: return ic, {"incluido": False, "errores": ["sin datos"]}, None
        fi = fila(ic, capas); osm = osm_cerca(fi["coordinates"]["lon"], fi["coordinates"]["lat"])
        ext = {t["properties"].get("idthr") for t in capas["runwaythreshold"]["features"]}; red = de_red(capas["asrnedge"], ext)
        corregir_largos(capas); ordenes = [("guias", "red", "osm"), ("red", "guias", "osm")]; pruebas = []
        def probar(orden):
            c = {k: copy.deepcopy(v) if k in CAMBIAN else v for k, v in capas.items()}; rr = copy.deepcopy(red); t = {"runwayexitline": c["runwayexitline"]}
            try: nuevos = completar(c, rr, osm, orden)
            except Exception as e: nuevos = {"error": repr(e)}
            mej = mejorar(ic, c, t); der = agregar(ic, c, t, {"features": rr})
            try: cal = calidad(c, osm)
            except Exception as e: cal = {"error": repr(e)}
            pruebas.append((c, nuevos, mej, der, cal))
        for o in ordenes: probar(o)
        notas = [p[4].get("osm") for p in pruebas]; mejor = 0 if notas[0] is not None and notas[0] > (notas[1] or 0) + 2 else 1  # la red acierta mas que las lineas pintadas (95 frente a 92 de mediana)
        if notas[mejor] is not None and notas[mejor] < 90 and cubre(capas, red, osm):
            probar(("osm", "red", "guias") if mejor else ("osm", "guias", "red")); notas.append(pruebas[2][4].get("osm"))
            if (notas[2] or 0) > notas[mejor]: mejor = 2
        capas, nuevos, mej, der, cal = pruebas[mejor]; cal["notas"] = notas; err, avi, n = validar(capas)
        datos = {p: {k: ligera(capas[k], k, LEE[k]) for k in p.split(",")} for p in PARTES}
        datos["topa"] = {k: ligera(capas[k], k, v) for k, v in TOPA.items()} | {k: ligera(capas[k], k, LEE[k]) for k in ("runwaythreshold",)} | {"runwayexitline": {"type": "FeatureCollection", "features": []}}
        datos = {k: json.dumps(v, separators=(",", ":"), ensure_ascii=False).encode() for k, v in datos.items()}; kb = sum(map(len, datos.values())) // 1000
        if kb > MAX_MB * 1000: err.append(f"pesa {kb} kB")
        inf = {"incluido": not err, "salidas": n, "kB": kb, "errores": err, "avisos": len(avi), "nuevos": nuevos, "mejoras": mej, "derivadas": len(der), **cal}
        if err: return ic, inf, None
        (Path(sitio) / ic).mkdir(exist_ok=True)
        for k, b in datos.items(): (Path(sitio) / ic / k).write_bytes(b)
        return ic, inf, fi
    except Exception as e: return ic, {"incluido": False, "errores": [repr(e)[:200]]}, None

def main(grupo, out, sitio, bridge, calles):
    global CALLES, ARBOL
    with gzip.open(calles, "rt", encoding="utf-8") as f: CALLES = [c for c in json.load(f)["calles"] if len(c[1]) > 1]
    ARBOL = shapely.STRtree([shapely.Point(c[1][0]) for c in CALLES]); Path(sitio).mkdir(parents=True, exist_ok=True)
    srv = subprocess.Popen([bridge, "serve", "--out", out, "--no-hosts", "--no-patch", "--https-port", "8771"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    informe, lista = {}, []
    try:
        for _ in range(300):
            try: ciclo = get("cycle"); break
            except Exception: time.sleep(1)
        else: sys.exit("El servidor local no arranco.")
        ics = Path(grupo).read_text().split()
        with multiprocessing.get_context("fork").Pool(4) as p:
            for ic, inf, fi in p.imap_unordered(hacer, [(i, sitio) for i in ics]):
                informe[ic] = inf
                if fi: lista.append(fi)
    finally: srv.terminate(); srv.wait()
    (Path(sitio) / "_grupo.json").write_text(json.dumps({"lista": lista, "informe": informe, "ciclo": ciclo}, ensure_ascii=False), "utf-8")
    print(len(lista), "de", len(ics), "listos")

if __name__ == "__main__":
    if len(sys.argv) != 6: sys.exit(__doc__)
    main(*sys.argv[1:])
