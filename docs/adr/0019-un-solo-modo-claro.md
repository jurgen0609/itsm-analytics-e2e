# ADR 0019: un solo modo, claro

- Estado: aceptada; rige cuando se reconstruya el reporte (enmienda E9)
- Fecha: 2026-12-23
- Tramo: rediseño del reporte, posterior a T7
- Reemplaza al [ADR 0013](0013-interruptor-de-modo-con-chrome-en-visuales.md)

## Contexto

El reporte publicado alterna una paleta clara y una oscura con un interruptor en la cabecera. El
[ADR 0013](0013-interruptor-de-modo-con-chrome-en-visuales.md) muestra lo que eso pide en Power BI: el
chrome va en visuales de imagen por duplicado, cada página necesita sus marcadores de modo, hay una
tabla `Modo`, cada medida de color tiene dos ramas y el tema del informe solo sirve para uno de los dos.

El [rediseño firmado el 2026-12-23](../../reporte/diseno/wireframe.md) lo lee un gerente de TI en su
escritorio, y ninguna de sus preguntas de negocio depende del modo.

## Decisión

El reporte tiene un solo modo, claro. Al reconstruirlo salen el interruptor, los visuales y
marcadores que alternan el chrome, la tabla `Modo`, la medida `PA Modo` y la rama oscura de las medidas
`CO`. Los tokens, el tema y la medición de contraste quedan con un solo modo.

## Alternativas

| Alternativa | Por qué no |
|---|---|
| Mantener los dos modos | Cada cambio de diseño se construye y se verifica dos veces en las 6 páginas, por una preferencia que no responde ninguna pregunta del reporte |
| Un solo modo, oscuro | El rediseño firmado es claro: las tarjetas sobre un lienzo claro separan los bloques con menos color |

## Consecuencias

- El chrome pasa a ser el fondo de cada página y deja de necesitar visuales de imagen propios.
- Las medidas de color quedan con un solo valor por rol.
- Quien prefiera el modo oscuro lo pierde. El enlace público se conserva.
- El README, las capturas y la ficha del sitio dejan de ofrecer el modo oscuro al republicar.
