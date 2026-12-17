# Cómo colaborar con las plantillas de QeterPanel

Todo lo necesario para crear, validar y probar una plantilla está en el [README](README.md): estructura de carpetas, reglas del `docker-compose.yml`, el `template.toml` y cómo probarla en tu panel.

Antes de abrir un pull request:

- Prueba la plantilla en tu propio QeterPanel.
- Regenera el catálogo con `node build-scripts/generate-meta.js --output meta.json` y valida con `--check`.
- Una plantilla por pull request.
- Si la plantilla viene de otro proyecto, respeta su licencia y deja indicado de dónde viene.
