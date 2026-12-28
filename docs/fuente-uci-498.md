# Perfil de la fuente: UCI 498, Incident management process enriched event log

Generado por `herramientas/perfilar_fuente.py`; no se edita a mano.
Dataset de Amaral, Fantinato y Peres (2018), UCI Machine Learning Repository,
https://doi.org/10.24432/C57S4H, licencia CC BY 4.0.

## 1. Origen y forma

- URL: https://archive.ics.uci.edu/static/public/498/incident+management+process+enriched+event+log.zip
- CSV: `incident_event_log.csv`, 46.212.397 bytes, sha256 `fd184bbfd62329cfe093e99da2ea7071905f2ead91900b448eb2635870821bef`.
- Filas (eventos): 141.712. Columnas: 36 (la ficha declara 36).

- En el CSV y no en la ficha: closed_code.
- En la ficha y no en el CSV: close_code.

## 2. Columnas

Faltante codificado como `?`.

| Columna | Tipo | % `?` | Vacíos | Distintos | Más frecuentes |
|---|---|---|---|---|---|
| `number` | texto | 0,0 % | 0 | 24.918 | `INC0019396` (58); `INC0044260` (56); `INC0005927` (46); `INC0020718` (45); `INC0011206` (44) |
| `incident_state` | texto | 0,0 % | 0 | 9 | `Active` (38.716); `New` (36.407); `Resolved` (25.751); `Closed` (24.985); `Awaiting User Info` (14.642) |
| `active` | booleano | 0,0 % | 0 | 2 | `true` (116.726); `false` (24.986) |
| `reassignment_count` | entero | 0,0 % | 0 | 28 | `0` (69.876); `1` (37.104); `2` (15.097); `3` (8.274); `4` (4.614) |
| `reopen_count` | entero | 0,0 % | 0 | 9 | `0` (139.398); `1` (1.918); `2` (190); `3` (107); `4` (48) |
| `sys_mod_count` | entero | 0,0 % | 0 | 115 | `0` (24.913); `1` (22.062); `2` (19.749); `3` (14.168); `4` (10.735) |
| `made_sla` | booleano | 0,0 % | 0 | 2 | `true` (132.497); `false` (9.215) |
| `caller_id` | texto | 0,0 % | 0 | 5.245 | `Caller 1904` (1.425); `Caller 290` (791); `Caller 4514` (716); `Caller 1441` (322); `Caller 298` (293) |
| `opened_by` | texto | 3,4 % | 0 | 208 | `Opened by  17` (41.466); `Opened by  24` (8.063); `Opened by  131` (7.269); `Opened by  108` (6.121); `Opened by  55` (5.655) |
| `opened_at` | fecha | 0,0 % | 0 | 19.849 | `14/4/2016 20:42` (58); `4/7/2016 14:38` (56); `7/3/2016 09:11` (52); `7/3/2016 11:58` (52); `30/3/2016 09:20` (51) |
| `sys_created_by` | texto | 37,5 % | 0 | 186 | `?` (53.076); `Created by 10` (24.223); `Created by 13` (4.511); `Created by 62` (3.943); `Created by 52` (3.551) |
| `sys_created_at` | fecha | 37,5 % | 0 | 11.553 | `?` (53.076); `4/7/2016 14:50` (56); `15/3/2016 15:19` (52); `19/4/2016 11:32` (47); `24/5/2016 09:14` (47) |
| `sys_updated_by` | texto | 0,0 % | 0 | 846 | `Updated by 908` (36.162); `Updated by 44` (12.644); `Updated by 60` (7.009); `Updated by 429` (4.169); `Updated by 859` (2.560) |
| `sys_updated_at` | fecha | 0,0 % | 0 | 50.664 | `24/3/2016 18:40` (420); `24/3/2016 19:00` (405); `24/3/2016 18:51` (400); `24/3/2016 19:01` (393); `24/3/2016 18:41` (386) |
| `contact_type` | texto | 0,0 % | 0 | 5 | `Phone` (140.462); `Self service` (995); `Email` (220); `IVR` (18); `Direct opening` (17) |
| `location` | texto | 0,1 % | 0 | 225 | `Location 204` (31.690); `Location 161` (22.605); `Location 143` (19.245); `Location 108` (12.623); `Location 93` (11.554) |
| `category` | texto | 0,1 % | 0 | 59 | `Category 26` (18.453); `Category 42` (15.977); `Category 53` (15.968); `Category 46` (13.324); `Category 23` (7.779) |
| `subcategory` | texto | 0,1 % | 0 | 255 | `Subcategory 174` (35.785); `Subcategory 223` (15.598); `Subcategory 175` (10.496); `Subcategory 164` (7.880); `Subcategory 9` (4.124) |
| `u_symptom` | texto | 23,3 % | 0 | 526 | `Symptom 491` (51.985); `?` (32.964); `Symptom 534` (5.559); `Symptom 387` (2.583); `Symptom 4` (2.532) |
| `cmdb_ci` | texto | 99,7 % | 0 | 51 | `?` (141.267); `cmdb_ci 31` (32); `cmdb_ci 49` (24); `cmdb_ci 7` (24); `cmdb_ci 11` (21) |
| `impact` | texto | 0,0 % | 0 | 3 | `2 - Medium` (134.335); `3 - Low` (3.886); `1 - High` (3.491) |
| `urgency` | texto | 0,0 % | 0 | 3 | `2 - Medium` (134.094); `1 - High` (4.020); `3 - Low` (3.598) |
| `priority` | texto | 0,0 % | 0 | 4 | `3 - Moderate` (132.452); `4 - Low` (4.030); `2 - High` (2.972); `1 - Critical` (2.258) |
| `assignment_group` | texto | 10,0 % | 0 | 79 | `Group 70` (43.474); `?` (14.213); `Group 25` (7.679); `Group 24` (6.752); `Group 20` (6.170) |
| `assigned_to` | texto | 19,4 % | 0 | 235 | `?` (27.496); `Resolver 17` (10.590); `Resolver 13` (8.802); `Resolver 194` (3.515); `Resolver 57` (3.144) |
| `knowledge` | booleano | 0,0 % | 0 | 2 | `false` (116.349); `true` (25.363) |
| `u_priority_confirmation` | booleano | 0,0 % | 0 | 2 | `false` (100.740); `true` (40.972) |
| `notify` | texto | 0,0 % | 0 | 2 | `Do Not Notify` (141.593); `Send Email` (119) |
| `problem_id` | texto | 98,4 % | 0 | 253 | `?` (139.417); `Problem ID  14` (184); `Problem ID  2` (147); `Problem ID  52` (82); `Problem ID  239` (48) |
| `rfc` | texto | 99,3 % | 0 | 182 | `?` (140.721); `CHG0000132` (20); `CHG0001230` (20); `CHG0000047` (18); `CHG0001656` (17) |
| `vendor` | texto | 99,8 % | 0 | 5 | `?` (141.468); `code 8s` (167); `Vendor 1` (69); `Vendor 3` (6); `Vendor 2` (2) |
| `caused_by` | texto | 100,0 % | 0 | 4 | `?` (141.689); `CHG0000097` (11); `CHG0000132` (7); `CHG0001327` (5) |
| `closed_code` | texto | 0,5 % | 0 | 18 | `code 6` (86.583); `code 7` (20.733); `code 9` (13.562); `code 8` (5.646); `code 5` (4.469) |
| `resolved_by` | texto | 0,2 % | 0 | 217 | `Resolved by 15` (15.421); `Resolved by 11` (12.050); `Resolved by 103` (5.360); `Resolved by 177` (3.811); `Resolved by 53` (3.637) |
| `resolved_at` | fecha | 2,2 % | 0 | 18.506 | `?` (3.141); `3/6/2016 16:29` (93); `3/6/2016 16:28` (85); `3/6/2016 16:27` (83); `3/6/2016 16:31` (59) |
| `closed_at` | fecha | 0,0 % | 0 | 2.707 | `24/3/2016 18:59` (3.324); `24/3/2016 18:50` (2.846); `24/3/2016 18:40` (2.808); `24/3/2016 19:00` (2.780); `24/3/2016 19:01` (2.044) |

## 3. Fechas

Formato probado: `%d/%m/%Y %H:%M` (día primero, sin segundos, sin zona horaria).
Un primer componente mayor que 12 solo es posible si el día va primero.

| Columna | Faltantes | Fallan parseo | 1er comp. > 12 | 2do comp. > 12 | Mínimo | Máximo |
|---|---|---|---|---|---|---|
| `opened_at` | 0 | 0 | 77.911 | 0 | 2016-02-29 01:16:00 | 2017-02-16 14:17:00 |
| `sys_created_at` | 53.076 | 0 | 47.801 | 0 | 2016-02-29 01:23:00 | 2017-01-27 16:59:00 |
| `sys_updated_at` | 0 | 0 | 81.117 | 0 | 2016-02-29 01:23:00 | 2017-02-18 15:00:00 |
| `resolved_at` | 3.141 | 0 | 82.454 | 0 | 2016-02-29 09:04:00 | 2017-02-17 00:47:00 |
| `closed_at` | 0 | 0 | 85.396 | 0 | 2016-02-29 17:47:00 | 2017-02-18 15:00:00 |

## 4. Grano

- Incidentes distintos (`number`): 24.918.
- Claves (`number`, `sys_mod_count`) repetidas: 5, con 5 filas sobrantes, en los incidentes INC0000130, INC0000134, INC0000135, INC0000137, INC0000164.
- Eventos por incidente: mín 2, mediana 5,0, máx 58.
- Incidentes cuya secuencia de `sys_mod_count` empieza en 0: 24.913 (100,0 %).
- Incidentes sin huecos en `sys_mod_count`: 15.659 (62,8 %).
- Incidentes donde `sys_updated_at` retrocede al avanzar `sys_mod_count`: 5.

## 5. Estabilidad por incidente

Un campo que no cambia en ningún incidente es una foto del estado final repetida en
cada evento, no historia.

| Columna | Incidentes donde cambia | % |
|---|---|---|
| `opened_at` | 0 | 0,0 % |
| `resolved_at` | 0 | 0,0 % |
| `closed_at` | 0 | 0,0 % |
| `made_sla` | 9.114 | 36,6 % |
| `caller_id` | 3 | 0,0 % |
| `category` | 1.216 | 4,9 % |
| `subcategory` | 1.799 | 7,2 % |
| `priority` | 383 | 1,5 % |
| `impact` | 315 | 1,3 % |
| `urgency` | 299 | 1,2 % |
| `assignment_group` | 11.344 | 45,5 % |
| `assigned_to` | 8.949 | 35,9 % |
| `contact_type` | 5 | 0,0 % |
| `location` | 108 | 0,4 % |
| `reopen_count` | 275 | 1,1 % |
| `reassignment_count` | 11.369 | 45,6 % |
| `closed_code` | 0 | 0,0 % |

## 6. Coherencia de fechas (último evento de cada incidente)

| Chequeo | Incidentes | % |
|---|---|---|
| `resolved_at` faltante | 1.556 | 6,2 % |
| `closed_at` faltante | 0 | 0,0 % |
| `resolved_at` < `opened_at` | 0 | 0,0 % |
| `closed_at` < `resolved_at` | 0 | 0,0 % |
| `closed_at` < `opened_at` | 0 | 0,0 % |

## 7. Estados

| Estado | Eventos | Incidentes (último evento) | active=true | active=false |
|---|---|---|---|---|
| `Active` | 38.716 | 0 | 38.716 | 0 |
| `New` | 36.407 | 0 | 36.407 | 0 |
| `Resolved` | 25.751 | 0 | 25.750 | 1 |
| `Closed` | 24.985 | 24.918 | 0 | 24.985 |
| `Awaiting User Info` | 14.642 | 0 | 14.642 | 0 |
| `Awaiting Vendor` | 707 | 0 | 707 | 0 |
| `Awaiting Problem` | 461 | 0 | 461 | 0 |
| `Awaiting Evidence` | 38 | 0 | 38 | 0 |
| `-100` | 5 | 0 | 5 | 0 |

## 8. Transiciones y tiempo por estado

Transiciones distintas: 41. Se listan las 30 más frecuentes.

| Desde | Hacia | Veces |
|---|---|---|
| `Resolved` | `Closed` | 24.916 |
| `Active` | `Resolved` | 12.048 |
| `New` | `Active` | 7.936 |
| `New` | `Resolved` | 6.347 |
| `Awaiting User Info` | `Resolved` | 4.657 |
| `Active` | `Awaiting User Info` | 3.629 |
| `New` | `Awaiting User Info` | 1.944 |
| `Awaiting User Info` | `Active` | 1.140 |
| `Resolved` | `Active` | 318 |
| `Awaiting Vendor` | `Resolved` | 191 |
| `Active` | `Awaiting Vendor` | 160 |
| `Awaiting Problem` | `Resolved` | 155 |
| `Active` | `Awaiting Problem` | 146 |
| `New` | `Awaiting Vendor` | 81 |
| `New` | `Awaiting Problem` | 75 |
| `Awaiting Problem` | `Awaiting User Info` | 57 |
| `Awaiting Vendor` | `Active` | 42 |
| `Awaiting Problem` | `Active` | 36 |
| `Awaiting Vendor` | `Awaiting User Info` | 26 |
| `Awaiting User Info` | `Awaiting Problem` | 25 |
| `Awaiting User Info` | `Awaiting Vendor` | 21 |
| `Awaiting Evidence` | `Resolved` | 17 |
| `Closed` | `Active` | 12 |
| `New` | `Closed` | 11 |
| `Awaiting Vendor` | `Awaiting Evidence` | 9 |
| `Awaiting User Info` | `Awaiting Evidence` | 8 |
| `Awaiting Evidence` | `Awaiting Vendor` | 4 |
| `Active` | `Awaiting Evidence` | 3 |
| `Awaiting Problem` | `Awaiting Vendor` | 3 |
| `-100` | `Resolved` | 2 |

Horas entre eventos, atribuidas al estado del evento anterior:

| Estado | Horas | % del total |
|---|---|---|
| `Resolved` | 3.726.116 | 47,4 % |
| `Active` | 1.414.258 | 18,0 % |
| `Awaiting User Info` | 1.230.444 | 15,7 % |
| `New` | 1.084.491 | 13,8 % |
| `Awaiting Vendor` | 270.924 | 3,4 % |
| `Awaiting Problem` | 92.949 | 1,2 % |
| `Closed` | 23.577 | 0,3 % |
| `Awaiting Evidence` | 12.296 | 0,2 % |
| `-100` | 144 | 0,0 % |

## 9. Prioridad contra impacto y urgencia

| impact | urgency | priority | Eventos |
|---|---|---|---|
| `1 - High` | `1 - High` | `1 - Critical` | 2.258 |
| `1 - High` | `2 - Medium` | `2 - High` | 1.233 |
| `2 - Medium` | `1 - High` | `2 - High` | 1.739 |
| `2 - Medium` | `2 - Medium` | `3 - Moderate` | 132.429 |
| `2 - Medium` | `3 - Low` | `4 - Low` | 167 |
| `3 - Low` | `1 - High` | `3 - Moderate` | 23 |
| `3 - Low` | `2 - Medium` | `4 - Low` | 432 |
| `3 - Low` | `3 - Low` | `4 - Low` | 3.431 |

## 10. `made_sla` y horas de apertura a resolución (último evento)

Si `made_sla=false` concentra tiempos más largos, `true` significa que se cumplió.

| priority | made_sla | Incidentes | Horas |
|---|---|---|---|
| `1 - Critical` | `false` | 265 | n=265, mín=0,1, p50=89,5, p90=616,8, p99=3.588,1, máx=5.056,5 |
| `1 - Critical` | `true` | 5 | n=5, mín=0,6, p50=2,7, p90=5,8, p99=6,3, máx=6,4 |
| `2 - High` | `false` | 406 | n=406, mín=0,1, p50=40,8, p90=381,6, p99=968,7, máx=3.720,8 |
| `2 - High` | `true` | 2 | n=2, mín=0,1, p50=0,7, p90=1,2, p99=1,3, máx=1,3 |
| `3 - Moderate` | `false` | 8.321 | n=8.136, mín=0,0, p50=212,9, p90=909,8, p99=4.639,9, máx=8.070,2 |
| `3 - Moderate` | `true` | 15.145 | n=13.874, mín=0,0, p50=1,1, p90=57,0, p99=120,3, máx=738,0 |
| `4 - Low` | `false` | 123 | n=123, mín=1,8, p50=529,2, p90=3.144,3, p99=7.315,9, máx=8.020,3 |
| `4 - Low` | `true` | 651 | n=551, mín=0,0, p50=1,0, p90=167,7, p99=335,9, máx=387,5 |

## 11. Reaperturas y reasignaciones (último evento)

- `reassignment_count`: media 0,94, mediana 0,0, máx 27; con al menos una: 11.369.
- Incidentes que en el log pasan de `Resolved` a un estado distinto de `Closed`: 265.

| reopen_count | Incidentes |
|---|---|
| 0 | 24.643 |
| 1 | 245 |
| 2 | 19 |
| 3 | 4 |
| 4 | 4 |
| 6 | 2 |
| 8 | 1 |

## 12. Volumen por mes de apertura

| Mes | Incidentes |
|---|---|
| 2016-02 | 207 |
| 2016-03 | 8.995 |
| 2016-04 | 7.934 |
| 2016-05 | 7.508 |
| 2016-06 | 5 |
| 2016-07 | 14 |
| 2016-08 | 15 |
| 2016-09 | 12 |
| 2016-10 | 16 |
| 2016-11 | 26 |
| 2016-12 | 37 |
| 2017-01 | 94 |
| 2017-02 | 55 |

## 13. Fecha de resolución derivada y cierre

Regla probada: `resolved_at` del último evento; si falta, `sys_updated_at` del último
evento `Resolved`.

- Origen de la fecha: fuente 23.362, log 1.543, ninguno 13.
- Donde existen los dos, el último evento `Resolved` coincide al minuto con `resolved_at` en 23.362 de 23.362 (100,0 %).
- Horas de apertura a resolución derivada: n=24.905, mín=0,0, p50=16,1, p90=361,1, p99=2.759,9, máx=8.070,2.
- Días de resolución a cierre: p50=5,02, p90=7,62.

Días con más cierres (`closed_at`):

| Día | Incidentes cerrados |
|---|---|
| 24/3/2016 | 3.114 |
| 23/5/2016 | 523 |
| 27/3/2016 | 490 |
| 10/4/2016 | 484 |
| 30/4/2016 | 472 |

## 14. Anomalías

- Eventos con estado fuera de los 8 del dominio: 5, en los incidentes INC0028089, INC0030413.
- Cambios de `made_sla` del primer al último evento: true a false: 9.114.

## 15. Cifras candidatas a control

Calculadas sobre el archivo completo, sin filtros. Se acuerdan en la spec.

| Cifra | Valor |
|---|---|
| Eventos | 141.712 |
| Incidentes | 24.918 |
| Incidentes con último estado `Closed` | 24.918 |
| Incidentes con `made_sla=true` (último evento) | 15.803 |
| % `made_sla=true` sobre incidentes | 63,4 % |
| Incidentes con fecha de resolución derivada | 24.905 |
| Mediana de horas a resolución derivada | 16,08 |
| Promedio de horas a resolución derivada | 167,28 |
| Incidentes con `reopen_count` > 0 | 275 |
| Suma de `reassignment_count` (último evento) | 23.414 |
