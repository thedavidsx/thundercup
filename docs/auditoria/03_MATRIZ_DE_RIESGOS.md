# 03 · Matriz de riesgos

Probabilidad e impacto van de 1 a 5. El valor es su producto y sirve para ordenar, no como medida exacta.

| ID | Riesgo | Tipo | P | I | Valor | Respuesta | Origen |
|---|---|---|---|---|---|---|---|
| R-01 | Perder horas de trabajo por un cierre o un corte | Funcional | 4 | 5 | **20** | TC-001 ahora, TC-010 y TC-011 después | AUD-003, HA-01 |
| R-02 | La aplicación se cierra al exportar un video largo | Funcional | 3 | 5 | **15** | TC-002 | AUD-008, HA-02 |
| R-03 | Lo exportado se sincroniza con la nube sin que la persona lo sepa | Privacidad | 3 | 5 | **15** | TC-005 | HA-03 |
| R-04 | Decidir mejoras de voz sin medir habla real | Calidad | 4 | 3 | **12** | TC-014 | AUD-009 |
| R-05 | Lo copiado queda en el historial o la nube de Windows | Privacidad | 3 | 4 | **12** | TC-005 | AUD-004 |
| R-06 | Se omite habla real sin aviso | Fidelidad | 2 | 5 | **10** | TC-012 | HA-04 |
| R-07 | Una frase cambia de sentido en un reintento | Fidelidad | 2 | 5 | **10** | TC-003 | AUD-002 |
| R-08 | Una transcripción con errores se usa como acta | Ética | 3 | 3 | **9** | TC-013 | AUD-011 |
| R-09 | Distribuir el ejecutable sin cumplir GPL o LGPL | Legal | 2 | 4 | **8** | No distribuir hasta 0.5.0 | AUD-012 |
| R-10 | Vulnerabilidad en FFmpeg o Qt sin detectar | Seguridad | 2 | 4 | **8** | TC-006, SBOM en 0.5.0 | AUD-005 |
| R-11 | Un error no se puede diagnosticar | Mantención | 3 | 2 | **6** | TC-008 | HA-10 |
| R-12 | Unir un cambio con la CI en rojo | Proceso | 2 | 3 | **6** | TC-006 | HA-05 |
| R-13 | La interfaz no sirve con lector de pantalla | Accesibilidad | 3 | 2 | **6** | Prueba manual en 0.3.0 | AUD-007 |
| R-14 | Otra IA obedece texto de una grabación | Seguridad | 2 | 3 | **6** | TC-005 | AUD-014, HA-06 |

**Mayor riesgo funcional:** R-01. **Mayor riesgo de privacidad:** R-03.

## Matriz de licencias

Licencias declaradas por cada paquete en `uv.lock`. No se leyó el texto de cada una dentro de los binarios de Windows. **No es asesoría legal.**

| Componente | Versión | Licencia | Cómo se distribuye | Obligación identificada | Evidencia | Estado |
|---|---|---|---|---|---|---|
| Código de ThunderCup | 0.2.0 | MIT | Código fuente público | Conservar el aviso | `LICENSE` | Cumple |
| FFmpeg y ffprobe | 9.0.1, compilación «essentials» | **GPL** | Solo en el ejecutable, que no se publica | Ofrecer el código fuente y la licencia | `docs/inventario.md` | **Bloquea la distribución** |
| PyAV, con `libx264` y `libx265` | 19.1.0 | BSD, con bibliotecas **GPL** | Ídem | Ídem | Archivos dentro de `av.libs` | **Bloquea la distribución** |
| Qt y PySide6 | 6.12.1 | LGPL-3.0 o GPL | Ídem, enlace dinámico | Aviso, texto de la licencia y permitir reemplazar la biblioteca | Metadatos | Pendiente |
| FFmpeg dentro de Qt y OpenCV | Las de cada paquete | LGPL-2.1, según el inventario | Ídem | Aviso y texto | `docs/inventario.md` | Por verificar |
| tqdm | 4.70.2 | MPL-2.0 y MIT | Ídem | Indicar dónde está su código | Metadatos | Pendiente |
| Demás paquetes de Python | `uv.lock` | MIT, BSD, Apache-2.0, PSF, MIT-CMU | Ídem | Incluir avisos | Metadatos, revisados uno por uno | Pendiente |
| PyInstaller | 6.22.3 | GPL-2.0 con excepción | Solo el cargador | Según su excepción | `docs/inventario.md` | Por verificar |
| Modelos de voz | Revisiones fijas | MIT | **No viajan**: los baja cada persona | Ninguna al distribuir | `models.py` | Cumple |
| Bitstream Vera | La de reportlab 5.2.0 | Licencia propia, libre | En el ejecutable y en los PDF | Aviso; no venderla sola | `docs/inventario.md` | Pendiente |
| Logotipo e iconos | – | Propios | Repositorio | – | Repositorio | Cumple |

**Requieren un abogado antes de distribuir:** alcance de GPL al entregar programas juntos, forma de cumplir LGPL en un ejecutable empaquetado y conjunto final de avisos.

## Contexto normativo en Chile

- La Ley 21.719 moderniza la protección de datos personales. Una publicación jurídica informa que la [Ley 21.855, publicada el 23 de noviembre de 2026, postergó su vigencia al 15 de octubre de 2027](https://www.anguitaosorio.cl/es/ley-datos-diciembre-2026/). **Falta confirmarlo en el Diario Oficial o en la Biblioteca del Congreso.** Mientras tanto se mantiene la Ley 19.628.
- **Obligación legal:** recae en quien decide para qué se usan los datos. Grabar o procesar a otras personas en el trabajo puede requerir una base legal y avisarles. Depende del caso.
- **Recomendación de diseño, no obligación confirmada:** leyenda de transcripción automática, excluir frases, eliminar proyectos y limitar cuánto se conservan.
