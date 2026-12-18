# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector streamcash By Alfa development Group
#
# StreamCash (https://streamcash.to) es un alojamiento de video con
# reproductor propio (artplayer + hls.js) y codigo de insercion del tipo
#     https://streamcash.to/embed/<id>
#
# El HTML del embed NO lleva la url del video a la vista: el servidor deja
# un JSON en base64 dentro de window.__PCr y de ahi sale el manifiesto HLS.
#
# Medido el 2026-12-11 con https://streamcash.to/embed/xHDOBMbbpB:
#   - el embed responde 200 y trae window.__PCr
#   - al decodificarlo: {"vid": "...", "src": "https://cdn.streamcash.to/videos/<id>/index.m3u8", ...}
#   - el .m3u8 es un VOD normal: segmentos .ts de 6 s, sin #EXT-X-KEY ni token
#   - el CDN responde 200 con el User-Agent de Kodi y sin Referer, asi que no
#     hace falta sufijo de cabeceras ni copia local del manifiesto
#   - si el video no existe, /embed/<id> devuelve 404 con "Video not available"
#   - /e/<id>, /v/<id> y /d/<id> dan 404: el unico formato valido es /embed/<id>
#
# En DevTools se ven POST a /vl/pp/<id> (204, contador de popups), /vl/sync/<id>
# (huella del navegador) y /vl/ws/<id> (estadisticas de visionado). Ninguno
# devuelve el video: el src ya viene en window.__PCr desde el primer HTML, y el
# CDN sirve el .m3u8 y los .ts sin cookies ni Referer. No hay que replicarlos.
# --------------------------------------------------------

import base64
import json

from core import httptools
from core import scrapertools
from core import urlparse as alfa_urlparse
from platformcode import logger

host = "https://streamcash.to"

# retries_cloudflare a 0: el embed va tras Cloudflare y no interesa que el
# solucionador se quede reintentando (mismo criterio que en vixsrc)
kwargs = {'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 0,
          'ignore_response_code': True, 'cf_assistant': False}

# Ultimo HTML descargado: test_video_exists y get_video_url se llaman seguidos
# con la misma url y asi no se pide dos veces la pagina.
_cache = {'url': '', 'data': ''}


def _texto(page_url):
    """Descarga el embed y devuelve el HTML como texto.

    La url puede llegar con sufijo |User-Agent=..&Referer=.. (se descarta,
    el host no lo necesita).
    """
    global _cache, response
    url = page_url.split('|')[0]

    if url and _cache['url'] == url and _cache['data']:
        return _cache['data']
    response = httptools.downloadpage(url, **kwargs)
    datos = response.data

    if isinstance(datos, bytes):
        datos = datos.decode('utf-8', 'replace')

    _cache = {'url': url, 'data': datos or ''}
    return _cache['data']


def _config(data):
    """Devuelve el JSON que el reproductor deja en window.__PCr (base64)."""
    crudo = scrapertools.find_single_match(data, r"window\.__PCr\s*=\s*'([^']+)'")

    if not crudo:
        return {}

    try:
        crudo += '=' * (-len(crudo) % 4)
        decodificado = base64.b64decode(crudo)

        if not isinstance(decodificado, str):
            decodificado = decodificado.decode('utf-8', 'replace')

        return json.loads(decodificado)
    except Exception:
        logger.error("streamcash: no se pudo decodificar window.__PCr")
        return {}


def _subtitulos(subs):
    """Los subtitulos del reproductor llegan como [{'src': ..., 'label': ...}]."""
    if not isinstance(subs, list):
        return ''

    return '\n'.join([sub['src'] for sub in subs if isinstance(sub, dict) and sub.get('src')])


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)
    data = _texto(page_url)

    if not data or "Video not available" in data:
        return False, "[streamcash] El video no existe o ha sido borrado"

    if not _config(data):
        return False, "[streamcash] No se ha podido leer el reproductor"

    return True, ""


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)
    video_urls = []
    data = _texto(page_url)

    cfg = _config(data)
    src = cfg.get('src') or ''

    if not src:
        # Respaldo por si algun dia dejan la url suelta en el HTML
        src = scrapertools.find_single_match(data, r"(https?://[^\"'<>\s]+?\.m3u8[^\"'<>\s]*)")

    if src:
        # El reproductor puede dar la ruta relativa; se hace absoluta contra el host
        if not src.startswith('http'):
            src = alfa_urlparse.build_url(host, u'{}'.format(src))

        video_urls.append(["[streamcash]", src, 0, _subtitulos(cfg.get('subs'))])
    else:
        logger.error("streamcash: no se ha encontrado la url del video")

    return video_urls
