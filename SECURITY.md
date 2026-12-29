# Informar una vulnerabilidad

No abras un issue público con los detalles.

Usa el aviso privado de vulnerabilidades de GitHub: en la página del repositorio, pestaña
**Security**, botón **Report a vulnerability**. Si ese botón no aparece, abre un issue que solo
pida un canal privado, sin describir la falla.

Ayuda que incluyas:

- la versión o el commit, y el sistema operativo;
- los pasos para repetirlo, con un archivo **sintético** si hace falta un video;
- qué podría lograr alguien con la falla.

No envíes videos, transcripciones ni registros de personas reales.

## Qué se corrige

Se corrige sobre la rama `main`. No se mantienen versiones anteriores y no hay un plazo de respuesta
comprometido.

Los controles del producto están en [docs/seguridad.md](docs/seguridad.md). Las dependencias de
Python que se distribuyen se auditan con cada cambio y una vez por semana. FFmpeg, Qt y las demás
bibliotecas nativas no tienen auditoría automática.
