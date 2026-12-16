# `edu-exams` — Tutor 360° (Edward, 3.° de Primaria)

Portal PWA offline-first con evaluaciones bimestrales interactivas para Edward (3.° B, Sede Vigo).

## Estructura
- `index.html`: Agenda principal del bimestre activo + historial de repasos anteriores (`Jul26/`, `Set26/`, `Oct26/`).
- `manifest.json` y `sw.js`: Soporte PWA instalable y caché offline.
- `[Mes][Año]/[materia]_3grado.html`: Exámenes autocontenidos bajo el estándar **Examen 360°** (actualmente `Dic26/` para el IV Bimestre 2026).
- `raw_classroom/`: Material extraído de Google Classroom (`contenido_iv_bimestre.json` y `resumen_temario_iv_bimestre.md`) que sirve como única fuente pedagógica de verdad.
- `scripts/sync_classroom_pw.py`: Script Playwright para sincronizar adjuntos y texto de Classroom.

## Reglas clave
Consulta `.agent/rules/edu-exams-standards.md` para el detalle completo:
- **4 bloques × 10 preguntas = 40 preguntas** (nota vigesimal `Math.round((aciertos / 40) * 20)`).
- Barra sticky de progreso con bloque activo, contador, comodín 50/50 único, botón `❓ Tengo Duda` (interruptor `.is-duda` que nunca borra la respuesta ni bloquea la evaluación si tiene opción elegida; si se acierta con duda suma a la nota pero entra al modal y al Repaso Quirúrgico), `localStorage` con **TTL obligatorio de 3 horas** (`expiresAt`) y limpieza automática del intento al calificar (sin botones visibles de reinicio manual).
- Validación `.incomplete` con vibración y scroll suave; diagnóstico por bloques (`Dominado >= 80%`, `Repasar >= 60%`, `Refuerzo urgente < 60%`).
- Pizarra didáctica + `Tip/Atajo` por pregunta (priorizando errores), barra sticky post-evaluación y `compartirEvaluacion()` (Google Chat en PC / `navigator.share` en móvil).
- **Quality Gate E2E obligatorio antes de `git push`:** seguir `.agent/workflows/qa-y-deploy.md` usando `chrome-devtools` MCP sobre un servidor HTTP local temporal (`python -m http.server 8080`), exigiendo `0` errores de consola, `0` `404` y simulación E2E completa (`20 / 20`, `localStorage`, reporte y móvil `390×844`).
- **Repaso Quirúrgico Automático (20 Preguntas) y Re-evaluación Dinámica:** cada examen define un `EXAM_ID` único (`<mes><año>_<materia>`) y recalcula desde cero su diagnóstico en `edu_exams_diagnostico_global[EXAM_ID]` en cada nuevo intento: si logra `0` errores y `0` dudas, purga el pendiente y muestra victoria (`20/20 • 0 errores`); si aún tiene fallos/dudas, sobrescribe el diagnóstico con los del último intento (`ronda = 1`) y abre de inmediato (`0 ms`) el modal pedagógico `#repaso-modal` (con desglose por temas, `max-height: 88dvh`, sin cursivas ni jerga técnica). `repaso_quirurgico.html` muestra curso dominado si ya no hay pendientes, transporta diagramas `<svg>` inline y ofrece **feedback inmediato pregunta por pregunta**.
- **Mejoras Pedagógicas y Adaptabilidad Tablet (`v3.0`):** todos los HTML usan `min-height: 100dvh`, `min-width: 0; overflow-wrap: anywhere;`, tipografía `clamp()`, opciones `repeat(2, minmax(0, 1fr))` desde `820px`, botones táctiles (`>= 48px`), mapa rápido colapsable `🗺️ Mapa de preguntas` (`>= 38×38 px`) y lectura en voz alta `🔊 Escuchar` (`window.speechSynthesis`).
- **Protección Anti-Pérdida de Avance (`beforeunload` + `confirm`):** mientras haya avance sin calificar, interceptar `beforeunload` y el clic en volver al inicio para evitar perder respuestas por accidente; al recargar sin finalizar, restaurar el avance desde `localStorage`.
- **Caducidad por Fecha de Examen (`examDate`) y Versionamiento `v[versión].[parche]`:** cada examen incluye `EXAM_DATE` (`YYYY-MM-DD`); al vencer las `23:59:59` de esa fecha se purgan alertas/modales de repaso, se marca `✅ Examen rendido` y se mueve al final de `index.html` con estilo sombreado `.exam-card-completed`. La insignia `#app-version-badge` sincronizada con `sw.js` (`v3.0` / `tutor360-cache-v3.0`: `+0.1` en parches menores, `+1.0` en upgrades de estructura/UX) limpia cachés y recarga al hacer doble clic o doble toque.
