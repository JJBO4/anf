"""Descarga de OpenStreetMap (ODbL) las calles de rodaje con nombre de todo el mundo.
Uso: python calles.py calles.json.gz"""
import gzip, json, sys, time, urllib.parse, urllib.request

SERVIDORES = ["https://overpass-api.de/api/interpreter", "https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass.private.coffee/api/interpreter"]

def pedir(s, w, n, e):
    q = f'[out:json][timeout:240][bbox:{s},{w},{n},{e}];(way["aeroway"="taxiway"]["ref"];way["aeroway"="taxilane"]["ref"];);out tags geom qt;'
    for i in range(9):
        try:
            r = urllib.request.Request(SERVIDORES[i % 3], urllib.parse.urlencode({"data": q}).encode(), {"User-Agent": "JJBO4-anf/1.0 (github.com/JJBO4/anf)"})
            with urllib.request.urlopen(r, timeout=300) as x: d = json.loads(x.read())
            if d.get("remark"): raise ValueError(d["remark"])
            return d["elements"]
        except Exception as ex: print("reintento", s, w, repr(ex)[:150], file=sys.stderr); time.sleep(10 + 10 * i)
    return None

def main(salida):
    todo, faltan = {}, []
    for s in range(-60, 80, 28):
        for w in range(-180, 180, 30):
            x = pedir(s, w, s + 28, w + 30)
            if x is None: faltan.append([s, w]); continue
            print(s, w, len(x), flush=True); time.sleep(1)
            for v in x: todo[v["id"]] = [v["tags"]["ref"], [[round(p["lon"], 6), round(p["lat"], 6)] for p in v["geometry"] if p]]
    with gzip.open(salida, "wt", encoding="utf-8") as f: json.dump({"faltan": faltan, "calles": list(todo.values())}, f, separators=(",", ":"))
    print(len(todo), "calles; zonas sin respuesta:", faltan)
    if len(todo) < 20000: sys.exit("Muy pocas calles.")

if __name__ == "__main__": main(sys.argv[1])
