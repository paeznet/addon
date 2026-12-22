# -*- coding: utf-8 -*-

import re
from core import httptools
from core import scrapertools
from lib import jsunpack
from platformcode import logger, config
from core import urlparse

kwargs = {'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 0, 'ignore_response_code': True,
          'timeout': 10, 'cf_assistant': False,
          # vimeos.net (el dominio nuevo de clipwatching) puede estar en la lista de
          # proxy web; croxyproxy devuelve la ficha reescrita sin reproductor. Se pide
          # sin proxy.
          'forced_proxy_opt': 'reset', 'proxy_retries': 0}

data = ''
response = None
_page_url = ''


def _host_y_referer(page_url):
    """Devuelve el host del embed y el Referer que espera el reto de vimeos.

    Cuando el embed viene de videoapp lleva ?cf=<token>; el token indica en "ao"
    el origen permitido (videoapp.zip) y el desafio solo se supera si el GET llega
    con ese Referer. Sin ?cf= basta el propio dominio.
    """
    host = httptools.obtain_domain(page_url, scheme=True)
    referer = host + '/' if host else ''

    m = re.search(r'[?&]cf=([^&]+)', page_url)
    if m:
        try:
            import base64
            import json
            partes = m.group(1).split('.')
            if len(partes) > 1:
                payload = partes[1] + '=' * (-len(partes[1]) % 4)
                datos = json.loads(base64.urlsafe_b64decode(payload).decode('utf-8'))
                if datos.get('ao'):
                    referer = datos['ao'][0]
        except Exception:
            pass

    return host, referer


def _cargar(page_url):
    """Descarga la ficha resolviendo el formulario oculto que sirve vimeos."""
    global data, response, _page_url

    host, referer = _host_y_referer(page_url)
    response = httptools.downloadpage(page_url, headers={'Referer': referer}, **kwargs)
    html = response.data if isinstance(response.data, str) else ''

    if 'pg_challenge' in html:
        campos = dict(re.findall(r'<input[^>]+name=["\']([^"\']+)["\'][^>]*value=["\']([^"\']*)["\']', html))
        if campos:
            response = httptools.downloadpage(page_url, post=campos,
                                              headers={'Origin': host, 'Referer': page_url}, **kwargs)
            html = response.data if isinstance(response.data, str) else ''

    data = html
    _page_url = page_url
    return data


def _extraer_fuente(html):
    """Devuelve (m3u8, credencial) tanto del reproductor directo como del de videoapp."""
    m3u = ''
    credential = ''

    m = re.search(r'xvsPlayback\s*=\s*XVSPlaybackGuard\.create\((\{.*?\})\);', html, re.S)
    if m:
        bloque = m.group(1)
        m3u = scrapertools.find_single_match(bloque, r'"url"\s*:\s*"([^"]+)"')
        credential = scrapertools.find_single_match(bloque, r'"credential"\s*:\s*"([^"]+)"')

    if not m3u:
        m3u = scrapertools.find_single_match(html, r'"stream_urls"\s*:\s*\[\s*"([^"]+)"')

    if not credential:
        credential = scrapertools.find_single_match(
            html, r'"pgRuntimeGrant"\s*:\s*\{[^}]*"credential"\s*:\s*"([^"]+)"')

    return m3u.replace('\\/', '/'), credential


def _subtitulos(html, unpacked=''):
    subs = set()
    for sub in re.findall(r'"url"\s*:\s*"(https?://[^"]+\.vtt[^"]*)"', html):
        subs.add(sub)
    if unpacked:
        for _, sub in re.findall(r'(\[[^\]]+\])(https.*?\.vtt)', unpacked):
            subs.add(sub)
    return ''.join('%s\n' % sub for sub in sorted(subs))


def _url_con_cabeceras(m3u, host, credential=''):
    headers = httptools.default_headers.copy()
    headers.update({'Referer': host + '/', 'Origin': host})
    if credential:
        headers['X-XVS-Playback'] = credential
    return '%s|%s' % (m3u, urlparse.urlencode(headers))


def test_video_exists(page_url):
    logger.error("(page_url='%s')" % page_url)

    _cargar(page_url)

    if not data:
        return False, config.get_localized_string(70292) % "ClipWatching"
    if "File Not Found" in data or "File was deleted" in data:
        return False, config.get_localized_string(70292) % "ClipWatching"
    if "Video is processing now." in data:
        return False, "Intentelo más tarde: Video procesándose"
    return True, ""


def get_video_url(page_url, user="", password="", video_password=""):
    logger.error("(page_url='%s')" % page_url)
    global data, response

    if _page_url != page_url or not data:
        _cargar(page_url)

    video_urls = []
    host = httptools.obtain_domain(page_url, scheme=True)
    html = data or ''

    m3u, credential = _extraer_fuente(html)
    if m3u:
        video_urls.append(["[clipwatching] .m3u8", _url_con_cabeceras(m3u, host, credential), 0,
                           _subtitulos(html)])

    if not video_urls:
        # Respaldo para las fichas clasicas de clipwatching/highstream/lamovie.
        try:
            packed = scrapertools.find_single_match(html, r"text/javascript'>(eval.*?)\s*</script>")
            unpacked = jsunpack.unpack(packed)
        except Exception:
            unpacked = scrapertools.find_single_match(html, "window.hola_player.*")

        m3u = scrapertools.find_single_match(unpacked or '', 'file:".*?(http[^"]+)"')
        if m3u:
            video_urls.append(["[clipwatching] .m3u8", _url_con_cabeceras(m3u, host), 0,
                               _subtitulos(html, unpacked or '')])

    return video_urls
