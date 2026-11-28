# Contribuir

Gracias por revisar el proyecto. Es una demostración de portafolio con datos ficticios: no
incluyas datos personales reales, secretos ni rutas absolutas del equipo de desarrollo.

## Requisitos

- Python 3.12 (`uv` lo instala si hace falta).
- [uv](https://docs.astral.sh/uv/) para el entorno y el lockfile.
- Node 24 y pnpm (solo para la interfaz web, a partir de la tarea T17).

## Puesta en marcha

```bash
uv sync --extra openai
uv run clinic-mail version
```

## Comandos de calidad

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy --strict src
uv run lint-imports
uv lock --check
uv run pytest -m "not e2e and not docker" -q --cov=clinic_email_agent --cov-fail-under=85
```

Antes de abrir un cambio ejecuta la lista completa; la CI repite los mismos pasos en Linux,
Windows y macOS.

## Convenciones

- Código, identificadores, comentarios, mensajes de commit y ayuda de CLI en inglés.
- Textos de interfaz y conversaciones del agente en español de Ecuador, centralizados en el
  archivo de locale.
- Commits en formato [Conventional Commits](https://www.conventionalcommits.org/), en inglés,
  sin atribución de herramientas de IA.
- Pruebas primero (RED → GREEN → refactor); no se debilitan ni se omiten pruebas para lograr
  verde.
- Los cambios de arquitectura se registran en `docs/adr/`.

## Cómo añadir un correo al corpus o un escenario de evaluación

1. Añade la especificación en `src/clinic_email_agent/corpus/specs_*.py` (a partir de T9).
2. Regenera con `uv run clinic-mail corpus build` y verifica con
   `uv run clinic-mail corpus verify`.
3. Si el correo pertenece a un escenario, crea el YAML en `evals/scenarios/` (a partir de
   T21) con sus aserciones explícitas.
4. No edites etiquetas del manifiesto para que pasen las pruebas: corrige el generador o el
   detector y registra el ajuste.

## Reportes de seguridad

Consulta [SECURITY.md](SECURITY.md); no abras un issue público con detalles explotables.
