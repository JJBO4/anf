"""Elige los aeropuertos: toda pista pavimentada abierta de 1500 m o mas, y los de aeropuertos.txt. Los reparte en grupos.
Uso: python lista.py <grupos> <limite, 0 = todos>"""
import csv, io, json, re, sys, urllib.request
from pathlib import Path

OA = "https://davidmegginson.github.io/ourairports-data/"
DATOS = "https://huggingface.co/datasets/Royale2072/free-airport-mapping-db/resolve/main/"
MIN_PIES = 4921
DURA = re.compile(r"ASP|CON|PEM|BIT|TAR|PAV|MAC|COP"); BLANDA = re.compile(r"UNPAVED|GRE|GRS|GRAVEL|TURF|DIRT")

def bajar(u):
    with urllib.request.urlopen(u, timeout=300) as r: return r.read()

def filas(nombre): return csv.DictReader(io.StringIO(bajar(OA + nombre).decode("utf-8")))

def elegir():
    hay = set(json.loads(bajar(DATOS + "gateway/builds.idx.json"))["airports"]) | set(json.loads(bajar(DATOS + "osm/builds.idx.json"))["airports"])
    largo = {}
    for r in filas("runways.csv"):
        s = (r["surface"] or "").upper()
        if r["closed"] != "1" and DURA.search(s) and not BLANDA.search(s):
            largo[r["airport_ident"]] = max(largo.get(r["airport_ident"], 0), int(float(r["length_ft"] or 0)))
    lista = {}
    for a in filas("airports.csv"):
        if a["type"] in ("closed", "heliport", "seaplane_base", "balloonport") or largo.get(a["ident"], 0) < MIN_PIES: continue
        cod = next((c.upper() for c in (a["icao_code"], a["gps_code"], a["ident"]) if c and re.fullmatch(r"[A-Za-z0-9]{3,4}", c) and c.upper() in hay), None)
        if cod: lista[cod] = max(lista.get(cod, 0), largo[a["ident"]])
    return lista

def main(grupos, limite):
    propios = [l.strip() for l in Path("aeropuertos.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
    lista = elegir(); orden = [c for c in sorted(lista, key=lambda c: -lista[c]) if c not in propios]
    if limite: orden = orden[::max(1, len(orden) // limite)][:limite]
    Path("grupos").mkdir(exist_ok=True)
    for i in range(grupos): Path(f"grupos/{i}.txt").write_text("\n".join((propios if i == 0 else []) + orden[i::grupos]) + "\n")
    Path("grupos/largo.json").write_text(json.dumps(lista))
    print(len(lista), "aeropuertos elegibles;", len(propios) + len(orden), "en esta ejecucion", file=sys.stderr)

if __name__ == "__main__": main(int(sys.argv[1]), int(sys.argv[2]))
