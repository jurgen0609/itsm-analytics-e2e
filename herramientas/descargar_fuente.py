"""Descarga el dataset UCI 498 y deja el CSV de incidentes listo para perfilar.

Entradas  : el zip público de UCI 498 (URL en ``URL_ZIP``); la carpeta destino por argumento.
Salidas   : en la carpeta destino, el zip, ``incident_event_log.csv`` y ``manifiesto.json``
            con la URL, la fecha de descarga, el tamaño y el sha256 de cada archivo.
Ejecución : ``py -3.13 -I herramientas/descargar_fuente.py --destino data/fuente``;
            reejecutable: si el zip ya existe con el hash esperado, no vuelve a bajarlo.
            Si la verificación TLS falla en Windows con «certificate has expired», la
            variable ``SSL_CERT_FILE`` apunta al bundle de ``certifi`` y se reintenta.
"""

import argparse
import hashlib
import json
import logging
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path

URL_ZIP = (
    "https://archive.ics.uci.edu/static/public/498/"
    "incident+management+process+enriched+event+log.zip"
)
NOMBRE_ZIP = "uci_498.zip"
NOMBRE_CSV = "incident_event_log.csv"
NOMBRE_MANIFIESTO = "manifiesto.json"
# Hash del zip publicado por UCI: si cambia, la fuente cambió y el perfil deja de valer.
SHA256_ZIP_ESPERADO = "6294e29a311647306bfdfc85783f7df66517c197b9cd49aa5ee36ba9c525d1d6"
TIEMPO_LIMITE_SEGUNDOS = 120
TAMANO_BLOQUE_BYTES = 1024 * 1024

logger = logging.getLogger(__name__)


def calcular_sha256(ruta: Path) -> str:
    """Calcula el sha256 de un archivo leyéndolo por bloques.

    Args:
        ruta: archivo a resumir.

    Returns:
        El hash en hexadecimal.
    """
    resumen = hashlib.sha256()
    with ruta.open("rb") as archivo:
        for bloque in iter(lambda: archivo.read(TAMANO_BLOQUE_BYTES), b""):
            resumen.update(bloque)
    return resumen.hexdigest()


def bajar_zip(ruta_zip: Path) -> None:
    """Descarga el zip de la fuente a un archivo temporal y lo renombra al terminar.

    Args:
        ruta_zip: ruta final del zip.

    Raises:
        urllib.error.URLError: si la descarga falla.
    """
    ruta_temporal = ruta_zip.with_suffix(".parcial")
    # La escritura a un temporal evita que una descarga cortada pase por un zip válido.
    with (
        urllib.request.urlopen(URL_ZIP, timeout=TIEMPO_LIMITE_SEGUNDOS) as respuesta,
        ruta_temporal.open("wb") as archivo,
    ):
        for bloque in iter(lambda: respuesta.read(TAMANO_BLOQUE_BYTES), b""):
            archivo.write(bloque)
    ruta_temporal.replace(ruta_zip)


def verificar_hash(sha256_zip: str) -> None:
    """Compara el hash del zip con el esperado, si ya está fijado.

    Args:
        sha256_zip: hash calculado del zip descargado.

    Raises:
        ValueError: si el hash no coincide con ``SHA256_ZIP_ESPERADO``.
    """
    if SHA256_ZIP_ESPERADO is None:
        logger.warning("Hash esperado sin fijar: se registra %s en el manifiesto", sha256_zip)
        return
    if sha256_zip != SHA256_ZIP_ESPERADO:
        raise ValueError(f"Hash del zip inválido en {URL_ZIP}: {sha256_zip}")


def extraer_csv(ruta_zip: Path, ruta_csv: Path) -> None:
    """Extrae solo el CSV esperado, por su nombre exacto, sin confiar en las rutas del zip.

    Args:
        ruta_zip: zip descargado.
        ruta_csv: ruta final del CSV.

    Raises:
        KeyError: si el zip no trae ``NOMBRE_CSV``.
    """
    with zipfile.ZipFile(ruta_zip) as archivo_zip:
        contenido = archivo_zip.read(NOMBRE_CSV)
    ruta_csv.write_bytes(contenido)


def escribir_manifiesto(destino: Path, ruta_zip: Path, ruta_csv: Path) -> None:
    """Registra el origen, la fecha y la huella de los archivos descargados.

    Args:
        destino: carpeta donde se escribe el manifiesto.
        ruta_zip: zip descargado.
        ruta_csv: CSV extraído.
    """
    manifiesto = {
        "url": URL_ZIP,
        "fecha_descarga_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        "archivos": {
            ruta.name: {"bytes": ruta.stat().st_size, "sha256": calcular_sha256(ruta)}
            for ruta in (ruta_zip, ruta_csv)
        },
    }
    ruta_manifiesto = destino / NOMBRE_MANIFIESTO
    ruta_manifiesto.write_text(json.dumps(manifiesto, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    """Punto de entrada: descarga si hace falta, verifica, extrae y registra."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destino", type=Path, required=True, help="carpeta de la fuente")
    argumentos = parser.parse_args()

    destino: Path = argumentos.destino
    destino.mkdir(parents=True, exist_ok=True)
    ruta_zip = destino / NOMBRE_ZIP
    ruta_csv = destino / NOMBRE_CSV

    tiene_zip_valido = ruta_zip.exists() and (
        SHA256_ZIP_ESPERADO is None or calcular_sha256(ruta_zip) == SHA256_ZIP_ESPERADO
    )
    if tiene_zip_valido:
        logger.info("Zip ya presente en %s, no se descarga de nuevo", ruta_zip)
    else:
        bajar_zip(ruta_zip)
        logger.info("Descargado %s", ruta_zip)

    sha256_zip = calcular_sha256(ruta_zip)
    verificar_hash(sha256_zip)
    extraer_csv(ruta_zip, ruta_csv)
    escribir_manifiesto(destino, ruta_zip, ruta_csv)
    logger.info("Extraído %s, sha256 del zip %s", ruta_csv, sha256_zip)


if __name__ == "__main__":
    main()
