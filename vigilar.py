"""
Radar de vacantes de Sistema Maestro (MEN Colombia) con bot de Telegram.

Cada ejecución (GitHub la lanza cada 15 minutos):
  1. Lee los comandos que le escribiste al bot (/pausa, /inicia, /estado...).
  2. Si el radar está activo, busca vacantes y te avisa SOLO si hay plazas nuevas.

Variables de entorno (en GitHub van como "Secrets"):
  TELEGRAM_TOKEN, TELEGRAM_CHAT_ID
Sin ellas, el programa solo imprime en pantalla (modo prueba).
"""
import hashlib
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

import bot

try:
    import tarjetas
except Exception:  # sin Pillow: se envían mensajes de solo texto
    tarjetas = None

# ----------------------------------------------------------------------------
# CONFIGURACIÓN: cambia aquí lo que quieras vigilar
# ----------------------------------------------------------------------------
DEPARTAMENTOS = {
    "41": "Huila",          # incluye Neiva, Pitalito, Garzón, etc.
    "73": "Tolima",         # incluye Ibagué
    "25": "Cundinamarca",   # incluye Girardot, Fusagasugá, Soacha, etc.
    # "11": "Bogotá D.C",   # quita el # del inicio para vigilar también Bogotá
    # "50": "Meta",
}
AREAS = {
    "3": "Ciencias naturales y educación ambiental",
    "2": "Primaria",
    # "18": "Ciencias naturales física",
    # "17": "Ciencias naturales química",
}
HORA_RESUMEN_DIARIO = 7  # hora de Colombia del resumen diario (si está activado)
# ----------------------------------------------------------------------------

VERSION = 3
URL = "https://sistemamaestro.mineducacion.gov.co/SistemaMaestro/busquedaVacantes.xhtml"
ESTADO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "estado.json")
COLOMBIA = timezone(timedelta(hours=-5))
GRID = "form-busqueda:tabla-vacantes"
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
BOTON_POSTULAR = bot.boton_enlace("🚀 Abrir Sistema Maestro", URL)


class PaginaCambio(Exception):
    """La página respondió algo que no sabemos leer (quizá cambió de diseño)."""


# ============================================================================
# Consulta a Sistema Maestro
# ============================================================================
def nuevo_navegador():
    op = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    op.addheaders = [("User-Agent", "Mozilla/5.0 (alertas-sistema-maestro)")]
    return op


def abrir(op, req, intentos=3):
    for i in range(intentos):
        try:
            return op.open(req, timeout=60).read().decode("utf-8", "replace")
        except Exception:
            if i == intentos - 1:
                raise
            time.sleep(10 * (i + 1))


def campos_formulario(dep, area, vs):
    return {
        "form-busqueda": "form-busqueda",
        "form-busqueda:idInputSecretaria_input": "",
        "form-busqueda:idInputDepartamento_input": dep,
        "form-busqueda:idInputEstablecimiento_input": "",
        "form-busqueda:idInputArea_input": area,
        "form-busqueda:idInputTipoPonderado_input": "",
        "form-busqueda:zoom-actual": "5",
        "javax.faces.ViewState": vs,
    }


def post_ajax(op, datos):
    req = urllib.request.Request(
        URL, data=urllib.parse.urlencode(datos).encode(),
        headers={"Faces-Request": "partial/ajax",
                 "X-Requested-With": "XMLHttpRequest",
                 "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
    return abrir(op, req)


def limpiar(fragmento):
    texto = re.sub(r"<script.*?</script>", " ", fragmento, flags=re.S)
    texto = re.sub(r"<br\s*/?>|</(div|p|tr|li|span|label)>", " | ", texto)
    texto = html.unescape(re.sub(r"<[^>]+>", " ", texto))
    texto = re.sub(r"\s+", " ", texto)
    texto = re.sub(r"(\s*\|\s*)+", " | ", texto)
    return texto.strip(" |")


def extraer_vacantes(resp):
    """Devuelve la lista de textos de cada tarjeta de vacante en la respuesta."""
    i = resp.find(GRID + "_content")
    if i < 0:
        return []
    fin = resp.find(GRID + "_paginator_bottom", i)
    if fin > 0:
        fin = resp.rfind("<", i, fin)  # cortar antes de la etiqueta del paginador
    bloque = resp[i:fin if fin > 0 else len(resp)]
    partes = re.split(r'<div[^>]*class="[^"]*ui-datagrid-column[^"]*"[^>]*>', bloque)[1:]
    vacantes = [limpiar(p) for p in partes]
    return [v for v in vacantes if v and "No existen" not in v]


def buscar(dep, area):
    """Consulta Sistema Maestro. Devuelve (total, [textos de vacantes])."""
    op = nuevo_navegador()
    pagina = abrir(op, URL)
    m = re.search(r'id="javax.faces.ViewState" value="([^"]+)"', pagina)
    if not m:
        raise PaginaCambio("no se encontró el formulario de búsqueda")
    vs = m.group(1)

    datos = campos_formulario(dep, area, vs)
    datos.update({
        "javax.faces.partial.ajax": "true",
        "javax.faces.source": "form-busqueda:busqueda",
        "javax.faces.partial.execute": "@all",
        "javax.faces.partial.render": "accordion",
        "form-busqueda:busqueda": "form-busqueda:busqueda",
    })
    resp = post_ajax(op, datos)
    m = re.search(r"rowCount:(\d+)", resp)
    if not m or "VACANTES DISPONIBLES" not in resp:
        raise PaginaCambio("la respuesta de la búsqueda no tiene el formato esperado")
    total = int(m.group(1))
    vacantes = extraer_vacantes(resp)

    # Si hay más de una página de resultados, pedir el resto
    primero = len(vacantes)
    while total and primero < total and len(vacantes) < total:
        datos = campos_formulario(dep, area, vs)
        datos.update({
            "javax.faces.partial.ajax": "true",
            "javax.faces.source": GRID,
            "javax.faces.partial.execute": GRID,
            "javax.faces.partial.render": GRID,
            GRID + "_pagination": "true",
            GRID + "_first": str(primero),
            GRID + "_rows": "24",
        })
        mas = extraer_vacantes(post_ajax(op, datos))
        if not mas:
            break
        vacantes += mas
        primero += len(mas)
        time.sleep(2)
    return total, vacantes


def revisar_todo():
    """Busca en todas las zonas y áreas. Devuelve lista de resultados."""
    resultados = []
    for dep, nombre_dep in DEPARTAMENTOS.items():
        for area, nombre_area in AREAS.items():
            r = {"dep": dep, "nombre_dep": nombre_dep, "area": area,
                 "nombre_area": nombre_area, "total": 0, "vacantes": [], "error": None}
            try:
                r["total"], r["vacantes"] = buscar(dep, area)
                print(f"{nombre_dep} · {nombre_area}: {r['total']} vacante(s)")
            except Exception as e:  # noqa: BLE001
                r["error"] = str(e)
                print("ERROR", nombre_dep, nombre_area, e, file=sys.stderr)
            resultados.append(r)
            time.sleep(2)
    return resultados


# ============================================================================
# Textos y tarjetas
# ============================================================================
def saludo(ahora):
    if ahora.hour < 12:
        return "Buenos días"
    if ahora.hour < 19:
        return "Buenas tardes"
    return "Buenas noches"


def emoji_hora(ahora):
    return "☀️" if ahora.hour < 12 else ("🌤️" if ahora.hour < 19 else "🌙")


def fecha_larga(d):
    return f"{d.day} de {MESES[d.month - 1]}"


def hora_corta(ahora):
    h = ahora.hour % 12 or 12
    return f"{h}:{ahora.minute:02d} {'a. m.' if ahora.hour < 12 else 'p. m.'}"


def marca_tiempo(ahora):
    return f"{ahora.day} {MESES[ahora.month - 1][:3]}. {ahora.year} · {hora_corta(ahora)}"


def esc(t):
    return html.escape(str(t), quote=False)


def dibujar(**kw):
    if tarjetas is None:
        return None
    try:
        return tarjetas.tarjeta(**kw)
    except Exception as e:  # noqa: BLE001
        print("No se pudo dibujar la tarjeta:", e, file=sys.stderr)
        return None


def filas_de_vacante(texto):
    """Convierte el texto de la vacante en filas (nombre, valor) para la tarjeta."""
    filas = []
    for seg in [s.strip() for s in texto.split("|") if s.strip()]:
        if seg.endswith(":"):
            filas.append([seg[:-1].strip(), ""])
        elif filas and filas[-1][1] == "":
            filas[-1][1] = seg
        elif ":" in seg and len(seg.split(":", 1)[0]) <= 30:
            nombre, valor = seg.split(":", 1)
            filas.append([nombre.strip(), valor.strip()])
        else:
            filas.append(["Detalle", seg])
    return [(n.capitalize(), v) for n, v in filas if v]


def zona_texto():
    return " · ".join(DEPARTAMENTOS.values())


def area_texto():
    return " · ".join(AREAS.values())


def estado_texto(estado):
    p = estado.get("pausa")
    if not p:
        return "Activo"
    return f"En pausa hasta el {fecha_larga(date.fromisoformat(p))}" if p != "indefinida" else "En pausa"


def tarjeta_estado(estado, ahora, insignia, color, etiqueta, titulo, extra=()):
    filas = [("Áreas", area_texto()), *extra,
             ("Revisión", "Cada 15 minutos" if not estado.get("pausa") else "Detenida"),
             ("Resumen diario", "Activado" if estado.get("resumen_diario") else "Desactivado")]
    return dibujar(insignia=insignia, color=color, etiqueta=etiqueta, titulo=titulo,
                   chips=[(z, "azul") for z in DEPARTAMENTOS.values()],
                   filas=filas, pie=f"Actualizado el {marca_tiempo(ahora)}")


def resumen_conteo(resultados):
    filas = []
    for dep, nombre in DEPARTAMENTOS.items():
        rs = [r for r in resultados if r["dep"] == dep]
        if any(r["error"] for r in rs):
            filas.append((nombre, "No se pudo consultar"))
        else:
            n = sum(r["total"] for r in rs)
            filas.append((nombre, f"{n} vacante{'s' if n != 1 else ''}"))
    return filas


AYUDA = (
    "<b>📖 Cómo usar tu radar</b>\n\n"
    "📊 <b>/estado</b> — ver si estoy activo o en pausa\n"
    "🔎 <b>/revisar</b> — revisar vacantes ahora mismo\n"
    "⏸️ <b>/pausa</b> — pausar hasta que digas\n"
    "⏸️ <b>/pausa 30/12</b> — pausar y reactivarme solo ese día\n"
    "▶️ <b>/inicia</b> — reanudar la vigilancia\n"
    "🔔 <b>/resumen</b> — activar o quitar el resumen de cada mañana\n\n"
    "<i>⏱️ Reviso cada 15 minutos, así que tus órdenes las atiendo en la siguiente "
    "revisión (máximo ~15 min). Solo te escribo cuando sale una plaza nueva.</i>"
)


# ============================================================================
# Comandos del usuario
# ============================================================================
def leer_fecha(texto, hoy):
    texto = texto.lower()
    m = re.search(r"(\d{1,2})\s*[/\-.]\s*(\d{1,2})(?:\s*[/\-.]\s*(\d{2,4}))?", texto)
    if m:
        dia, mes, anio = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        m = re.search(r"(\d{1,2})\s*(?:de\s+)?([a-záéíóú]{3,})", texto)
        if not m:
            return None
        mes = next((i + 1 for i, n in enumerate(MESES) if n.startswith(m.group(2)[:3])), None)
        if not mes:
            return None
        dia, anio = int(m.group(1)), None
    try:
        if anio:
            anio = int(anio)
            return date(anio + 2000 if anio < 100 else anio, mes, dia)
        f = date(hoy.year, mes, dia)
        return f if f > hoy else date(hoy.year + 1, mes, dia)
    except ValueError:
        return None


def interpretar(texto):
    t = texto.strip().lower()
    if t.startswith("/"):
        cmd = t.split()[0].split("@")[0][1:]
    else:
        cmd = t
    for clave, palabras in {
        "pausa": ("paus", "deten", "stop"),
        "inicia": ("inicia", "reanud", "activa", "continua", "continúa"),
        "estado": ("estado", "status"),
        "revisar": ("revisa", "buscar"),
        "resumen": ("resumen",),
        "ayuda": ("ayuda", "help", "start", "menu", "menú"),
    }.items():
        if any(p in cmd for p in palabras):
            return clave
    return "ayuda"


def atender(mensajes, estado, ahora):
    """Procesa los mensajes. Devuelve lo que hay que hacer después de buscar."""
    pendientes = set()
    for texto in mensajes:
        accion = interpretar(texto)
        print("Comando recibido:", texto, "->", accion)
        if accion == "pausa":
            hasta = leer_fecha(texto, ahora.date())
            if re.search(r"\d", texto) and not hasta:
                bot.enviar("🤔 No entendí la fecha. Escríbela así: <b>/pausa 30/12</b>")
                continue
            estado["pausa"] = hasta.isoformat() if hasta else "indefinida"
            titulo = (f"En pausa hasta el {fecha_larga(hasta)}" if hasta else "Radar en pausa")
            img = tarjeta_estado(estado, ahora, "EN PAUSA", "ambar", "Vigilancia detenida", titulo)
            cuerpo = (f"⏸️ <b>Listo, me pauso hasta el {fecha_larga(hasta)}.</b>\n"
                      f"Ese día vuelvo a vigilar solito, sin que hagas nada. 😉" if hasta else
                      "⏸️ <b>Listo, quedo en pausa.</b>\nCuando quieras que vuelva, toca "
                      "<b>▶️ Reanudar</b> o escribe /inicia.\n\n"
                      "<i>Tip: con /pausa 30/12 me reactivo solo en esa fecha.</i>")
            bot.enviar(cuerpo, img)
        elif accion == "inicia":
            estado["pausa"] = None
            img = tarjeta_estado(estado, ahora, "ACTIVO", "verde", "Vigilancia reanudada",
                                 "Radar activo de nuevo")
            bot.enviar("▶️ <b>¡De vuelta al trabajo!</b>\nReviso Sistema Maestro cada 15 minutos "
                       "y te aviso apenas salga una plaza. 🔎", img)
            pendientes.add("revisar_silencioso")
        elif accion == "resumen":
            estado["resumen_diario"] = not estado.get("resumen_diario")
            bot.enviar(
                f"🔔 Resumen diario <b>activado</b>: cada día a las {HORA_RESUMEN_DIARIO} a. m. "
                "te cuento cómo va todo." if estado["resumen_diario"] else
                "🔕 Resumen diario <b>desactivado</b>. Solo te escribo cuando salga una plaza.")
        elif accion in ("estado", "revisar"):
            pendientes.add(accion)
        else:
            bot.enviar(AYUDA, teclado=bot.TECLADO)
    return pendientes


# ============================================================================
# Alertas
# ============================================================================
def avisar_vacante(r, texto, ahora, solo_conteo=False):
    dep, area = r["nombre_dep"], r["nombre_area"]
    if solo_conteo:
        titulo = f"{r['total']} vacante{'s' if r['total'] != 1 else ''} en {dep}"
        filas = [("Qué hacer", "Entra a Sistema Maestro para ver el detalle"),
                 ("Detectada", marca_tiempo(ahora))]
    else:
        todas = filas_de_vacante(texto)
        estab = next(((n, v) for n, v in todas if re.search(r"estable|instituc|colegio", n, re.I)), None)
        titulo = estab[1] if estab else f"Nueva plaza en {dep}"
        filas = [f for f in todas if f != estab][:4] + [("Detectada", marca_tiempo(ahora))]
    img = dibujar(insignia="NUEVA PLAZA", color="verde", etiqueta=f"Vacante detectada · {dep}",
                  titulo=titulo, chips=[(area, "verde"), (dep, "azul")], filas=filas,
                  pie="Postúlate rápido: las plazas se van en pocas horas")
    cuerpo = (f"🔔 <b>¡{saludo(ahora)}, profe! Salió una plaza</b> 🎉\n\n"
              f"📍 <b>{esc(dep)}</b>\n"
              f"{'🌿' if 'natural' in area.lower() else '📚'} {esc(area)}\n")
    if not solo_conteo:
        detalle = "\n".join(f"<b>{esc(n)}:</b> {esc(v)}" for n, v in todas) or esc(texto)
        cuerpo += f"\n<blockquote expandable>{detalle}</blockquote>\n"
    cuerpo += "\n⚡ <i>Entra ya, estas plazas vuelan.</i>"
    bot.enviar(cuerpo, img, BOTON_POSTULAR)


def enviar_conteo(resultados, estado, ahora, etiqueta, encabezado):
    total = sum(r["total"] for r in resultados)
    titulo = ("Sin vacantes por ahora" if total == 0 else
              f"{total} vacante{'s' if total != 1 else ''} disponible{'s' if total != 1 else ''}")
    pausado = bool(estado.get("pausa"))
    img = tarjeta_estado(
        estado, ahora, "EN PAUSA" if pausado else "ACTIVO", "ambar" if pausado else "verde",
        etiqueta, titulo, extra=resumen_conteo(resultados)[:3])
    cuerpo = f"{encabezado}\n\n📌 Estado: <b>{esc(estado_texto(estado))}</b>\n"
    cuerpo += ("🔍 No hay vacantes en tus zonas y áreas. Yo sigo pendiente. 👀" if total == 0 else
               f"🎯 Hay <b>{total}</b> vacante(s) en tus zonas. ¡Revisa ya!")
    bot.enviar(cuerpo, img, BOTON_POSTULAR if total else None)


# ============================================================================
# Estado guardado
# ============================================================================
def huella(texto):
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]


def cargar_estado():
    try:
        with open(ESTADO, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def guardar_estado(estado):
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


# ============================================================================
# Programa principal
# ============================================================================
def main():
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    ahora = datetime.now(COLOMBIA)
    hoy = ahora.date()
    estado = cargar_estado()
    estado.setdefault("vistas", {})
    estado.setdefault("pausa", None)
    estado.setdefault("resumen_diario", False)
    if not bot.ACTIVO:
        print("(Modo prueba: sin TELEGRAM_TOKEN/TELEGRAM_CHAT_ID no se envía nada)")

    # 1. Presentación de la versión nueva (una sola vez)
    if estado.get("version") == 2:
        bot.enviar("✨ <b>Listo, escondí los botones.</b>\n\n"
                   "Ya no quedan fijos abajo. Cuando los necesites, toca el ícono de "
                   "<b>teclado ⌘</b> que aparece en la caja de texto, o usa el botón azul "
                   "<b>Menú</b> para ver los comandos. Después de tocar un botón se esconden solos. 😉",
                   teclado=bot.TECLADO)
        estado["version"] = VERSION
    elif estado.get("version") != VERSION:
        bot.configurar_menu()
        img = tarjeta_estado(estado, ahora, "BOT ACTIVO", "azul", "Bienvenido, profe",
                             "Tu radar de plazas está listo",
                             extra=[("Te aviso", "Solo cuando salga una plaza nueva")])
        bot.enviar(f"👋 <b>¡{saludo(ahora)}, profe!</b> {emoji_hora(ahora)}\n\n"
                   "Soy tu radar de vacantes de <b>Sistema Maestro</b>. Vigilo "
                   f"<b>{esc(zona_texto())}</b> en <b>{esc(area_texto())}</b>.\n\n"
                   "✅ Solo te escribo cuando sale una plaza nueva.\n"
                   "🎛️ Abajo tienes el menú con botones.\n\n" + AYUDA.split("\n\n", 1)[1],
                   img, bot.TECLADO)
        estado["version"] = VERSION

    # 2. Reactivación automática al llegar la fecha de la pausa
    p = estado.get("pausa")
    if p and p != "indefinida" and date.fromisoformat(p) <= hoy:
        estado["pausa"] = None
        img = tarjeta_estado(estado, ahora, "ACTIVO", "verde", "Pausa terminada",
                             "¡Volví! Radar activo")
        bot.enviar(f"⏰ <b>{saludo(ahora)}, profe.</b> {emoji_hora(ahora)} Hoy terminó la pausa que programaste.\n"
                   "Ya estoy vigilando Sistema Maestro otra vez. ¡Que salga esa plaza! 🍀", img)

    # 3. Comandos del usuario
    try:
        mensajes, ultimo = bot.mensajes_pendientes()
    except Exception as e:  # noqa: BLE001
        print("No se pudieron leer los mensajes:", e, file=sys.stderr)
        mensajes, ultimo = [], None
    pendientes = atender(mensajes, estado, ahora)
    bot.confirmar(ultimo)

    activo = not estado.get("pausa")
    resumen_toca = (activo and estado.get("resumen_diario")
                    and ahora.hour >= HORA_RESUMEN_DIARIO
                    and estado.get("ultimo_resumen") != hoy.isoformat())
    if not (activo or pendientes):
        print("Radar en pausa:", estado_texto(estado))
    else:
        # 4. Buscar vacantes
        resultados = revisar_todo()
        nuevas = []
        for r in resultados:
            if r["error"]:
                continue
            textos = r["vacantes"] or ([""] if r["total"] else [])
            for v in textos:
                clave = v or f"conteo:{r['total']}"
                h = huella(f"{r['dep']}|{r['area']}|{clave}")
                if h not in estado["vistas"]:
                    estado["vistas"][h] = hoy.isoformat()
                    nuevas.append((r, v))

        # 5. Avisar plazas nuevas (con 6+ se agrupan para no llenarte el chat)
        for r, v in nuevas[:5]:
            avisar_vacante(r, v, ahora, solo_conteo=not v)
        if len(nuevas) > 5:
            resto = "\n".join(f"• <b>{esc(r['nombre_dep'])}</b> · {esc(r['nombre_area'])}: "
                              f"{esc(v[:120] or 'ver en la página')}" for r, v in nuevas[5:20])
            bot.enviar(f"➕ <b>Y {len(nuevas) - 5} plaza(s) nueva(s) más:</b>\n\n{resto}",
                       teclado=BOTON_POSTULAR)

        # 6. Respuestas a /estado y /revisar, y resumen diario
        if "revisar" in pendientes:
            enviar_conteo(resultados, estado, ahora, "Revisión manual",
                          f"🔎 <b>Revisión lista</b> — {hora_corta(ahora)}")
        elif "estado" in pendientes:
            enviar_conteo(resultados, estado, ahora, "Estado del radar",
                          "📊 <b>Así va tu radar</b>")
        elif resumen_toca:
            enviar_conteo(resultados, estado, ahora, "Resumen diario",
                          f"{emoji_hora(ahora)} <b>{saludo(ahora)}, profe.</b> Este es tu resumen del día:")
            estado["ultimo_resumen"] = hoy.isoformat()

        # 7. Aviso si la página falla en TODAS las búsquedas (máx. uno cada 12 h)
        if resultados and all(r["error"] for r in resultados):
            ultimo_err = estado.get("ultimo_aviso_error", "")
            if not ultimo_err or ahora - datetime.fromisoformat(ultimo_err) > timedelta(hours=12):
                bot.enviar("⚠️ <b>No pude revisar Sistema Maestro.</b>\nLa página falló o cambió. "
                           f"<i>{esc(resultados[0]['error'])}</i>\nRevísala tú mientras tanto.",
                           teclado=BOTON_POSTULAR)
                estado["ultimo_aviso_error"] = ahora.isoformat()

    # 8. Mantenimiento: olvidar vacantes viejas y marcar actividad semanal
    #    (GitHub apaga los repos sin actividad en 60 días)
    limite = (hoy - timedelta(days=60)).isoformat()
    estado["vistas"] = {h: f for h, f in estado["vistas"].items() if f[:10] >= limite}
    estado["latido"] = ahora.strftime("%G-S%V")
    guardar_estado(estado)


if __name__ == "__main__":
    main()
