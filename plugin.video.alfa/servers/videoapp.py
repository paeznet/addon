# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector VideoApp By Alfa development Group
# --------------------------------------------------------

from core import httptools
from core import scrapertools
from platformcode import logger

kwargs = {'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 0, 'ignore_response_code': True,
          'timeout': 10, 'cf_assistant': False,
          'forced_proxy_opt': 'reset', 'proxy_retries': 0}

data = ''
response = None
embed_url = ''
_page_url = ''


def _cargar(page_url):
    global data, response, embed_url, _page_url

    response = httptools.downloadpage(page_url, **kwargs)
    data = response.data if isinstance(response.data, str) else ''
    _page_url = page_url
    embed_url = scrapertools.find_single_match(data, r'<iframe[^>]+src="([^"]+)"')
    return embed_url


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)

    if not _cargar(page_url):
        return False, "[videoapp] No se ha encontrado el reproductor"
    return True, ""


def get_video_url(page_url, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)

    global embed_url, _page_url

    if _page_url != page_url or not embed_url:
        _cargar(page_url)
    if not embed_url:
        return []
    if 'vimeos' not in embed_url:
        return []

    from servers import clipwatching

    ok, msg = clipwatching.test_video_exists(embed_url)
    if not ok:
        logger.error("[videoapp] %s" % msg)
        return []
    return clipwatching.get_video_url(embed_url)
