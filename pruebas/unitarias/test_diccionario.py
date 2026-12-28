"""Pruebas sin base de datos de la lectura del diccionario y su comparación con el catálogo.

Entradas  : ``herramientas.diccionario`` y un diccionario de ejemplo.
Salidas   : una prueba por regla de lectura y de comparación.
"""

from herramientas.diccionario import comparar_con_catalogo, leer_columnas_diccionario

DICCIONARIO = """# Diccionario

## Fuente

| Columna | Llega a |
|---|---|
| `number` | `CodigoIncidente` |

## Gold

### `gold.dim_canal`

Grano: un canal.

| Columna | Tipo | Descripción |
|---|---|---|
| `IdCanal` | smallint | Clave sustituta. |
| `NombreCanal` | nvarchar(40) | Valor de `contact_type`. |

### gold.vw_calidad_lote

| Columna | Tipo | Descripción |
|---|---|---|
| `IdLote` | int | Lote. |

## Mapa de KPI

| KPI | Medida |
|---|---|
| `K1` | `% en SLA` |
"""


def test_lee_las_columnas_de_cada_tabla_de_gold():
    assert leer_columnas_diccionario(DICCIONARIO) == {
        "gold.dim_canal": {"IdCanal", "NombreCanal"},
        "gold.vw_calidad_lote": {"IdLote"},
    }


def test_un_diccionario_sin_gold_no_tiene_tablas():
    assert leer_columnas_diccionario("# Diccionario\n\n| `number` | x |\n") == {}


def test_catalogo_igual_al_diccionario():
    catalogo = {"gold.dim_canal": {"IdCanal", "NombreCanal"}}
    assert comparar_con_catalogo(catalogo, catalogo) == []


def test_columnas_y_tablas_que_faltan_o_sobran():
    diccionario = {"gold.dim_canal": {"IdCanal", "Vieja"}, "gold.borrada": {"IdBorrada"}}
    catalogo = {"gold.dim_canal": {"IdCanal", "NombreCanal"}, "gold.nueva": {"IdNueva"}}
    assert comparar_con_catalogo(diccionario, catalogo) == [
        "gold.borrada: está en el diccionario y no en el catálogo",
        "gold.dim_canal.NombreCanal: falta en el diccionario",
        "gold.dim_canal.Vieja: está en el diccionario y no en el catálogo",
        "gold.nueva: falta en el diccionario",
    ]
