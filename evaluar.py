"""Ejecuta consultas y guarda las respuestas para su revisión manual."""

import argparse
import json

from secop_claro.asistente import Asistente
from secop_claro.indice import Indice, RAIZ


def guardar(ruta, resultados):
    temporal = ruta.with_suffix(".tmp")
    datos = sorted(resultados.values(), key=lambda fila: fila["id"])
    temporal.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    temporal.replace(ruta)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vivo", action="store_true", help="Usa Groq y Tavily con las claves de .env.")
    parser.add_argument("--reanudar", action="store_true", help="Conserva los resultados guardados y completa los pendientes.")
    parser.add_argument("--caso", type=int, action="append", help="Número de caso. Se puede repetir.")
    args = parser.parse_args()
    casos = json.loads((RAIZ / "informe" / "preguntas.json").read_text(encoding="utf-8"))
    casos = [caso for caso in casos if not args.caso or caso["id"] in args.caso]
    if not casos:
        parser.error("No se seleccionó ningún caso válido.")
    indice = Indice()
    asistente = None
    if args.vivo:
        from groq import RateLimitError

        asistente = Asistente(indice=indice)
    carpeta = RAIZ / "resultados"
    carpeta.mkdir(exist_ok=True)
    destino = carpeta / ("conversacion.json" if args.vivo else "recuperacion.json")
    resultados = {}
    if args.reanudar and destino.is_file():
        anteriores = json.loads(destino.read_text(encoding="utf-8"))
        resultados = {caso["id"]: caso for caso in anteriores}
    campo = "texto" if args.vivo else "recuperacion"
    for caso in casos:
        numero = caso["id"]
        if args.reanudar and not args.caso and campo in resultados.get(numero, {}):
            continue
        print(f"{numero:02d} {caso['pregunta']}", flush=True)
        resultado = {"id": numero, "pregunta": caso["pregunta"]}
        if asistente:
            try:
                resultado.update(asistente.responder(caso["pregunta"]).como_dict())
            except RateLimitError:
                resultado["error"] = "RateLimitError"
                resultados[numero] = resultado
                guardar(destino, resultados)
                print("Groq alcanzó un límite de uso. Se guardó el avance. Usa --vivo --reanudar después del restablecimiento.")
                return 2
            except Exception as error:
                resultado["error"] = type(error).__name__
        else:
            resultado["recuperacion"] = [
                {"consulta": consulta, "documento": filtro, "fuentes": indice.buscar(consulta, filtro)}
                for consulta, filtro in caso["consultas"]
            ]
            if "pagina" in caso:
                resultado["lectura"] = indice.leer_pagina(*caso["pagina"])
        resultados[numero] = resultado
        guardar(destino, resultados)
    print(f"Resultados guardados en {destino.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

