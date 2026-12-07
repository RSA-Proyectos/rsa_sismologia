---
name: rsa-sismologia-reglas
description: Reglas canónicas y compatibilidad DeepSeek para el repositorio rsa_sismologia (referencia a AGENTS.md y .agents/)
alwaysApply: true
---

# Reglas para Continue.dev (DeepSeek) — `rsa_sismologia`

Antes de proponer o editar código en este repositorio, lee y obedece:
1. `AGENTS.md` (manifiesto canónico y Reglas Madres inviolables).
2. `.agents/rules/00-prioridad-y-alcance.md` y las reglas aplicables en `.agents/rules/` (`10-codigo-python.md`, `20-interfaz-pyqt5.md`, `30-datos-sismologicos.md`, `40-prohibiciones.md`, `50-sesion-documentacion.md`).
3. El archivo `<script>_contx.md` del archivo que vayas a modificar.
4. Las skills en `.agents/skills/` cuando se solicite documentación técnica, ADR o transición.

## Reglas Inviolables (ver `AGENTS.md`)
- **Nunca ejecutar `git commit` ni `git push`**; solo redactar el mensaje de commit si el usuario lo pide.
- **Cero acceso a GitHub**.
- Código, nombres de variables/funciones, comentarios y respuestas siempre en **español**.
- Entorno oficial: **Windows + Python 3.9**; interfaces PyQt5 estrictamente vía archivos **`.ui`** (`uic.loadUi`).
- Respetar el **Scope Lock** y no tocar unidades de datos operativos (`G:\Mi unidad\DIA\`, etc.).
