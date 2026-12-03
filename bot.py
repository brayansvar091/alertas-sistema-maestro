"""Funciones para hablar con la API de Telegram (solo librería estándar)."""
import json
import os
import urllib.parse
import urllib.request
import uuid

TOKEN = os.environ.get("TELEGRAM_TOKEN", "")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
ACTIVO = bool(TOKEN and CHAT_ID)

TECLADO = {
    "keyboard": [
        [{"text": "📊 Estado"}, {"text": "🔎 Revisar ahora"}],
        [{"text": "⏸️ Pausar"}, {"text": "▶️ Reanudar"}],
        [{"text": "🔔 Resumen diario"}, {"text": "❓ Ayuda"}],
    ],
    "resize_keyboard": True,
    "is_persistent": False,     # se puede esconder: se abre con el icono de teclado
    "one_time_keyboard": True,  # se esconde solo después de tocar un botón
    "input_field_placeholder": "Escribe /pausa 30/12 o usa los botones",
}

COMANDOS = [
    {"command": "estado", "description": "📊 Ver si el radar está activo"},
    {"command": "revisar", "description": "🔎 Revisar vacantes ahora mismo"},
    {"command": "pausa", "description": "⏸️ Pausar (ej: /pausa 30/12)"},
    {"command": "inicia", "description": "▶️ Reanudar la vigilancia"},
    {"command": "resumen", "description": "🔔 Activar/desactivar resumen diario"},
    {"command": "ayuda", "description": "❓ Cómo usar el bot"},
]


def boton_enlace(texto, url):
    return {"inline_keyboard": [[{"text": texto, "url": url}]]}


def _api(metodo, datos=None, archivo=None):
    url = f"https://api.telegram.org/bot{TOKEN}/{metodo}"
    if archivo:
        limite = uuid.uuid4().hex
        cuerpo = b""
        for k, v in (datos or {}).items():
            cuerpo += (f"--{limite}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n"
                       f"{v}\r\n").encode()
        nombre, contenido = archivo
        cuerpo += (f"--{limite}\r\nContent-Disposition: form-data; name=\"{nombre}\"; "
                   f"filename=\"tarjeta.png\"\r\nContent-Type: image/png\r\n\r\n").encode()
        cuerpo += contenido + f"\r\n--{limite}--\r\n".encode()
        req = urllib.request.Request(url, data=cuerpo, headers={
            "Content-Type": f"multipart/form-data; boundary={limite}"})
    else:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(datos or {}).encode())
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode())


def _markup(teclado):
    return json.dumps(teclado, ensure_ascii=False) if teclado else None


def enviar(texto_html, imagen=None, teclado=None):
    """Envía una tarjeta (si hay imagen) con su texto, o solo texto."""
    print("----- MENSAJE -----\n" + texto_html + ("\n[con tarjeta]" if imagen else "") + "\n-------------------")
    if not ACTIVO:
        return
    datos = {"chat_id": CHAT_ID, "parse_mode": "HTML"}
    if teclado:
        datos["reply_markup"] = _markup(teclado)
    try:
        if imagen:
            if len(texto_html) <= 1000:
                _api("sendPhoto", dict(datos, caption=texto_html), archivo=("photo", imagen))
                return
            # texto largo: la imagen sola y luego el texto
            _api("sendPhoto", {"chat_id": CHAT_ID}, archivo=("photo", imagen))
        _api("sendMessage", dict(datos, text=texto_html[:4096], disable_web_page_preview="true"))
    except Exception as e:  # noqa: BLE001
        print("Telegram rechazó el mensaje:", e)
        try:  # último intento: texto plano sin formato
            import html as _h
            import re as _re
            plano = _h.unescape(_re.sub(r"<[^>]+>", "", texto_html))[:4096]
            _api("sendMessage", {"chat_id": CHAT_ID, "text": plano})
        except Exception as e2:  # noqa: BLE001
            print("Tampoco se pudo enviar en texto plano:", e2)


def mensajes_pendientes():
    """Mensajes que el usuario le escribió al bot desde la última revisión."""
    if not ACTIVO:
        return [], None
    res = _api("getUpdates", {"timeout": 0, "allowed_updates": json.dumps(["message"])})
    mensajes, ultimo = [], None
    for u in res.get("result", []):
        ultimo = u["update_id"]
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) == str(CHAT_ID) and m.get("text"):
            mensajes.append(m["text"].strip())  # se ignoran mensajes de otras personas
    return mensajes, ultimo


def confirmar(ultimo):
    """Marca los mensajes como leídos para no procesarlos dos veces."""
    if ACTIVO and ultimo is not None:
        _api("getUpdates", {"offset": ultimo + 1, "timeout": 0, "limit": 1})


def configurar_menu():
    if ACTIVO:
        _api("setMyCommands", {"commands": json.dumps(COMANDOS, ensure_ascii=False)})
