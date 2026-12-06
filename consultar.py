"""Consola del asistente."""

import json
import sys

from secop_claro.asistente import Asistente


def main():
    try:
        asistente = Asistente()
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        return 1
    print("SecopClaro | Proveedores del SECOP II | Escribe salir para terminar")
    historial = []
    while True:
        try:
            pregunta = input("\nTú > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if pregunta.lower() == "salir":
            break
        if not pregunta:
            continue
        try:
            respuesta = asistente.responder(pregunta, historial)
        except Exception as error:
            print(f"No se pudo completar la consulta ({type(error).__name__}).")
            continue
        for traza in respuesta.trazas:
            print(json.dumps(traza, ensure_ascii=False, indent=2))
        print(respuesta.texto.replace("**", ""))
        historial.extend([
            {"role": "user", "content": pregunta}, {"role": "assistant", "content": respuesta.texto},
        ])
        historial = historial[-6:]
    print("\nConversación terminada.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

