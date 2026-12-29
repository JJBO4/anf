"""Junta los grupos en un solo sitio, con la lista de aeropuertos y el informe.
Uso: python unir.py <carpeta con grupos .tar> <carpeta sitio>"""
import collections, json, sys, tarfile
from pathlib import Path

MAX_MB = 930  # GitHub Pages admite 1 GB

def main(origen, sitio):
    sitio = Path(sitio); sitio.mkdir(exist_ok=True); lista, informe, ciclo = [], {}, None
    for t in sorted(Path(origen).rglob("*.tar")):
        with tarfile.open(t) as f: f.extractall(sitio, filter="data")
        g = json.loads((sitio / "_grupo.json").read_text("utf-8")); (sitio / "_grupo.json").unlink()
        lista += g["lista"]; informe |= g["informe"]; ciclo = g["ciclo"]
    if not lista: sys.exit("Ningun aeropuerto listo.")
    tam = {p: p.stat().st_size for p in sitio.rglob("*") if p.is_file()}; total = sum(tam.values()) / 1e6
    vacio = b'{"serviceroad":{"type":"FeatureCollection","features":[]}}'; sin_vias = 0
    for p in sorted((x for x in tam if x.name == "serviceroad"), key=lambda x: -tam[x]):  # si no cabe, salen primero las vias de servicio mas pesadas
        if total <= MAX_MB: break
        p.write_bytes(vacio); total -= tam[p] / 1e6; sin_vias += 1
    w = lambda n, d: (sitio / n).write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), "utf-8")
    w("search", sorted(lista, key=lambda a: a["idarpt"])); w("cycle", ciclo); w("informe.json", informe); (sitio / ".nojekyll").write_text("")
    dentro = [i for i in informe.values() if i["incluido"]]
    med = lambda k: (lambda v: [len(v), sorted(v)[len(v) // 10], sorted(v)[len(v) // 2]] if v else None)([i[k] for i in dentro if i.get(k) is not None])
    res = {"pedidos": len(informe), "incluidos": len(dentro), "con_salidas_btv": sum(i["salidas"] > 0 for i in dentro), "MB": round(total), "archivos": len(tam), "sin_vias_de_servicio": sin_vias,
           "errores": collections.Counter(e[:40] for i in informe.values() for e in i["errores"]).most_common(25), "fallos_de_mejora": sum("error" in (i.get("mejoras") or {}) or "error" in (i.get("nuevos") or {}) for i in dentro),
           "cantidad_p10_mediana": {k: med(k) for k in ("coincide", "osm", "con_nombre", "kB")}}
    w("resumen.json", res); print(json.dumps(res, indent=1, ensure_ascii=False))

if __name__ == "__main__": main(*sys.argv[1:])
