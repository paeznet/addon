# -*- coding: utf-8 -*-
# -*- Channel RepelisHD -*-
# -*- Created for Rebel-addon -*-
# -*- By the Rebel Developer -*-

import re
import json
import traceback
from datetime import datetime

from core import urlparse as alfa_urlparse

from platformcode import config, logger
from core.item import Item
from core import httptools, scrapertools, tmdb
from bs4 import BeautifulSoup
from channelselector import get_thumb

from lib import planbtools


IDIOMAS = {'Castellano': 'CAST', 'Latino': 'LAT', 'sub': 'VOSE'}
CUSTOM_FILTER = {'castellano': 'Castellano', 'latino': 'Latino', 'subtitulado': 'sub'}
list_language = list(IDIOMAS.values())
list_quality = []
list_servers = []

forced_proxy_opt = ''


canonical = {
             'channel': 'repelishd', 
             'host': config.get_setting("current_host", 'repelishd', default=''), 
             'host_alt': ["https://cinehdplus.you/", "https://cinehdplus.org/"], 
             'host_black_list': ["https://repelishd.cam/", "https://cinehdplus.cam/", "https://cinehdplus.gratis/", 
                                 "https://cinehdplus.surf/", "https://cinehdplus.ceo/", "https://cinehdplus.zone/", 
                                 "https://cinehdplus.net/"], 
             'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 1, 'forced_proxy_ifnot_assistant': forced_proxy_opt, 
             'CF': False, 'CF_test': False, 'alfa_s': True, 'host_alt_findb': [2, 11]
            }
host = canonical['host'] or canonical['host_alt'][0]

if host.rstrip('/') in [black.rstrip('/') for black in canonical['host_black_list']]:
    host = canonical['host_alt'][0]
    canonical['host'] = host


def mainlist(item):
    logger.info()
    itemlist = list()
    
    itemlist.append(Item(channel=item.channel, title="Peliculas", action="list_all", 
                         url=alfa_urlparse.build_url(host, 'film'), thumbnail=get_thumb("movies", auto=True), 
                         extra=item.extra))
    itemlist.append(Item(channel=item.channel, title="Series", action="list_all", 
                         url=alfa_urlparse.build_url(host, 'series'), thumbnail=get_thumb("tvshows", auto=True), 
                         extra=item.extra))
    itemlist.append(Item(channel=item.channel, title="Generos", action="section", url=host, 
                         thumbnail=get_thumb("genres", auto=True), extra=item.extra))
    itemlist.append(Item(channel=item.channel, title="Años", action="anno", url=host, 
                         thumbnail=get_thumb("year", auto=True)))
    itemlist.append(Item(channel=item.channel, title="Buscar", action="search", url=host, 
                         thumbnail=get_thumb("search", auto=True)))
    
    return itemlist


def create_soup(url, referer=None, post=None, unescape=False):
    logger.info()
    
    headers = {'Referer': referer} if referer else None
    data = httptools.downloadpage(url, headers=headers, post=post, canonical=canonical).data
    
    if unescape:
        data = scrapertools.unescape(data)
    
    soup = BeautifulSoup(data, "html5lib")
    
    return soup


def _texto(tag):
    if tag is None:
        return ''
    return tag.get_text().strip()


def _idiomas(elem):
    idiomas = list()
    traduccion = {'latino': 'LAT', 'castellano': 'CAST', 'subtitulado': 'VOSE', 'sub': 'VOSE'}
    
    for b in elem.find_all("b"):
        for clase in (b.get("class") or []):
            if not clase.startswith("vers-"):
                continue
            idioma = traduccion.get(clase[5:], '')
            if idioma and idioma not in idiomas:
                idiomas.append(idioma)
    
    return idiomas


def _siguiente_pagina(soup):
    bloque = soup.find("div", class_="carica")
    if not bloque:
        return ''
    enlace = bloque.find("a", href=True)
    if not enlace:
        return ''
    return alfa_urlparse.urljoin(host, enlace["href"])


def list_all(item):
    logger.info()
    itemlist = list()
    
    try:
        soup = create_soup(item.url, referer=host)
    except Exception:
        logger.error(traceback.format_exc())
        return itemlist
    
    vistos = set()
    movie = soup.find_all("a", class_="cv")
    
    for elem in movie:
        href = elem.get("href", '')
        if not href:
            continue
        url = alfa_urlparse.urljoin(host, href)
        if url in vistos:
            continue
        vistos.add(url)
        
        title = elem.get("title", '') or _texto(elem.find("div", class_="cv-t"))
        if not title:
            continue
        
        thumb = ''
        img = elem.find("img")
        if img:
            thumb = img.get("src", '') or img.get("data-src", '')
        
        year = _texto(elem.find("div", class_="cv-m"))
        if not re.match(r"^\d{4}$", year):
            year = ''
        
        lang = _idiomas(elem)
        es_serie = bool(re.search(r"/(serie|series)/", url))
        
        new_item = Item(channel=item.channel, title=title, url=url, thumbnail=thumb, 
                        language=lang, infoLabels={"year": year})
        
        if es_serie:
            new_item.contentSerieName = title
            new_item.action = "seasons"
            new_item.contentType = 'tvshow'
        else:
            new_item.contentTitle = title
            new_item.action = "findvideos"
            new_item.contentType = 'movie'
        
        itemlist.append(new_item)
    
    tmdb.set_infoLabels_itemlist(itemlist, True)
    
    siguiente = _siguiente_pagina(soup)
    if siguiente:
        itemlist.append(Item(channel=item.channel, title="Siguiente >>", url=siguiente, action='list_all'))
    
    return itemlist


def section(item):
    logger.info()
    itemlist = list()
    
    try:
        soup = create_soup(item.url)
    except Exception:
        logger.error(traceback.format_exc())
        return itemlist
    
    # El menú de filtros de la portada: <div class="cp-filtro-menu cp-filtro-generi"><a href="/genero/...">
    bloque = soup.find("div", class_="cp-filtro-generi")
    if bloque:
        enlaces = bloque.find_all("a", href=True)
    else:
        enlaces = soup.find_all("a", href=re.compile(r"^/genero/"))
    
    vistos = set()
    for elem in enlaces:
        url = alfa_urlparse.urljoin(host, elem.get("href", ''))
        if not url or url in vistos:
            continue
        vistos.add(url)
        
        title = _texto(elem)
        if not title:
            continue
        
        itemlist.append(item.clone(title=title, url=url, action="list_all"))
    
    return itemlist


def anno(item):
    logger.info()
    itemlist = []
    
    # La web sirve /anio/{anio} para cualquier año: no hace falta ni pedir la portada.
    year = int(datetime.now().year)
    while year >= 1930:
        itemlist.append(item.clone(title="%s" % year, action="list_all", 
                                   url=alfa_urlparse.build_url(host, 'anio/%s' % year)))
        year -= 1
    
    return itemlist


def _datos_serie(data):
    stagioni = []
    imdb = ''
    
    try:
        data = data.replace('\\"', '"')
        
        match = re.search(r'"imdb"\s*:\s*"(tt\d+)"', data)
        if match:
            imdb = match.group(1)
        
        inicio = data.find('"stagioni"')
        if inicio != -1:
            inicio = data.find('[', inicio)
        
        if inicio != -1:
            nivel = 0
            en_texto = False
            escapado = False
            
            for pos in range(inicio, len(data)):
                caracter = data[pos]
                if en_texto:
                    if escapado:
                        escapado = False
                    elif caracter == '\\':
                        escapado = True
                    elif caracter == '"':
                        en_texto = False
                else:
                    if caracter == '"':
                        en_texto = True
                    elif caracter == '[':
                        nivel += 1
                    elif caracter == ']':
                        nivel -= 1
                        if nivel == 0:
                            stagioni = json.loads(data[inicio:pos + 1])
                            break
    except Exception:
        logger.error(traceback.format_exc())
        stagioni = []
    
    if not stagioni:
        try:
            plan_b = re.findall(r'"season_number"\s*:\s*(\d+).*?"disponibili"\s*:\s*(\d+)', data, re.S)
            stagioni = [{'season_number': int(temporada), 'disponibili': int(capitulos)} 
                        for temporada, capitulos in plan_b]
        except Exception:
            stagioni = []
    
    return stagioni, imdb


def seasons(item):
    logger.info()
    itemlist = list()
    
    infoLabels = item.infoLabels
    
    data = ''
    try:
        data = httptools.downloadpage(item.url, canonical=canonical).data
    except Exception:
        logger.error(traceback.format_exc())
    
    stagioni, imdb = _datos_serie(data)
    
    if imdb:
        infoLabels['imdb_id'] = imdb
    
    contentSerieName = item.contentSerieName or item.title
    
    for dato in stagioni:
        try:
            season = int(dato.get('season_number', 0) or 0)
        except Exception:
            continue
        if not season:
            continue
        
        try:
            capitulos = int(dato.get('totali', 0) or dato.get('disponibili', 0) or 0)
        except Exception:
            capitulos = 0
        
        info = dict(infoLabels)
        info['season'] = season
        
        itemlist.append(Item(channel=item.channel, title="Temporada %s" % season, url=item.url, 
                             action='episodesxseasons', infoLabels=info, contentSerieName=contentSerieName, 
                             contentType='season', thumbnail=item.thumbnail, episodes_count=capitulos))
    
    if not itemlist:
        try:
            tmdb.set_infoLabels_item(item, True)
            infoLabels = item.infoLabels
            
            reales = planbtools.host_alt_findb_fun(item, seasons=True)
            if reales:
                numeros = [str(n) for n in sorted(reales.keys())]
            else:
                total = int(infoLabels.get('number_of_seasons', 0) or 0)
                numeros = [str(n) for n in range(1, total + 1)]
            
            for season in numeros:
                info = dict(infoLabels)
                info['season'] = int(season)
                itemlist.append(Item(channel=item.channel, title="Temporada %s" % season, url=item.url, 
                                     action='episodesxseasons', infoLabels=info, contentSerieName=contentSerieName, 
                                     contentType='season', thumbnail=item.thumbnail))
        except Exception:
            logger.error(traceback.format_exc())
    
    tmdb.set_infoLabels_itemlist(itemlist, True)
    
    if config.get_videolibrary_support() and len(itemlist) > 0:
        itemlist.append(
            Item(channel=item.channel, title='[COLOR yellow]Añadir esta serie a la videoteca[/COLOR]', url=item.url,
                 action="add_serie_to_library", extra="episodios", contentSerieName=contentSerieName))
    
    return itemlist


def episodios(item):
    logger.info()
    itemlist = []
    
    templist = seasons(item)
    
    for tempitem in templist:
        itemlist += episodesxseasons(tempitem)
    
    return itemlist


def episodesxseasons(item):
    logger.info(item)
    itemlist = list()
    
    infoLabels = item.infoLabels
    season = infoLabels.get('season', '')
    
    if not season:
        return itemlist
    
    try:
        season = int(season)
    except Exception:
        return itemlist
    
    numeros = list()
    base = item.url.rstrip('/')
    
    total = int(item.episodes_count or 0)
    
    if not total:
        try:
            data = httptools.downloadpage("%s/temporada-%s" % (base, season), canonical=canonical).data
            
            stagioni, _ = _datos_serie(data)
            for dato in stagioni:
                if int(dato.get('season_number', -1) or -1) != season:
                    continue
                total = int(dato.get('totali', 0) or dato.get('disponibili', 0) or 0)
                break
            
            if not total:
                ruta = alfa_urlparse.urlparse(base).path.rstrip('/')
                patron = re.escape("%s/temporada-%s/episodio-" % (ruta, season)) + r"(\d+)"
                numeros = sorted(set(int(capitulo) for capitulo in re.findall(patron, data)))
        except Exception:
            logger.error(traceback.format_exc())
    
    if not numeros:
        if not total:
            total = int(infoLabels.get('temporada_num_episodios', 0) or 0)
        numeros = list(range(1, total + 1))
    
    contentSerieName = item.contentSerieName or item.title
    
    for capitulo in numeros:
        info = dict(infoLabels)
        info['season'] = season
        info['episode'] = capitulo
        info['mediatype'] = 'episode'
        
        itemlist.append(Item(channel=item.channel, title="%sx%s" % (season, capitulo), 
                             url="%s/temporada-%s/episodio-%s" % (base, season, capitulo), 
                             action='findvideos', infoLabels=info, contentSerieName=contentSerieName, 
                             contentType='episode', thumbnail=item.thumbnail))
    
    tmdb.set_infoLabels_itemlist(itemlist, True)
    
    return itemlist


def _imdb_desde_ficha(item):
    try:
        data = httptools.downloadpage(item.url, canonical=canonical).data
        
        imdb = scrapertools.find_single_match(data, r'playlatinsrc\.co/(?:movie|serial)/(tt\d+)')
        if not imdb:
            imdb = scrapertools.find_single_match(data, r'\\?"imdb\\?"\s*:\s*\\?"(tt\d+)')
        
        if imdb:
            item.infoLabels['imdb_id'] = imdb
    except Exception:
        logger.error(traceback.format_exc())


def findvideos(item):
    logger.info()
    
    if not item.infoLabels.get('imdb_id'):
        _imdb_desde_ficha(item)
    
    return planbtools.build_findvideos(canonical, list_language, item)


def search(item, texto):
    logger.info()
    
    try:
        texto = texto.strip()
        if not texto:
            return []
        
        item.url = alfa_urlparse.build_url(host, 'buscar', query=[('q', texto)])
        
        return list_all(item)
    except Exception:
        logger.error(traceback.format_exc())
        return []
