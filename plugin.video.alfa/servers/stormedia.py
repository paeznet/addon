# -*- coding: utf-8 -*-
import re

from core import httptools
from core import scrapertools
from platformcode import logger
from bs4 import BeautifulSoup

kwargs = {"set_tls": True, "set_tls_min": True, "retries_cloudflare": 0,
          "ignore_response_code": True, "cf_assistant": False, "timeout": 10}

def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)
    
    global data, server,response
    
    response = httptools.downloadpage(page_url, **kwargs)
    data = response.data
    server = scrapertools.get_domain_from_url(page_url).split(".")[-2]
   
    if "<h2>WE ARE SORRY</h2>" in data or '<title>404 Not Found</title>' in data:
        return False, "[%s] El fichero no existe o ha sido borrado" %server
    return True, ""


def _sufijo(quality):
    """El reproductor omite el sufijo en 720p y usa _4k para 2160p."""
    if quality == "720p":
        return ""
    if quality == "2160p":
        return "_4k"
    return "_" + quality


def _url_reproductor(servidor, num, pal, vid, id, quality):
    # <video>: /whpvid/{ts|num}/{token|pal}/{carpeta}/{id}/{id}[_calidad].mp4
    return "https://%s.vstor.top/whpvid/%s/%s/%s/%s/%s%s.mp4" % (
        servidor, num, pal, vid, id, id, _sufijo(quality))


def _url_descarga(servidor, ts, token, vid, id, quality):
    # Botón Download: /whlvid/{ts}/{token}/{carpeta}/{id}/{id}_{calidad}.mp4/{id}_{calidad}.mp4
    sufijo = "" if quality == "720p" else "_" + quality
    return "https://%s.vstor.top/whlvid/%s/%s/%s/%s/%s%s.mp4/%s%s.mp4" % (
        servidor, ts, token, vid, id, id, sufijo, id, sufijo)


def get_video_url(page_url, video_password):
    logger.info("(page_url='%s')" % page_url)
    video_urls = []
    
    soup = BeautifulSoup(data, "html5lib", from_encoding="utf-8")
    # server = scrapertools.get_domain_from_url(page_url).split(".")[-2]
    
    # Descargas: <div data-c="md5;calidad;tamano;191;id;ts;token;servidor">
    # Llevan el id real del fichero, incluso cuando el reproductor usa otro id.
    for elem in soup.find_all('div', attrs={'data-c': True}):
        campos = elem['data-c'].split(";")
        if len(campos) < 8:
            continue
        quality = campos[1]
        id = campos[4]
        vid = int(int(id) / 1000) * 1000
        video_urls.append(["[%s] %s" % (server, quality),
                           _url_descarga(campos[7], campos[5], campos[6], vid, id, quality)])
    
    # Reproductor (si la página no trae la lista de descargas). Pornktube lo llama
    # "tip", pornky/tubxporn "player" y joysporn "dnmc", pero todos llevan
    # data-id, data-n (servidor) y data-q="calidad;md5;texto;tamano;ts;token,...".
    if not video_urls:
        player = soup.find('div', attrs={'data-q': True, 'data-n': True, 'data-id': True})
        if player:
            id = player['data-id']
            vid = int(int(id) / 1000) * 1000
            for elem in player['data-q'].split(","):
                elem = elem.split(";")
                if len(elem) < 2:
                    continue
                quality = elem[0]
                # Los dos últimos campos son la marca de tiempo (o num) y el token (o pal)
                video_urls.append(["[%s] %s" % (server, quality),
                                   _url_reproductor(player['data-n'], elem[-2], elem[-1], vid, id, quality)])
    
    video_urls.sort(key=lambda item: int(re.sub(r"\D", "", item[0])))
    return video_urls
