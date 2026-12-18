# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector Megaup By Alfa development Group
# --------------------------------------------------------

import sys
PY3 = False
if sys.version_info[0] >= 3: PY3 = True; unicode = str; unichr = chr; long = int


from core import httptools
from core import scrapertools
from platformcode import logger

data = ''
response = None


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)
    
    global data, response
    
    response = httptools.downloadpage(page_url, ignore_response_code=True, hide_infobox=True)
    data = response.data if isinstance(response.data, str) else ''
    
    msg_error = scrapertools.find_single_match(data, "<li class='no-side-margin'>([^<]+)</li>")
    
    if response.code == 404 or "no longer available!" in msg_error or "File not found" in data:
        return False, "[Megaup] El fichero no existe o ha sido borrado"
    elif msg_error:
        return False, "[Megaup] %s" % msg_error
    return True, ""

# https://megaup.net/3bb40e9c19442d749f4528b79a5a649e/Furia.Asesina.2024.1080P.Latino.mkv

def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("url=" + page_url)
    video_urls = []
    
    global data, response

    if not data:
        test_video_exists(page_url)
    
    # El boton de descarga de la ficha apunta a download.megaup.net
    url = scrapertools.find_single_match(
        data, r"""<a class=['"]btn btn--primary['"] href=['"]([^'"]+)['"]""")
    if not url:
        return video_urls

    # download.megaup.net devuelve una "Download Page" (tras el reto de Cloudflare) con el
    # enlace directo a megadl.boats; antes respondia con un 302 al fichero.
    response = httptools.downloadpage(url, referer=url, follow_redirects=False,
                                      ignore_response_code=True, hide_infobox=True, timeout=60)
    media_url = response.headers.get('location', '')
    if not media_url:
        html = response.data if isinstance(response.data, str) else ''
        media_url = scrapertools.find_single_match(html, r'<a href="(https?://[^"]+)"[^>]*>click here</a>')
        if not media_url:
            media_url = scrapertools.find_single_match(html, r'href="(https?://[^"]*download_token=[^"]+)"')

    if media_url:
        ext = scrapertools.find_single_match(media_url, r'(\.[A-Za-z0-9]{2,5})(?:\?|$)')
        if not ext:
            filename = scrapertools.find_single_match(data, r'<title>([^<]+) - MegaUp</title>')
            ext = scrapertools.find_single_match(filename, r'(\.[A-Za-z0-9]{2,5})$')
        video_urls.append(["%s [Megaup]" % ext, media_url])

    return video_urls
