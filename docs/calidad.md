# Verificación y entrega

## Base

Configurar en pyproject.toml las herramientas de desarrollo y registrar los comandos reproducibles en el README. Usar versiones compatibles fijadas y un entorno limpio. Adaptar los comandos siguientes a la estructura efectiva y ejecutarlos una vez creado el proyecto.

```sh
ruff check src tests
ruff format --check src tests
mypy src
lint-imports
pytest -q --cov=videoscriptio --cov-report=term-missing
bandit -r src
pip-audit
```

Instalar el paquete en modo editable para comprobar imports. Ejecutar pip-audit sobre el entorno de distribución reproducido desde el bloqueo, separado de entornos privados. La consulta de avisos puede requerir red en desarrollo. Revisar por separado FFmpeg y dependencias nativas. No presentar un análisis omitido como aprobado.

## Contratos de importación

Configurar Import Linter sobre videoscriptio y complementar con pruebas de arquitectura para bibliotecas externas. Cubrir como mínimo estas reglas:

- domain no importa application, presentation, infrastructure ni bootstrap.
- application no importa presentation, infrastructure ni bootstrap.
- Los dos núcleos anteriores no importan PySide6, cv2, faster_whisper ni reportlab. No lanzan procesos ni escriben archivos.
- presentation e infrastructure son independientes entre sí y no importan bootstrap. presentation no invoca motores ni usa subprocess.
- Inyección explícita en bootstrap. Verificar que el núcleo se puede importar en un proceso limpio sin inicializar Qt ni cargar modelos.
- Comprobar el verificador con una infracción temporal controlada. Eliminar el ejemplo después de probarlo y repetir la suite sobre el árbol limpio.

## Integración continua

Preparar pre-commit para comprobaciones locales rápidas. Si el repositorio usa GitHub Actions, configurar CI con permisos mínimos, sin datos reales, sin publicación automática y sin credenciales de usuario en pruebas. Separar pruebas rápidas con dobles de las de integración con binarios y modelos. Documentar ejecución local equivalente. En Windows validar instalación, rutas, escalado y cancelación de procesos.

## Criterio de cierre

Cada cambio debe incluir alcance entregado, archivos cambiados, prueba del caso esperado y del fallo, comandos con resultado, controles de seguridad aplicables y pendientes. Si cambia la UI, incluir una captura real. Indicar cobertura observada y áreas críticas sin probar. Registrar hallazgos con severidad, responsable y corrección. No ocultar errores mediante exclusiones globales. Una revisión de seguridad pendiente debe aparecer expresamente en el informe.
