# Mapas libres para el ANF y BTV del A350
Genera mapas de aeropuerto para simulacion y los publica con GitHub Pages. Uso exclusivo en simulador.

1. En Settings > Pages, elige **GitHub Actions** como fuente.
2. En Actions, ejecuta **Generar mapas**.
3. Revisa `informe.json` en la pagina publicada: indica las salidas BTV de cada aeropuerto y los errores.

El flujo cubre los aeropuertos del mundo con pista pavimentada de 1500 m o mas, y los de `aeropuertos.txt`. `resumen.json` trae el balance general.

## Fuentes y licencias
- OpenStreetMap y sus colaboradores (ODbL)
- X-Plane Scenery Gateway (GPL 2.0)
- OurAirports y FAA (dominio publico)
- Generador y aeropuertos ya convertidos: Free-Airport-Mapping-DB (codigo MIT; datos con las licencias de arriba)
