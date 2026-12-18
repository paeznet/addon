# -*- coding: utf-8 -*-
# -*- Server F4 -*-
# -*- Created for Alfa-addon -*-
# -*- By the Alfa Develop Group -*-
# --------------------------------------------------------
# 2026-12-10: servidor "F4" de pubjav. Es el reproductor **F4S** (Video.js), no un conector mas:
# la cadena medida es
#
#   GET  https://f4scdn.com/e/<id>                    -> HTML con `data-video-id` y `data-api`
#   GET  <data-api>?ab=0                              -> JSON {url:/v/<token>, src, type, expires_in}
#   GET  <src>  con `Origin: https://f4scdn.com`      -> master HLS (#EXTM3U)
#
# Detalles que costaban el 403:
#   - sin `?ab=0` la API contesta 403 {"error":"Please disable your ad blocker..."} (no es que
#     haya que ejecutar nada: basta el parametro);
#   - el CDN (`<algo>.f4splay.vip`) da 403 si NO se manda `Origin: https://f4scdn.com`; con
#     `Referer` a secas, 403 tambien. Solo `Origin` (se aceptan f4scdn.com y f4stream.com);
#   - el master se sirve como `/playlist.txt`, pero `/playlist.m3u8` responde igual y con el mime
#     bueno, asi que se devuelve esa para que Alfa encienda inputstream.adaptive (y ese es el
#     sufijo `|Origin=...` que lee `platformtools.play_video`);
#   - el token de `/v/` dura 300 s, pero el `src` lleva su propia caducidad (medida: 2 h) y es el
#     que se usa. Si caduca a mitad, F4S pide otro token; aqui habria que volver a entrar.
#
# El servidor se llama "F4" en el canal. El `id` es `f4` a proposito: Alfa hace
# `server.lower()` e importa `servers.f4`, asi que un id `f4scdn` no valdria.

import sys

from core import httptools
from core import jsontools
from core import scrapertools
from core import urlparse
from platformcode import logger

PY3 = False
if sys.version_info[0] >= 3: PY3 = True; unicode = str; unichr = chr; long = int

kwargs = {'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 5, 'ignore_response_code': True,
          'timeout': 10, 'cf_assistant': False}

ORIGIN = 'https://f4scdn.com'

response = None


def _texto(datos):
    if isinstance(datos, bytes):
        return datos.decode('utf-8', 'replace')
    return datos or ''


def _api_url(page_url, data):
    """La API del embed: `data-api` (o el id, por si el embed cambia)."""
    api = scrapertools.find_single_match(data, r'data-api="([^"]+)"')
    if not api:
        video_id = scrapertools.find_single_match(data, r'data-video-id="([^"]+)"')
        if video_id:
            api = '/api/play/%s' % video_id
    return urlparse.urljoin(page_url, api) if api else ''


def _datos_api(api_url, page_url):
    sep = '&' if '?' in api_url else '?'
    respuesta = httptools.downloadpage('%s%sab=0' % (api_url, sep),
                                       headers={'Referer': page_url}, **kwargs)
    datos = getattr(respuesta, 'json', None)
    if not isinstance(datos, dict):
        datos = jsontools.load(_texto(respuesta.data))
    return datos if isinstance(datos, dict) else {}


def test_video_exists(page_url):
    global response

    logger.info("(page_url='%s')" % page_url)
    page_url = page_url.split('|')[0]
    response = httptools.downloadpage(page_url, headers={'Referer': page_url}, **kwargs)
    data = _texto(response.data)
    if response.code == 404:
        return False, "[F4] El fichero no existe o ha sido borrado"

    api_url = _api_url(page_url, data)
    if not api_url:
        return False, "[F4] No se ha encontrado el reproductor"

    datos = _datos_api(api_url, page_url)
    if datos.get('src'):
        return True, ""
    return False, "[F4] El vídeo no está disponible (%s)" % (datos.get('error') or 'sin enlace')


def _calidad(playlist):
    """Altura maxima del master (720p...), solo para la etiqueta."""
    respuesta = httptools.downloadpage(playlist, headers={'Origin': ORIGIN}, **kwargs)
    alturas = [int(h) for h in scrapertools.find_multiple_matches(_texto(respuesta.data),
                                                                  r'RESOLUTION=\d+x(\d+)')]
    return '%sp' % max(alturas) if alturas else ''


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)
    page_url = page_url.split('|')[0]

    respuesta = httptools.downloadpage(page_url, headers={'Referer': page_url}, **kwargs)
    api_url = _api_url(page_url, _texto(respuesta.data))
    if not api_url:
        return []

    datos = _datos_api(api_url, page_url)
    if datos.get('error'):
        logger.error('[F4] %s' % datos)
        return []

    src = datos.get('src', '')
    if not src:
        return []

    if datos.get('type') != 'hls':
        # Fichero original (mp4): se entrega tal cual, sin manifiesto.
        return [[" [F4]", src]]

    playlist = src
    if playlist.endswith('/playlist.txt'):
        playlist = playlist[:-len('playlist.txt')] + 'playlist.m3u8'

    calidad = _calidad(playlist)
    return [[calidad or ' [F4]', '%s|Origin=%s' % (playlist, ORIGIN)]]
