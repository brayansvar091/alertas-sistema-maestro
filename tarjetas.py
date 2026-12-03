"""Dibuja las tarjetas (imágenes PNG) que el bot manda a Telegram."""
import io
import os

from PIL import Image, ImageDraw, ImageFont

ANCHO, ALTO = 1200, 675
S = 2  # se dibuja al doble de tamaño y se reduce: bordes más suaves

NAVY_1 = (9, 24, 48)
NAVY_2 = (21, 58, 110)
BLANCO = (255, 255, 255)
TEXTO = (17, 24, 39)
GRIS = (100, 116, 139)
GRIS_CLARO = (226, 232, 240)
AZUL_SUAVE = (148, 175, 214)

COLORES = {
    "verde": ((22, 163, 74), (220, 252, 231)),
    "ambar": ((217, 119, 6), (254, 243, 199)),
    "azul": ((37, 99, 235), (219, 234, 254)),
    "morado": ((124, 58, 237), (237, 233, 254)),
    "rojo": ((220, 38, 38), (254, 226, 226)),
}

_FUENTES = {
    "bold": ["C:/Windows/Fonts/segoeuib.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "semi": ["C:/Windows/Fonts/seguisb.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    "normal": ["C:/Windows/Fonts/segoeui.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
               "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"],
}


def fuente(tipo, tam):
    for ruta in _FUENTES[tipo]:
        if os.path.exists(ruta):
            return ImageFont.truetype(ruta, tam * S)
    return ImageFont.load_default(tam * S)


def _envolver(d, texto, f, ancho, max_lineas):
    palabras, lineas, actual = texto.split(), [], ""
    for p in palabras:
        prueba = (actual + " " + p).strip()
        if d.textlength(prueba, font=f) <= ancho:
            actual = prueba
        else:
            if actual:
                lineas.append(actual)
            actual = p
    if actual:
        lineas.append(actual)
    if len(lineas) > max_lineas:
        lineas = lineas[:max_lineas]
        while d.textlength(lineas[-1] + "…", font=f) > ancho and lineas[-1]:
            lineas[-1] = lineas[-1][:-1]
        lineas[-1] += "…"
    return lineas


def _fondo():
    img = Image.new("RGB", (ANCHO * S, ALTO * S), NAVY_1)
    d = ImageDraw.Draw(img)
    for y in range(ALTO * S):  # degradado vertical
        t = y / (ALTO * S)
        d.line([(0, y), (ANCHO * S, y)], fill=tuple(
            int(NAVY_1[i] + (NAVY_2[i] - NAVY_1[i]) * t) for i in range(3)))
    # círculos decorativos
    capa = Image.new("RGBA", img.size, (0, 0, 0, 0))
    dc = ImageDraw.Draw(capa)
    dc.ellipse([(ANCHO - 260) * S, -180 * S, (ANCHO + 160) * S, 240 * S], fill=(255, 255, 255, 14))
    dc.ellipse([(ANCHO - 140) * S, 40 * S, (ANCHO + 60) * S, 240 * S], fill=(255, 255, 255, 10))
    img.paste(capa, (0, 0), capa)
    return img, ImageDraw.Draw(img)


def _logo(d):
    x, y = 56 * S, 44 * S
    # icono: lupa sobre birrete simplificado
    d.ellipse([x, y, x + 52 * S, y + 52 * S], fill=(255, 255, 255))
    d.ellipse([x + 13 * S, y + 11 * S, x + 37 * S, y + 35 * S], outline=NAVY_2, width=5 * S)
    d.line([x + 33 * S, y + 32 * S, x + 42 * S, y + 42 * S], fill=NAVY_2, width=6 * S)
    d.text((x + 70 * S, y - 2 * S), "SISTEMA MAESTRO", font=fuente("bold", 26), fill=BLANCO)
    d.text((x + 70 * S, y + 30 * S), "Radar de vacantes docentes", font=fuente("normal", 19), fill=AZUL_SUAVE)


def _insignia(d, texto, color):
    fuerte, _ = COLORES[color]
    f = fuente("bold", 18)
    w = d.textlength(texto, font=f)
    x2, y1 = (ANCHO - 56) * S, 50 * S
    x1 = x2 - w - 52 * S
    d.rounded_rectangle([x1, y1, x2, y1 + 42 * S], radius=21 * S, fill=fuerte)
    d.ellipse([x1 + 16 * S, y1 + 16 * S, x1 + 26 * S, y1 + 26 * S], fill=BLANCO)
    d.text((x1 + 36 * S, y1 + 9 * S), texto, font=f, fill=BLANCO)


def tarjeta(insignia, color, etiqueta, titulo, chips=(), filas=(), pie=""):
    """
    insignia: texto de la píldora arriba a la derecha (p. ej. "NUEVA PLAZA")
    color:    verde | ambar | azul | morado | rojo
    etiqueta: texto pequeño en mayúsculas sobre el título
    titulo:   texto grande
    chips:    lista de (texto, color) que se muestran como etiquetas de color
    filas:    lista de (nombre, valor) con los detalles
    pie:      texto pequeño al pie
    """
    img, d = _fondo()
    _logo(d)
    _insignia(d, insignia, color)
    fuerte, suave = COLORES[color]

    # panel blanco
    px1, py1, px2, py2 = 56 * S, 130 * S, (ANCHO - 56) * S, (ALTO - 74) * S
    sombra = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle([px1, py1 + 10 * S, px2, py2 + 10 * S], radius=28 * S, fill=(0, 0, 0, 70))
    img.paste(sombra, (0, 0), sombra)
    d.rounded_rectangle([px1, py1, px2, py2], radius=28 * S, fill=fuerte)
    d.rounded_rectangle([px1 + 10 * S, py1, px2, py2], radius=28 * S, fill=BLANCO)
    d.rectangle([px1 + 10 * S, py1 + 28 * S, px1 + 40 * S, py2 - 28 * S], fill=BLANCO)

    x, y, ancho_util = px1 + 48 * S, py1 + 36 * S, px2 - px1 - 96 * S
    d.text((x, y), etiqueta.upper(), font=fuente("bold", 16), fill=fuerte)
    y += 30 * S
    for linea in _envolver(d, titulo, fuente("bold", 46), ancho_util, 2):
        d.text((x, y), linea, font=fuente("bold", 46), fill=TEXTO)
        y += 58 * S
    y += 16 * S

    # chips
    cx = x
    fchip = fuente("semi", 19)
    for texto, c in chips:
        cf, cs = COLORES[c]
        w = d.textlength(texto, font=fchip)
        if cx + w + 36 * S > x + ancho_util:
            cx, y = x, y + 50 * S
        d.rounded_rectangle([cx, y, cx + w + 36 * S, y + 40 * S], radius=20 * S, fill=cs)
        d.text((cx + 18 * S, y + 7 * S), texto, font=fchip, fill=cf)
        cx += w + 48 * S
    if chips:
        y += 62 * S

    # filas de detalle
    if filas:
        d.line([x, y, x + ancho_util, y], fill=GRIS_CLARO, width=2 * S)
        y += 20 * S
    fnom, fval = fuente("semi", 19), fuente("normal", 22)
    col_val = x + 200 * S
    for nombre, valor in filas:
        if y > py2 - 50 * S:
            break
        d.text((x, y + 2 * S), nombre, font=fnom, fill=GRIS)
        lineas = _envolver(d, str(valor), fval, ancho_util - 200 * S, 2)
        for linea in lineas:
            d.text((col_val, y), linea, font=fval, fill=TEXTO)
            y += 32 * S
        y += 10 * S

    if pie:
        d.text((56 * S, (ALTO - 50) * S), pie, font=fuente("normal", 18), fill=AZUL_SUAVE)
    sitio = "sistemamaestro.mineducacion.gov.co"
    fs = fuente("normal", 18)
    d.text(((ANCHO - 56) * S - d.textlength(sitio, font=fs), (ALTO - 50) * S), sitio, font=fs, fill=AZUL_SUAVE)

    img = img.resize((ANCHO, ALTO), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
