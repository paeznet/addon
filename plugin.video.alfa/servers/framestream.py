# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector FrameStream (framestream.cv / frame.st)
# --------------------------------------------------------
#
# Flujo comprobado el 2026-12-20 con https://framestream.cv/e/whm27:
#
#   GET  /hls/<slug>   (X-Stream-Token, X-Security-Token, X-Internal-Player,
#                       X-Verified-Human-Token)
#        -> JSON cifrado; dentro `_rs` (clave de segmentos) y `master_url`.
#   GET  master_url    -> JSON cifrado; dentro el m3u8.
#   GET  variante      -> JSON cifrado; dentro el m3u8 de la variante.
#   segmentos/#EXT-X-MAP = PNG con bloque ENC1 (AES-256-CBC con `_rs`).
#
# El proof of work de /api/verify-human es un SHA-256 con dos ceros delante
# (`streaming_embed_pow_salt`), se resuelve en milisegundos y el token se
# guarda en addon_data. Las listas y los segmentos se sirven a Kodi a traves
# del proxy local de lib/framestream.py, que los descifra al vuelo.
#
# El .json lleva force_inputstream adaptive: la URL final es un .m3u8 local
# (127.0.0.1) con segmentos remotos descifrados por el proxy.
# --------------------------------------------------------

from core import urlparse
from platformcode import logger
from lib import framestream as fs

video_urls = []
data = {}
data_url = ''
base_url = ''
slug_actual = ''


def _limpia(page_url):
    """Quita el sufijo |cabeceras=... que Alfa puede pegar al enlace."""
    return (page_url or '').split('|', 1)[0]


def _carga(page_url):
    """(Re)llena data/base_url con /hls/<slug>. Devuelve el codigo HTTP."""
    global data, data_url, base_url, slug_actual

    page_url = _limpia(page_url)
    codigo, datos, base, slug = fs.obtener_datos(page_url)
    base_url = base
    slug_actual = slug
    if codigo == 200 and datos:
        data = datos
        data_url = page_url
    else:
        data = {}
        data_url = ''
    return codigo


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)

    codigo = _carga(page_url)

    if codigo == 404:
        return False, "[FrameStream] El fichero no existe o ha sido borrado"
    if codigo == 403:
        return False, "[FrameStream] El servidor ha rechazado la verificacion; vuelve a intentarlo"
    if codigo != 200 or not data:
        return False, "[FrameStream] El servidor respondio %s" % codigo

    if not data.get('master_url'):
        # Puede estar en cola/procesandose. El video existe, pero todavia no
        # hay lista que reproducir.
        if data.get('task') and data.get('task') not in ('completed', 'failed'):
            return False, "[FrameStream] El video se esta preparando; reintenta en un minuto"
        return False, "[FrameStream] El video no tiene lista de reproduccion"

    return True, ""


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("url=" + page_url)

    global data, data_url, base_url, slug_actual

    video_urls = []
    url_limpia = _limpia(page_url)

    # Si no paso por test_video_exists (o data es de otro enlace), se pide.
    if not data or data_url != url_limpia:
        _carga(url_limpia)

    if not data:
        return video_urls

    key_hex = data.get('_rs') or ''
    master_url = data.get('master_url') or ''
    if not key_hex or not master_url:
        logger.error('[framestream] faltan _rs o master_url en la ficha')
        return video_urls

    url_master = urlparse.urljoin(base_url or url_limpia, master_url)
    master = fs.obtener_playlist(url_master, base_url, slug_actual)
    if not master:
        logger.error('[framestream] no se pudo descifrar el master')
        return video_urls

    variantes = fs.variantes_master(master, url_master)

    # Si el master ya es una lista de medios (no trae variantes), se sirve
    # esa misma URL a traves del proxy.
    if not variantes:
        variantes = [{'url': url_master, 'resolucion': '', 'ancho': 0,
                      'alto': 0, 'banda': 0}]

    vistas = set()
    for variante in variantes:
        url_variante = variante.get('url')
        if not url_variante or url_variante in vistas:
            continue
        vistas.add(url_variante)

        local = fs.url_local_variante(url_variante, key_hex, base_url, slug_actual)
        if not local:
            logger.error('[framestream] no se pudo arrancar el proxy local')
            break

        etiqueta = fs.etiqueta_variante(variante)
        video_urls.append(["[FrameStream] %s" % etiqueta, local])

    return video_urls
