# Contraste del design system

Generado por `herramientas/medir_contraste.py` desde `reporte/diseno/tokens.json`.
Mínimos de WCAG 2.2: 4.5 para texto (1.4.3) y 3.0 para
gráficos y bordes (1.4.11).

Resultado: **cumple**.

| Frente | Fondo | Colores | Razón | Mínimo | Resultado | Uso |
|---|---|---|---|---|---|---|
| `tinta` | `panel` | #1A1F2B sobre #FFFFFF | 16.47 | 4.5 | AA | Texto sobre panel |
| `tinta` | `lienzo` | #1A1F2B sobre #F4F6FB | 15.24 | 4.5 | AA | Titular sobre el lienzo |
| `tintaSuave` | `panel` | #555B69 sobre #FFFFFF | 6.80 | 4.5 | AA | Etiquetas sobre panel |
| `tintaSuave` | `lienzo` | #555B69 sobre #F4F6FB | 6.29 | 4.5 | AA | Pie sobre el lienzo |
| `accion` | `panel` | #415796 sobre #FFFFFF | 6.93 | 4.5 | AA | Enlace y cifra en foco |
| `sobreAccion` | `accion` | #FFFFFF sobre #415796 | 6.93 | 4.5 | AA | Letra del monograma y botón lleno |
| `tintaSuave` | `accionSuave` | #555B69 sobre #E3EBFF | 5.70 | 4.5 | AA | «Sin casos» en la prioridad elegida |
| `marcaTinta` | `accionSuave` | #223059 sobre #E3EBFF | 10.76 | 4.5 | AA | Marca sobre su fondo suave |
| `bien` | `bienSuave` | #1C7355 sobre #E0F7E9 | 5.13 | 4.5 | AA | Chip de variación favorable |
| `falla` | `fallaSuave` | #B83A28 sobre #FEEBE8 | 4.97 | 4.5 | AA | Chip de variación desfavorable |
| `aviso` | `panel` | #946000 sobre #FFFFFF | 5.34 | 4.5 | AA | Valor cerca de la meta |
| `accion` | `panel` | #415796 sobre #FFFFFF | 6.93 | 3.0 | AA | Barra en foco |
| `contexto` | `panel` | #8690AA sobre #FFFFFF | 3.19 | 3.0 | AA | Barra de contexto |
| `foco` | `panel` | #415796 sobre #FFFFFF | 6.93 | 3.0 | AA | Anillo de lo elegido sobre panel |
| `foco` | `lienzo` | #415796 sobre #F4F6FB | 6.41 | 3.0 | AA | Anillo de lo elegido sobre el lienzo |
| `tinta` | `accionSuave` | #1A1F2B sobre #E3EBFF | 13.80 | 4.5 | AA | fila elegida de un ranking |
| `tinta` | `accion40` | #1A1F2B sobre #B3BCD5 | 8.68 | 4.5 | AA | celda de un mes, en su intensidad máxima |
| `aviso` | `aviso12` | #946000 sobre #F2ECE0 | 4.54 | 4.5 | AA | chip de aviso de Confianza de la información |
| `accion` | `lienzo` | #415796 sobre #F4F6FB | 6.41 | 3.0 | AA | barra en foco sobre su riel y página activa |

## Cobertura

El PBIP (`.tmdl`, `.json` y `.svg`, sin `.pbi/`) usa 14 colores
distintos. Todo color que no es token tiene que estar en la lista de colores sin rol:

| Color | Por qué no es token |
|---|---|
| `#000000` | la misma sombra en el tema y en los paneles, con su transparencia aparte |

Ningún otro color: los pares medidos son los colores que se pintan.

## Límites de la medición

- Se miden los pares que declaran los tokens y los de `PARES_PROPIOS`. Un color pintado
  sobre un fondo que no está en esas listas no se mide.
- `contexto` sobre `lienzo` da 2.95. Es el borde de los filtros y la barra de contexto sobre
  su riel. No se mide como par: el borde se distingue de su relleno (`panel`, 3.19) y cada
  barra lleva su cifra al lado.
- No se mide lo que Power BI pinta solo, sin un color del reporte: el resaltado al pasar
  el mouse y las casillas de la lista desplegable, el contorno de la caja cerrada de los
  segmentadores, los menús contextuales, el encabezado de los visuales, los tooltips por
  defecto y las barras de desplazamiento.
