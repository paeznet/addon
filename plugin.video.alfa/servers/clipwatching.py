# -*- coding: utf-8 -*-

import re
from core import httptools
from core import scrapertools
from lib import jsunpack
from platformcode import logger, config
from core import urlparse

kwargs = {'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 0, 'ignore_response_code': True,
          'timeout': 5, 'cf_assistant': False,
          # vimeos.net (el dominio nuevo de clipwatching) esta en proxy_channel_bloqued como
          # 'ProxyWeb:croxyproxy.com'. croxyproxy devuelve la ficha reescrita sin el reproductor.
          # En directo la ficha responde 200; se pide sin proxy ('reset' ademas borra el dominio
          # de la lista negra).
          'forced_proxy_opt': 'reset', 'proxy_retries': 0}

_data_url = ''


def _resolver_reto(page_url):
    """vimeos.net sirve un HTML con un formulario (op=embed + pg_challenge) que hay que
    POSTear para obtener la ficha real. Devuelve True si se ha resuelto el reto."""
    global data, response

    campos = dict(re.findall(r'name="([^"]+)"\s+value="([^"]*)"', data))
    if 'pg_challenge' not in campos:
        return False

    host = httptools.obtain_domain(page_url, scheme=True)
    response = httptools.downloadpage(page_url, post=campos, referer=page_url,
                                      headers={'Origin': host}, **kwargs)
    data = response.data if isinstance(response.data, str) else ''
    return True


def _descargar_ficha(page_url):
    global data, response, _data_url

    response = httptools.downloadpage(page_url, **kwargs)
    data = response.data if isinstance(response.data, str) else ''
    _data_url = page_url
    if 'pg_challenge' in data:
        _resolver_reto(page_url)
    return data


def _buscar_url(data):
    if not data:
        return ''

    # vimeos.net: VIDEOAPP pasa a la ficha "VIDAPI_CF_STREAM_RESPONSE" y el embed directo
    # usa "xvsPlayback = XVSPlaybackGuard.create({...})".
    url = scrapertools.find_single_match(data, r'"stream_urls"\s*:\s*\[\s*"([^"]+)"')
    if not url:
        url = scrapertools.find_single_match(
            data, r'xvsPlayback\s*=\s*XVSPlaybackGuard\.create\(\s*\{.*?"url"\s*:\s*"([^"]+)"')
    if not url:
        url = scrapertools.find_single_match(data, r'"file"\s*:\s*"(https?://[^"]+)"')
    if not url:
        url = scrapertools.find_single_match(data, r'file:".*?(http[^"]+)"')
    return url


def _buscar_credencial(data):
    """vimeos.net exige la cabecera X-XVS-Playback con el credential del grant para
    servir el m3u8 y los segmentos (si no, responde 403 Forbidden)."""
    if not data:
        return ''

    cred = scrapertools.find_single_match(
        data, r'xvsPlayback\s*=\s*XVSPlaybackGuard\.create\(\s*\{[^}]*?"credential"\s*:\s*"([0-9a-f]{64})"')
    if not cred:
        cred = scrapertools.find_single_match(
            data, r'"pgRuntimeGrant"\s*:\s*\{[^}]*?"credential"\s*:\s*"([0-9a-f]{64})"')
    if not cred:
        cred = scrapertools.find_single_match(data, r'"credential"\s*:\s*"([0-9a-f]{64})"')
    return cred


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)

    global data, response

    _descargar_ficha(page_url)
    if "File Not Found" in data or "File was deleted" in data:
        return False, config.get_localized_string(70292) % "ClipWatching"
    if "Video is processing now." in data:
        return False, "Intentelo más tarde: Video procesándose"
    if "Video authorization unavailable" in data:
        return False, "Video no disponible"
    return True, ""


def get_video_url(page_url, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)

    video_urls = []
    global data, response, _data_url

    if _data_url != page_url or not data:
        _descargar_ficha(page_url)
    elif 'pg_challenge' in data:
        _resolver_reto(page_url)

    host = httptools.obtain_domain(page_url, scheme=True)

    unpacked = ''
    m3u = _buscar_url(data)
    if not m3u:
        try:
            packed = scrapertools.find_single_match(data, r"text/javascript'>(eval.*?)\s*</script>")
            unpacked = jsunpack.unpack(packed)
        except Exception:
            unpacked = scrapertools.find_single_match(data, "window.hola_player.*")
        m3u = _buscar_url(unpacked)

    if m3u:
        cred = _buscar_credencial(data) or _buscar_credencial(unpacked)
        headers = httptools.default_headers.copy()
        if cred:
            headers['X-XVS-Playback'] = cred
        headers = "|{0}&Referer={1}/&Origin={1}".format(urlparse.urlencode(headers), host)

        m3u = m3u + headers

        subtitles = ''
        vttreg = re.compile(r'(\[[^\]]+\])(https.*?\.vtt)')
        for sub in vttreg.findall((data or '') + '\n' + (unpacked or '')):
            subtitles += sub[1] + "\n"

        video_urls.append(["[clipwatching] .m3u8", m3u, 0, subtitles])

    return video_urls
