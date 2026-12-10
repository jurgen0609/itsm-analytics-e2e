# ADR 0018: un solo formato de cifras para cualquier lector

- Estado: aceptada
- Fecha: 2026-12-10
- Tramo: posterior a T7; reporte

## Contexto

El reporte escribía sus textos y gráficos en `es-ES` (`24.437`, `66,2 %`, «septiembre»). El enlace público lo
leen personas de distintos países, el portafolio que lo muestra usa `1,237.6`, y `es-ES` no es la convención del
Perú.

Las cifras salen por tres vías, y ninguna sigue al navegador: las medidas que arman HTML (`FORMAT` con la locale
`PA Locale`), la propiedad `config.locale` que cada spec de Deneb fija para sí, y las etiquetas escritas en tablas
calculadas.

## Decisión

- **Números con coma de miles y punto decimal.** `PA Locale` es `en-US` y los 14 specs de Deneb declaran los mismos
  separadores.
- **Meses en español de Perú.** `PA Locale Fecha` es `es-PE`. Cada nombre de mes pasa por `LOWER` y cambia
  «septiembre» por «setiembre», porque el motor puede devolverlo con mayúscula o con la otra grafía.
- **El porcentaje conserva su espacio** (`66.2 %`) y las fechas siguen como `dd/mm/yyyy`.
- **Las cifras van completas**, sin abreviar.
- **El dato no cambia:** el cambio es solo de escritura, y las 9 cifras de control se miden otra vez.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Una sola locale `es-PE` para números y fechas | Los separadores dependerían de la tabla de culturas de cada motor, y el portafolio fija `en-US` para los números |
| Seguir la locale del lector (`USERCULTURE`) | El mismo enlace mostraría cifras distintas, y el prototipo y la documentación no coincidirían con ninguna |
| Quitar `config.locale` de los specs | Deneb tomaría la locale que decida el host, que no está bajo control del reporte |

## Consecuencias

- La spec escribe `63,4` y el reporte, `63.4`: es el mismo número.
- El prototipo de diseño (`reporte/diseno/prototipo/`) conserva `es-ES`: documenta el diseño firmado, y su
  `datos.json` guarda números sin formato.
- Un visual de Deneb nuevo tiene que declarar `config.locale`, y un `FORMAT` nuevo, la locale que corresponda.
- Los segmentadores y los textos propios de Power BI siguen el idioma del navegador del lector.
