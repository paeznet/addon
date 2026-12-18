# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector AsiaStream (streamasia.live) para Alfa
# --------------------------------------------------------
#
# Medido el 2026-12-15 con https://streamasia.live/e/vid_25079eb1
#
# La ficha /e/<id> es solo un envoltorio con un iframe:
#
#   /player/?v=3.0.18&id=vid_...&src=%2Fapi%2Ftg-stream%3F...
#
# El parametro url-decodificado `src` es directamente el master HLS:
#
#   /api/tg-stream?bot=86&m3u8=<token>&vid=<id>&u=<usuario>&p=<token2>
#
# Ese master devuelve las variantes y la pista de audio como rutas relativas
# /api/tg-stream?bot=...; el host y la ruta las resuelve inputstream.adaptive.
# No pide cookies ni cabeceras (probado con User-Agent de Kodi; tambien el
# master, la variante y el segmento). El token se saca fresca de cada ficha.
# --------------------------------------------------------

import re
import sys

from core import httptools
from core import urlparse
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
        logger.error('[streamasia] fallo la ficha: %s' % e)
        data = ''
    return data


def _master(page_url):
    page = _descarga(page_url)
    if not page:
        return ''

    for enlace in re.findall(r'<iframe[^>]+src=["\']([^"\']+)', page, re.I):
        enlace = enlace.replace('&amp;', '&')
        iframe = urlparse.urljoin(page_url, enlace)
        try:
            query = urlparse.parse_qs(urlparse.urlparse(iframe).query)
        except Exception:
            query = {}
        src = (query.get('src') or [''])[0]
        if src and ('tg-stream' in src or '.m3u8' in src):
            return urlparse.urljoin(page_url, src)
        if '/api/tg-stream' in iframe or '.m3u8' in iframe:
            return iframe

    # Por si la ficha trae el stream fuera del iframe.
    match = re.search(r'["\']([^"\']*tg-stream[^"\']*)["\']', page, re.I)
    if match:
        return urlparse.urljoin(page_url, match.group(1).replace('&amp;', '&'))
    return ''


def _m3u8_url(url):
    """Garantiza que la url contenga '.m3u8'.

    El endpoint /api/tg-stream sirve el master sin extension. Kodi solo activa
    inputstream.adaptive cuando ve '.m3u8' en la url, asi que se anade un
    parametro inocuo que el servidor ignora (mismo truco que moviemaster.py).
    """
    if '.m3u8' in url.lower():
        return url
    return url + ('&' if '?' in url else '?') + 'x=.m3u8'


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)

    page_url = _limpia(page_url)
    if _master(page_url):
        return True, ""
    if codigo_http == 404:
        return False, "[streamasia] El fichero no existe o ha sido borrado"
    if codigo_http:
        return False, "[streamasia] El servidor respondio %s" % codigo_http
    return False, "[streamasia] No se ha podido leer el reproductor"


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)
    video_urls = []

    page_url = _limpia(page_url)
    master = _master(page_url)
    if not master:
        logger.error('[streamasia] no se ha encontrado el master HLS')
        return video_urls

    video_urls.append(["[AsiaStream]", _m3u8_url(master)])
    return video_urls
