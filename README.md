# Radar de vacantes – Sistema Maestro

Bot de Telegram que revisa cada 15 minutos las vacantes publicadas en
[Sistema Maestro](https://sistemamaestro.mineducacion.gov.co/SistemaMaestro/busquedaVacantes.xhtml)
y te avisa **solo cuando aparece una plaza nueva**, con una tarjeta gráfica y un botón para postularte.

- **Zonas:** Huila (incluye Neiva), Tolima, Cundinamarca
- **Áreas:** Ciencias naturales y educación ambiental, Primaria

## Comandos del bot
| Comando | Qué hace |
|---|---|
| `/estado` | Muestra si el radar está activo o en pausa y cuántas vacantes hay |
| `/revisar` | Revisa vacantes ahora mismo |
| `/pausa` | Pausa hasta que digas `/inicia` |
| `/pausa 30/12` | Pausa y se reactiva solo ese día |
| `/inicia` | Reanuda la vigilancia |
| `/resumen` | Activa o quita el resumen diario de las 7 a. m. |
| `/ayuda` | Muestra la ayuda |

También hay un menú de botones fijo en el chat. Como el bot corre en GitHub Actions
(no en un servidor 24/7), las órdenes se atienden en la siguiente revisión (máximo ~15 min).

## Cambiar zonas o áreas
Edita `DEPARTAMENTOS` y `AREAS` al inicio de `vigilar.py`.
Códigos útiles: Bogotá `11`, Meta `50`, Caquetá `18`, Cauca `19`.
Áreas: física `18`, química `17`, preescolar `1`.

## Secrets necesarios (Settings → Secrets and variables → Actions)
- `TELEGRAM_TOKEN`: token del bot (de @BotFather)
- `TELEGRAM_CHAT_ID`: tu chat id (solo ese chat puede dar órdenes al bot)

## Archivos
- `vigilar.py`: búsqueda de vacantes, comandos y alertas
- `bot.py`: conexión con Telegram
- `tarjetas.py`: dibuja las tarjetas (imágenes) de las alertas
- `estado.json`: pausa, preferencias y vacantes ya avisadas
- `.github/workflows/revisar.yml`: programación cada 15 minutos
