"""Convierte aeropuertos generados en archivos estaticos con el formato que pide el ND, y valida cada uno.
Uso: python exportar.py <carpeta out> <carpeta sitio> <programa amdb-bridge> ICAO..."""
import json, subprocess, sys, time, urllib.request
from pathlib import Path
from validar import puntos, validar; from salidas import agregar; from mejoras import mejorar

PARTES = ["aerodromereferencepoint,runwayelement,runwayintersection,runwaythreshold,runwaydisplacedarea,stopway,blastpad,paintedcenterline",
          "runwaymarking,runwayshoulder,runwayexitline", "taxiwayelement", "taxiwayshoulder", "apronelement,parkingstandarea",
          "parkingstandlocation,verticalpolygonalstructure", "taxiwayguidanceline", "taxiwayholdingposition,standguidanceline", "serviceroad"]
TOPA = "runwayelement,runwaythreshold,runwayexitline,asrnnode"
API = "http://127.0.0.1:8770/v1/"
MAX_MB = 12

def get(ruta):
    with urllib.request.urlopen(API + ruta, timeout=300) as r: return json.loads(r.read())

def fila(ic, capas):
    """Entrada de la lista de aeropuertos, con los tipos que lee el A350 (textos y numeros)."""
    f = capas["aerodromereferencepoint"]["features"][0]; p = f["properties"]; lon, lat = puntos(f["geometry"])[0][:2]
    num = lambda v: float(v) if isinstance(v, (int, float)) and v > -30000 else 0.0
    return {"idarpt": ic, "iata": p.get("iata") or "", "name": p.get("name") or ic, "elev": num(p.get("elev")),
            "coordinates": {"lat": lat, "lon": lon}}

def main(out, sitio, bridge, *icaos):
    sitio = Path(sitio); sitio.mkdir(parents=True, exist_ok=True)
    srv = subprocess.Popen([bridge, "serve", "--out", out, "--no-hosts", "--no-patch", "--no-dataset", "--https-port", "8771"],
                           stdin=subprocess.DEVNULL, stdout=sys.stderr, stderr=sys.stderr)
    informe, lista = {}, []
    try:
        for _ in range(300):
            try: get("cycle"); break
            except Exception: time.sleep(1)
        else: sys.exit("El servidor local no arranco.")
        for ic in icaos:
            if not (Path(out) / ic / "manifest.json").exists(): informe[ic] = {"incluido": False, "errores": ["no se genero"]}; continue
            partes = {n: get(f"{ic}?projection=EPSG:4326&format=geojson&include={n}") for n in PARTES}
            topa = get(f"{ic}?projection=EPSG:4326&format=geojson&include={TOPA}")
            capas = {k: v for p in partes.values() for k, v in p.items()}; mejoras = mejorar(ic, capas, topa)
            nuevas = agregar(ic, capas, topa, json.loads((Path(out) / ic / "asrnedge.geojson").read_text("utf-8"))); err, avi, n = validar(capas)
            archivos = {**partes, "topa": topa}
            datos = {k: json.dumps(v, separators=(",", ":"), ensure_ascii=False).encode() for k, v in archivos.items()}
            mb = sum(map(len, datos.values())) / 1e6
            if mb > MAX_MB: err.append(f"pesa {mb:.1f} MB; limite {MAX_MB}")
            informe[ic] = {"incluido": not err, "salidas_btv": n, "MB": round(mb, 2), "errores": err, "avisos": avi, "derivadas": nuevas, "mejoras": mejoras}
            if err: continue
            (sitio / ic).mkdir(exist_ok=True)
            for k, b in datos.items(): (sitio / ic / k).write_bytes(b)
            lista.append(fila(ic, capas))
        (sitio / "search").write_text(json.dumps(lista, ensure_ascii=False), "utf-8")
        (sitio / "cycle").write_text(json.dumps(get("cycle")), "utf-8")
        (sitio / "informe.json").write_text(json.dumps(informe, indent=1, ensure_ascii=False), "utf-8")
        (sitio / ".nojekyll").write_text("")
    finally:
        srv.terminate(); srv.wait()
    print(json.dumps(informe, indent=1, ensure_ascii=False))
    if not lista: sys.exit("Ningun aeropuerto paso la validacion.")

if __name__ == "__main__":
    if len(sys.argv) < 5: sys.exit(__doc__)
    main(*sys.argv[1:])
