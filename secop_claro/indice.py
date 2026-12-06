"""Ingesta por página y búsqueda de vectores en un índice persistente."""

import argparse
import hashlib
import json
import pickle
import re
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import numpy as np
from pypdf import PdfReader
from sklearn import __version__ as version_sklearn
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

RAIZ = Path(__file__).resolve().parents[1]
DOCS = RAIZ / "docs"
ARCHIVO_INDICE = RAIZ / ".indice" / "secop.sqlite3"
CHUNK_SIZE = 850
CHUNK_OVERLAP = 150
VERSION_INDICE = 1

DOCUMENTOS = {
    "registro": ("Registro de proveedores", "registro.pdf"),
    "ofertas": ("Presentación de ofertas", "ofertas.pdf"),
    "contratos": ("Gestión contractual", "contratos.pdf"),
}
PALABRAS_COMUNES = """
a al algo ante bajo como con cual cuando de del donde el ella en entre es esa ese esta
este esto ha hay la las le les lo los me mi o para por puede que se si sin sobre su sus
te tiene tu un una unos unas y yo qué cuál cómo cuándo puedo haga clic secop ii
""".split()


def normalizar(texto):
    """Une cortes de palabras y espacios producidos por la maquetación del PDF."""
    texto = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", texto)
    return re.sub(r"\s+", " ", texto).strip()


def fragmentar(texto):
    """Devuelve fragmentos solapados, sin cruzar los límites de la página."""
    inicio = 0
    while inicio < len(texto):
        fin = min(inicio + CHUNK_SIZE, len(texto))
        if fin < len(texto):
            corte = texto.rfind(" ", inicio + CHUNK_SIZE // 2, fin)
            if corte != -1:
                fin = corte
        yield texto[inicio:fin].strip()
        if fin == len(texto):
            break
        corte = texto.find(" ", fin - CHUNK_OVERLAP, fin)
        inicio = corte + 1 if corte != -1 else fin - CHUNK_OVERLAP


def firma_documentos():
    firma = hashlib.sha256(
        f"{VERSION_INDICE}|{CHUNK_SIZE}|{CHUNK_OVERLAP}|{version_sklearn}".encode()
    )
    for clave, (_, nombre) in DOCUMENTOS.items():
        ruta = DOCS / nombre
        if not ruta.is_file():
            raise FileNotFoundError(f"Falta el PDF {ruta}")
        firma.update(clave.encode())
        firma.update(ruta.read_bytes())
    return firma.hexdigest()


def construir_indice(forzar=False):
    """Prepara el nuevo archivo y lo sustituye cuando todas las filas están escritas."""
    firma = firma_documentos()
    if ARCHIVO_INDICE.exists() and not forzar:
        try:
            with closing(sqlite3.connect(ARCHIVO_INDICE)) as conexion:
                actual = conexion.execute("SELECT firma FROM modelo").fetchone()
                if actual and actual[0] == firma:
                    return False
        except sqlite3.DatabaseError:
            pass

    paginas = []
    fragmentos = []
    for clave, (_, nombre) in DOCUMENTOS.items():
        with (DOCS / nombre).open("rb") as archivo:
            for numero, pagina in enumerate(PdfReader(archivo).pages, start=1):
                texto = normalizar(pagina.extract_text() or "")
                paginas.append((clave, numero, texto))
                fragmentos.extend(
                    (clave, numero, parte) for parte in fragmentar(texto)
                )

    if not fragmentos:
        raise ValueError("Los PDF no contienen texto extraíble.")

    tfidf = TfidfVectorizer(
        strip_accents="unicode", stop_words=PALABRAS_COMUNES,
        ngram_range=(1, 2), sublinear_tf=True, dtype=np.float32,
    )
    matriz = tfidf.fit_transform(texto for _, _, texto in fragmentos)
    dimensiones = min(96, min(matriz.shape) - 1)
    svd = TruncatedSVD(n_components=dimensiones, random_state=42)
    vectores = normalize(svd.fit_transform(matriz)).astype("<f4", copy=False)

    ARCHIVO_INDICE.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=ARCHIVO_INDICE.parent, delete=False) as archivo:
        temporal = Path(archivo.name)
    try:
        with closing(sqlite3.connect(temporal)) as conexion, conexion:
            conexion.executescript("""
                CREATE TABLE modelo (firma TEXT, transformadores BLOB);
                CREATE TABLE paginas (
                    documento TEXT, pagina INTEGER, texto TEXT,
                    PRIMARY KEY (documento, pagina)
                );
                CREATE TABLE fragmentos (
                    documento TEXT, pagina INTEGER, texto TEXT, vector BLOB
                );
            """)
            conexion.execute("INSERT INTO modelo VALUES (?, ?)", (firma, pickle.dumps((tfidf, svd))))
            conexion.executemany("INSERT INTO paginas VALUES (?, ?, ?)", paginas)
            conexion.executemany(
                "INSERT INTO fragmentos VALUES (?, ?, ?, ?)",
                ((*parte, vector.tobytes()) for parte, vector in zip(fragmentos, vectores, strict=True)),
            )
        temporal.replace(ARCHIVO_INDICE)
    finally:
        temporal.unlink(missing_ok=True)
    return True


class Indice:
    def __init__(self):
        construir_indice()
        with closing(sqlite3.connect(ARCHIVO_INDICE)) as conexion:
            modelo, = conexion.execute("SELECT transformadores FROM modelo").fetchone()
            # El archivo local se genera con construir_indice, a partir de los PDF.
            self.tfidf, self.svd = pickle.loads(modelo)
            filas = conexion.execute("SELECT documento, pagina, texto, vector FROM fragmentos").fetchall()
            self.paginas = {
                (doc, num): texto for doc, num, texto in
                conexion.execute("SELECT documento, pagina, texto FROM paginas")
            }
        self.fragmentos = [(doc, num, texto) for doc, num, texto, _ in filas]
        self.vectores = np.stack([np.frombuffer(vector, dtype="<f4") for _, _, _, vector in filas])

    def buscar(self, consulta, documento=None, limite=5):
        """Ordena por coseno y devuelve el mejor fragmento de cada página."""
        consulta_tfidf = self.tfidf.transform([consulta])
        if consulta_tfidf.nnz == 0:
            return []
        vector = normalize(self.svd.transform(consulta_tfidf))[0]
        similitudes = self.vectores @ vector
        encontrados = []
        vistas = set()
        for posicion in np.argsort(-similitudes, kind="stable"):
            clave, pagina, texto = self.fragmentos[posicion]
            if similitudes[posicion] <= 0:
                break
            if (documento and clave != documento) or (clave, pagina) in vistas:
                continue
            vistas.add((clave, pagina))
            encontrados.append({
                "documento": DOCUMENTOS[clave][0], "pagina": pagina,
                "texto": texto, "similitud": round(float(similitudes[posicion]), 3),
            })
            if len(encontrados) == limite:
                break
        return encontrados

    def leer_pagina(self, documento, pagina):
        """Abre una página exacta y ofrece un enlace al lugar citado."""
        texto = self.paginas.get((documento, pagina))
        if texto is None:
            total = sum(clave == documento for clave, _ in self.paginas)
            return {"error": f"Página fuera de rango. {documento} tiene {total} páginas."}
        titulo, archivo = DOCUMENTOS[documento]
        return {
            "documento": titulo, "pagina": pagina, "texto": texto,
            "enlace": f"docs/{archivo}#page={pagina}",
        }


def main():
    parser = argparse.ArgumentParser(description="Índice documental de SecopClaro")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--reconstruir", action="store_true")
    grupo.add_argument("--buscar", metavar="CONSULTA")
    args = parser.parse_args()
    if args.buscar:
        print(json.dumps(Indice().buscar(args.buscar), ensure_ascii=False, indent=2))
        return
    nuevo = construir_indice(forzar=args.reconstruir)
    with closing(sqlite3.connect(ARCHIVO_INDICE)) as conexion:
        resumen = conexion.execute(
            "SELECT documento, COUNT(*) FROM paginas GROUP BY documento"
        ).fetchall()
        cantidad, = conexion.execute("SELECT COUNT(*) FROM fragmentos").fetchone()
    estado = "Índice creado" if nuevo else "Índice reutilizado"
    print(f"{estado} | {cantidad} fragmentos | {sum(n for _, n in resumen)} páginas")
    for documento, n in resumen:
        print(f"  {DOCUMENTOS[documento][0]}: {n} páginas")


if __name__ == "__main__":
    main()

