"""
Vigila las vacantes docentes de Sistema Maestro (MEN Colombia) y avisa por Telegram
cuando aparece una plaza nueva en los departamentos y áreas configurados.

Solo usa la librería estándar de Python (no hay que instalar nada).

Variables de entorno (en GitHub van como "Secrets"):
  TELEGRAM_TOKEN    token del bot que da @BotFather
  TELEGRAM_CHAT_ID  tu chat id
Si no están, el programa solo imprime en pantalla (útil para probar).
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
from datetime import datetime, timedelta, timezone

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
HORA_RESUMEN_DIARIO = 7  # hora de Colombia en que manda el "sigo vigilando"
# ----------------------------------------------------------------------------

URL = "https://sistemamaestro.mineducacion.gov.co/SistemaMaestro/busquedaVacantes.xhtml"
ESTADO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "estado.json")
COLOMBIA = timezone(timedelta(hours=-5))
GRID = "form-busqueda:tabla-vacantes"


class PaginaCambio(Exception):
    """La página respondió algo que no sabemos leer (quizá cambió de diseño)."""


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


def huella(texto):
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]


def enviar_telegram(mensaje):
    token = os.environ.get("TELEGRAM_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    print("----- MENSAJE -----\n" + mensaje + "\n-------------------")
    if not token or not chat:
        print("(Sin TELEGRAM_TOKEN/TELEGRAM_CHAT_ID: no se envía a Telegram)")
        return
    for trozo in [mensaje[i:i + 3900] for i in range(0, len(mensaje), 3900)]:
        datos = urllib.parse.urlencode({
            "chat_id": chat, "text": trozo,
            "disable_web_page_preview": "true"}).encode()
        urllib.request.urlopen(
            f"https://api.telegram.org/bot{token}/sendMessage", data=datos, timeout=30)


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


def main():
    for flujo in (sys.stdout, sys.stderr):
        try:
            flujo.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    ahora = datetime.now(COLOMBIA)
    estado = cargar_estado()
    vistas = estado.get("vistas", {})          # huella -> fecha en que se vio
    nuevas, disponibles, errores = [], 0, []

    for dep, nombre_dep in DEPARTAMENTOS.items():
        for area, nombre_area in AREAS.items():
            etiqueta = f"{nombre_dep} · {nombre_area}"
            try:
                total, vacantes = buscar(dep, area)
            except Exception as e:  # noqa: BLE001
                errores.append(f"{etiqueta}: {e}")
                print("ERROR", etiqueta, e, file=sys.stderr)
                continue
            print(f"{etiqueta}: {total} vacante(s)")
            disponibles += total
            if total and not vacantes:
                # Hay resultados pero no pudimos leer el detalle: avisar igual
                vacantes = [f"{total} vacante(s) (no se pudo leer el detalle, revisa la página)"]
            for v in vacantes:
                h = huella(f"{dep}|{area}|{v}")
                if h not in vistas:
                    vistas[h] = ahora.strftime("%Y-%m-%d %H:%M")
                    nuevas.append((etiqueta, v))
            time.sleep(2)

    if nuevas:
        lineas = [f"🔔 ¡{len(nuevas)} PLAZA(S) NUEVA(S) EN SISTEMA MAESTRO!", ""]
        for etiqueta, v in nuevas:
            lineas += [f"📍 {etiqueta}", f"   {v}", ""]
        lineas += ["👉 Entra ya: " + URL]
        enviar_telegram("\n".join(lineas))

    # Aviso si la página falla en TODAS las búsquedas (máximo uno cada 12 h)
    total_busquedas = len(DEPARTAMENTOS) * len(AREAS)
    if len(errores) == total_busquedas:
        ultimo = estado.get("ultimo_aviso_error", "")
        if not ultimo or ahora - datetime.fromisoformat(ultimo) > timedelta(hours=12):
            enviar_telegram("⚠️ No pude revisar Sistema Maestro (la página falló o cambió).\n"
                            + "\n".join(errores[:3]) + "\nRevísala manualmente: " + URL)
            estado["ultimo_aviso_error"] = ahora.isoformat()

    # Resumen diario para que sepas que sigue funcionando
    hoy = ahora.strftime("%Y-%m-%d")
    if ahora.hour >= HORA_RESUMEN_DIARIO and estado.get("ultimo_resumen") != hoy:
        enviar_telegram(
            f"☀️ Buenos días. Sigo vigilando Sistema Maestro cada 15 min.\n"
            f"Zonas: {', '.join(DEPARTAMENTOS.values())}\n"
            f"Áreas: {', '.join(AREAS.values())}\n"
            f"Vacantes disponibles ahora mismo: {disponibles}"
            + (f"\n(Hubo {len(errores)} búsqueda(s) con error)" if errores else ""))
        estado["ultimo_resumen"] = hoy

    # Olvidar vacantes vistas hace más de 60 días
    limite = (ahora - timedelta(days=60)).strftime("%Y-%m-%d")
    estado["vistas"] = {h: f for h, f in vistas.items() if f >= limite}
    guardar_estado(estado)


if __name__ == "__main__":
    main()
