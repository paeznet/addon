# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector flyfile (flyfile.app) para Alfa
# --------------------------------------------------------
#
# Medido el 2026-12-15 con https://flyfile.app/embed/aOd9vMyMksQm0LN
#
# La ficha /embed/<id> es una SPA, pero su propio JavaScript usa una API
# publica que no pasa por Turnstile (el Turnstile solo protege anuncios):
#
#   GET  https://api.flyfile.app/api/public/file/<id>
#          cabeceras: X-FlyFile-View: embed
#                     X-Embed-Referrer: <url de la ficha>
#                     x-flyfile-host: <host de la ficha>
#        -> ficha del video (id interno, mimeType, videoAsset.qualities)
#
#   GET  https://api.flyfile.app/api/streaming/assign/<id>
#          cabeceras: las de arriba + X-Adblock-Detected: 0
#        -> {"url": "https://streaming-es-1.flyfile.app", "token": "..."}
#
#   master = <url>/hls/<token>/master.m3u8
#   y si el fichero no tiene calidades HLS listas: <url>/raw/<token>
#
# El master, las variantes y los segmentos responden 200 sin cabeceras
# especiales (probado con User-Agent de Kodi). El .json lleva
# force_inputstream: adaptive para que Kodi use inputstream.adaptive.
# --------------------------------------------------------

import re
import sys

from core import httptools
from core import urlparse
from core.jsontools import json
from platformcode import logger

PY3 = False
if sys.version_info[0] >= 3: PY3 = True; unicode = str; unichr = chr; long = int

API = "https://api.flyfile.app/api"

kwargs = {"set_tls": True, "set_tls_min": True, "retries_cloudflare": 1,
          "ignore_response_code": True, "cf_assistant": False, "timeout": 30}

# Ficha de /public/file compartida entre test_video_exists y get_video_url.
data = {}
data_id = ''
response = None


def _limpia(page_url):
    """Quita el sufijo |cabeceras=... que Alfa puede pegar a la url."""
    return page_url.split('|')[0]


def _id_video(page_url):
    match = re.search(r'/(?:embed|e|v)/([A-Za-z0-9_-]+)', page_url)
    return match.group(1) if match else ''


def _host(page_url):
    try:
        return urlparse.urlparse(page_url).netloc.split(':')[0]
    except Exception:
        return ''


def _cabeceras(page_url):
    host = _host(page_url)
    return {'Accept': 'application/json, text/plain, */*',
            'Referer': page_url,
            'Origin': ('https://%s' % host) if host else 'https://flyfile.app',
            'X-FlyFile-View': 'embed',
            'X-Embed-Referrer': page_url,
            'x-flyfile-host': host or 'flyfile.app'}


def _peticion(url, page_url, extra=None):
    """GET a la API. Devuelve (codigo, dict); nunca lanza."""
    global response
    cabeceras = _cabeceras(page_url)
    if extra:
        cabeceras.update(extra)

    try:
        response = httptools.downloadpage(url, headers=cabeceras, **kwargs)
        codigo = getattr(response, 'code', 0)
    except Exception as e:
        logger.error('[flyfile] fallo la peticion %s: %s' % (url, e))
        return 0, {}

    salida = getattr(response, 'json', None)
    if not isinstance(salida, dict):
        salida = {}
        crudo = getattr(response, 'data', '') or ''
        if isinstance(crudo, bytes):
            crudo = crudo.decode('utf-8', 'replace')
        try:
            salida = json.loads(crudo) if crudo else {}
        except Exception:
            salida = {}
    if not isinstance(salida, dict):
        salida = {}
    return codigo, salida


def _ficha(page_url):
    """Descarga /public/file/<id> y lo guarda para la llamada a get_video_url."""
    global data, data_id

    id_video = _id_video(page_url)
    if id_video and data_id == id_video and data:
        return data

    data = {}
    data_id = ''
    if not id_video:
        return data

    codigo, ficha = _peticion('%s/public/file/%s' % (API, id_video), page_url)
    if codigo == 200 and ficha:
        data = ficha
        data_id = id_video
    return data


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)
    global data, data_id

    page_url = _limpia(page_url)
    id_video = _id_video(page_url)
    if not id_video:
        return False, "[flyfile] El enlace no es correcto"

    codigo, ficha = _peticion('%s/public/file/%s' % (API, id_video), page_url)

    if codigo == 404:
        return False, "[flyfile] El fichero no existe o ha sido borrado"
    if codigo == 403:
        mensaje = str(ficha.get('message', '')).upper()
        if mensaje == 'VPN_BLOCKED':
            return False, "[flyfile] El video no esta disponible con VPN o proxy"
        if mensaje == 'ADBLOCK_BLOCKED':
            return False, "[flyfile] El servidor exige desactivar el AdBlock"
        if mensaje == 'DIRECT_ACCESS_BLOCKED':
            return False, "[flyfile] El servidor no permite el acceso directo"
        return False, "[flyfile] Acceso denegado (%s)" % (mensaje or '403')
    if codigo != 200 or not ficha:
        return False, "[flyfile] El servidor respondio %s" % codigo

    data = ficha
    data_id = id_video
    return True, ""


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("url=" + page_url)
    video_urls = []

    page_url = _limpia(page_url)
    id_video = _id_video(page_url)
    if not id_video:
        return video_urls

    ficha = _ficha(page_url)

    # El reproductor usa HLS si hay alguna calidad READY; si no, y el fichero
    # es un video, usa la ruta /raw/<token>. Si la ficha no llego, se intenta
    # HLS, que es el caso normal.
    cualidades = []
    video_asset = ficha.get('videoAsset') if isinstance(ficha, dict) else None
    if isinstance(video_asset, dict):
        cualidades = video_asset.get('qualities') or []
    if isinstance(cualidades, str):
        try:
            cualidades = json.loads(cualidades)
        except Exception:
            cualidades = []
    if not isinstance(cualidades, list):
        cualidades = []

    listo_hls = any(isinstance(c, dict) and str(c.get('status', '')).upper() == 'READY'
                    for c in cualidades)
    mime = str(ficha.get('mimeType', '') or '') if isinstance(ficha, dict) else ''

    if listo_hls:
        ruta = 'hls'
    elif mime.lower().startswith('video/'):
        ruta = 'raw'
    elif cualidades:
        logger.error('[flyfile] el fichero no tiene ninguna calidad lista')
        return video_urls
    else:
        ruta = 'hls'

    codigo, asignacion = _peticion('%s/streaming/assign/%s' % (API, id_video), page_url,
                                   {'X-Adblock-Detected': '0'})
    if codigo != 200:
        logger.error('[flyfile] streaming/assign respondio %s' % codigo)
        return video_urls

    base = asignacion.get('url', '') or ''
    token = asignacion.get('token', '') or ''
    if not base or not token:
        logger.error('[flyfile] streaming/assign no devolvio url/token')
        return video_urls

    base = base.rstrip('/')
    if ruta == 'hls':
        enlace = '%s/hls/%s/master.m3u8' % (base, token)
    else:
        enlace = '%s/raw/%s' % (base, token)

    video_urls.append(["[FlyFile]", enlace])
    return video_urls
