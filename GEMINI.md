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
- Barra sticky de progreso con bloque activo, contador, comodín 50/50 único, botón `❓ Tengo Duda` y `localStorage` por examen.
- Validación `.incomplete` con vibración y scroll suave; diagnóstico por bloques (`Dominado >= 80%`, `Repasar >= 60%`, `Refuerzo urgente < 60%`).
- Pizarra didáctica + `Tip/Atajo` por pregunta (priorizando errores), barra sticky post-evaluación y `compartirEvaluacion()` (Google Chat en PC / `navigator.share` en móvil).
