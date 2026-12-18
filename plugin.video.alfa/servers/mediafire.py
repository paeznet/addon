# -*- coding: utf-8 -*-


import base64
from core import httptools
from core import scrapertools
from platformcode import logger


# MediaFire cambio el boton de descarga. Ahora es:
#   <a class="input popsok" aria-label="Download file"
#      href="http://downloadNNN.mediafire.com/<token>/<id>/<fichero.ext>" id="downloadButton">
# Los dos patrones viejos (DownloadButtonAd-startDownload y data-scrambled-url) ya no
# aparecen en la ficha, asi que get_video_url devolvia cero enlaces y Alfa daba error.
# Medido el 2026-12-09.
_EXT_NO_VIDEO = ('.rar', '.zip', '.7z', '.r00', '.r01', '.iso', '.img', '.exe', '.apk')

_ficha = {'url': None, 'data': ''}


def _descarga(page_url):
    global data
    
    if _ficha['url'] != page_url:
        data = httptools.downloadpage(page_url).data or ''
        _ficha.update(url=page_url, data=data)
    else:
        data = _ficha['data']
    
    return data


def _enlace(data):
    """Enlace directo de descarga, en cualquiera de las formas que ha usado MediaFire."""
    enlace = scrapertools.find_single_match(data, r'id="downloadButton"[^>]*href="([^"]+)"')
    if not enlace:
        enlace = scrapertools.find_single_match(data, r'href="([^"]+)"[^>]*id="downloadButton"')
    if not enlace:
        enlace = scrapertools.find_single_match(data, r'aria-label="Download file"[^>]*href="([^"]+)"')
    if not enlace:
        # Forma antigua: el enlace va en base64 dentro de data-scrambled-url
        apuntado = scrapertools.find_single_match(data, r'data-scrambled-url="([^"]+)"')
        if apuntado:
            try:
                enlace = base64.b64decode(apuntado + '=' * (-len(apuntado) % 4)).decode('utf-8')
            except Exception as e:
                logger.error("MediaFire: data-scrambled-url ilegible: %s" % str(e))
                enlace = ''
    return enlace


def _extension(enlace):
    nombre = enlace.split('?')[0].rstrip('/').rsplit('/', 1)[-1]
    if '.' not in nombre:
        return ''
    return '.' + nombre.rsplit('.', 1)[-1].lower()


def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)
    
    data = _descarga(page_url)
    
    if "Invalid or Deleted File" in data or "Well, looks like we" in data:
        return False, "[MediaFire] El archivo no existe o ha sido borrado"
    if "File Removed for Violation" in data:
        return False, "[MediaFire] Archivo eliminado por infracción"
    
    enlace = _enlace(data)
    if not enlace:
        return False, "[MediaFire] No se ha encontrado el enlace de descarga"
    
    extension = _extension(enlace)
    if extension in _EXT_NO_VIDEO:
        # Decirselo a Alfa es lo que separa "no se puede reproducir" de un error sin motivo
        return False, "[MediaFire] El archivo es %s (comprimido): no se puede reproducir" % extension
    
    return True, ""


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)
    video_urls = []
    
    data = _descarga(page_url)
    enlace = _enlace(data)
    if not enlace:
        return video_urls
    
    extension = _extension(enlace)
    if extension in _EXT_NO_VIDEO:
        logger.info("MediaFire: %s esta en %s, no es un video" % (enlace, extension))
        return video_urls
    
    video_urls.append([extension + " [mediafire]", enlace])
    
    for video_url in video_urls:
        logger.info("%s - %s" % (video_url[0], video_url[1]))
    return video_urls
