# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector Seen (seen.st) para Alfa
# --------------------------------------------------------
#
# Medido el 2026-12-15 con https://seen.st/e/2QzN5uvJbtgO
#
# La ficha /e/<id> (y /v/<id>) solo tiene un reproductor propio. Del HTML se
# saca el JSON que ya trae la url m3u8 firmada:
#
#   <script type="application/json" id="pl-cfg">
#   {"id":"...","src":"https://cdn.seen.st/m/<id>/index.m3u8?e=...","subs":[],...}
#   </script>
#
# `src` es una lista de reproduccion HLS normal: el CDN no pide cookies ni
# cabeceras especiales (probado con User-Agent de Kodi, tambien los segmentos).
# El script vt.guard.js es solo disuasion (ratico, devtools); no bloquea.
# La firma de la url caduca, asi que la ficha se pide fresca en cada repro.
# --------------------------------------------------------

import re
import sys

from core import httptools
from core import urlparse
from core.jsontools import json
from platformcode import logger

PY3 = False
if sys.version_info[0] >= 3: PY3 = True; unicode = str; unichr = chr; long = int

kwargs = {"set_tls": True, "set_tls_min": True, "retries_cloudflare": 1,
          "ignore_response_code": True, "cf_assistant": False, "timeout": 30}

# HTML de la ficha compartido entre test_video_exists y get_video_url.
data = ''
data_url = ''
codigo_http = 0
response = None


def _limpia(page_url):
    return page_url.split('|')[0]


def _descarga(page_url):
    global data, data_url, codigo_http, response

    if data and data_url == page_url:
        return data

    data = ''
    data_url = ''
    codigo_http = 0
    try:
        response = httptools.downloadpage(page_url, **kwargs)
        codigo_http = getattr(response, 'code', 0)
        page = response.data or ''
        if isinstance(page, bytes):
            page = page.decode('utf-8', 'replace')
        data = page
        data_url = page_url
    except Exception as e:
        logger.error('[seen] fallo la ficha: %s' % e)
        data = ''
    return data


def _config(page_url):
    page = _descarga(page_url)
    if not page:
        return {}

    match = re.search(r'<script[^>]*id=["\']pl-cfg["\'][^>]*>(.*?)</script>', page, re.S)
    if not match:
        return {}
    try:
        config = json.loads(match.group(1))
    except Exception as e:
        logger.error('[seen] pl-cfg no es JSON valido: %s' % e)
        return {}
    return config if isinstance(config, dict) else {}


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)

    page_url = _limpia(page_url)
    config = _config(page_url)

    if not config:
        if codigo_http == 404:
            return False, "[seen] El fichero no existe o ha sido borrado"
        if codigo_http:
            return False, "[seen] El servidor respondio %s" % codigo_http
        return False, "[seen] No se ha podido abrir el reproductor"
    if not config.get('src'):
        return False, "[seen] El video no esta disponible"
    return True, ""


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)
    video_urls = []

    page_url = _limpia(page_url)
    config = _config(page_url)
    if not config:
        return video_urls

    enlace = config.get('src', '') or ''
    if not enlace:
        logger.error('[seen] pl-cfg no trae src')
        return video_urls
    enlace = urlparse.urljoin(page_url, enlace)

    subtitulos = []
    for sub in config.get('subs') or []:
        if isinstance(sub, dict):
            src = sub.get('src') or sub.get('url') or ''
        else:
            src = sub if isinstance(sub, str) else ''
        if src:
            subtitulos.append(urlparse.urljoin(page_url, src))

    fila = ["[Seen]", enlace]
    if subtitulos:
        fila.extend([0, '\n'.join(subtitulos)])
    video_urls.append(fila)
    return video_urls
