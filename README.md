# Alertas de vacantes – Sistema Maestro

Revisa cada 15 minutos las vacantes publicadas en
[Sistema Maestro](https://sistemamaestro.mineducacion.gov.co/SistemaMaestro/busquedaVacantes.xhtml)
y manda un mensaje por Telegram cuando aparece una plaza nueva.

- **Zonas:** Huila (incluye Neiva), Tolima, Cundinamarca
- **Áreas:** Ciencias naturales y educación ambiental, Primaria
- Cada mañana (7 a. m.) manda un mensaje de "sigo vigilando" con el total de vacantes.
- Si la página falla o cambia, avisa (máximo una vez cada 12 horas).

## Cambiar zonas o áreas
Edita `DEPARTAMENTOS` y `AREAS` al inicio de `vigilar.py`.
Códigos útiles: Bogotá `11`, Meta `50`, Caquetá `18`, Cauca `19`.
Áreas: física `18`, química `17`, preescolar `1`.

## Secrets necesarios (Settings → Secrets and variables → Actions)
- `TELEGRAM_TOKEN`: token del bot (de @BotFather)
- `TELEGRAM_CHAT_ID`: tu chat id

## Probar a mano
Pestaña **Actions** → "Revisar vacantes Sistema Maestro" → **Run workflow**.

## Archivos
- `vigilar.py`: el programa (solo librería estándar de Python)
- `estado.json`: vacantes ya avisadas, para no repetir mensajes
- `.github/workflows/revisar.yml`: programación cada 15 minutos
