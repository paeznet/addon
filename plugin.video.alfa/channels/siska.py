# -*- coding: utf-8 -*-
#------------------------------------------------------------
from core import urlparse as alfa_urlparse
import json
import re

from platformcode import config, logger
from core import scrapertools
from core import servertools
from core.item import Item
from core import httptools
from core import urlparse
# from modules import filtertools
from modules import autoplay

# IDIOMAS = {'vo': 'VO'}
# list_language = list(IDIOMAS.values())
list_quality = []
list_servers = ['lulustream', 'doodstream']

canonical = {
             'channel': 'siska', 
             'host': config.get_setting("current_host", 'siska', default=''), 
             'host_alt': ["https://siska.tv/"], 
             'host_black_list': ["http://siska.video/"], 
             'pattern': ['itemprop="?url"?\s*content="?([^"|\s*]+)["|\s*]'], 
             'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 1, 'cf_assistant': False, 
             'CF': False, 'CF_test': False, 'alfa_s': True
            }
host = canonical['host'] or canonical['host_alt'][0]

#####  NETU 

def mainlist(item):
    logger.info()
    itemlist = []

    autoplay.init(item.channel, list_servers, list_quality)

    itemlist.append(Item(channel=item.channel, title="Nuevos" , action="lista", url=alfa_urlparse.build_url(host, 'best_xvideos.php', query='views=month')))
    itemlist.append(Item(channel=item.channel, title="Canal" , action="catalogo", url=alfa_urlparse.build_url(host, 'chanells.php')))
    itemlist.append(Item(channel=item.channel, title="Categorias" , action="categorias", url=alfa_urlparse.build_url(host, 'category.php')))
    itemlist.append(Item(channel=item.channel, title="Buscar", action="search"))

    autoplay.show_option(item.channel, itemlist)

    return itemlist


def search(item, texto):
    logger.info()
    _url_query_texto = texto
    texto = texto.replace(" ", "+")
    item.url = alfa_urlparse.build_url(host, 'search.php', query=[('s', u'{}'.format(_url_query_texto)), ('search', 'search')])
    try:
        return lista(item)
    except Exception:
        import sys
        for line in sys.exc_info():
            logger.error("%s" % line)
        return []


def catalogo(item):
    logger.info()
    itemlist = []
    data = httptools.downloadpage(item.url, canonical=canonical).data
    data = re.sub(r"\n|\r|\t|&nbsp;|<br>|<br/>", "", data)
    patron = '<div class="back">.*?'
    patron += 'href="([^"]+)" class="">([^<]+)<'
    matches = re.compile(patron,re.DOTALL).findall(data)
    for scrapedurl,scrapedtitle in matches:
        scrapedplot = ""
        url = urlparse.urljoin(item.url,scrapedurl)
        itemlist.append(Item(channel=item.channel, action="lista", title=scrapedtitle, url=url,
                              thumbnail="" , plot=scrapedplot) )
    return sorted(itemlist, key=lambda i: i.title)


def categorias(item):
    logger.info()
    itemlist = []
    data = httptools.downloadpage(item.url, canonical=canonical).data
    data = re.sub(r"\n|\r|\t|&nbsp;|<br>|<br/>", "", data)
    data = scrapertools.find_single_match(data,'<h1 class=(.*?)<div id="footer"')
    patron = 'href="([^"]+)".*?'
    patron += '<img src="([^"]+)".*?'
    patron += 'title">([^<]+)<'
    matches = re.compile(patron,re.DOTALL).findall(data)
    for scrapedurl,scrapedthumbnail,scrapedtitle in matches:
        scrapedplot = ""
        scrapedtitle = scrapedtitle.replace("Watch Channel ", "")
        url = urlparse.urljoin(item.url,scrapedurl)
        thumbnail = urlparse.urljoin(item.url,scrapedthumbnail)
        itemlist.append(Item(channel=item.channel, action="lista", title=scrapedtitle, url=url,
                              thumbnail=thumbnail , plot=scrapedplot) )
    return sorted(itemlist, key=lambda i: i.title)


def lista(item):
    logger.info()
    itemlist = []
    data = httptools.downloadpage(item.url, canonical=canonical).data
    data = re.sub(r"\n|\r|\t|&nbsp;|<br>|<br/>", "", data)
    
    patron = '<li class=\'pure-u-1-3.*?'
    patron += '<a title=\'[^\']+\' href=\'([^\']+)\'.*?'
    patron += 'duration\'>([^<]+)<.*?'
    patron += 'data-src=\'([^\']+)\'.*?'
    patron += 'alt=\'([^\']+)\''
    matches = re.compile(patron,re.DOTALL).findall(data)
    for scrapedurl,scrapedtime,scrapedthumbnail,scrapedtitle in matches:
        scrapedtime = scrapedtime.replace("Duration: ", "").replace(" : ", ":")
        url = urlparse.urljoin(item.url,scrapedurl)
        title = "[COLOR yellow]%s[/COLOR] %s" % (scrapedtime, scrapedtitle)
        thumbnail = urlparse.urljoin(item.url,scrapedthumbnail)
        plot = ""
        itemlist.append(Item(channel=item.channel, action="findvideos", title=title, url=url, thumbnail=thumbnail, plot=plot,
                              fanart=thumbnail, contentTitle = title))
                              
                              
    next_page = scrapertools.find_single_match(data, 'href="([^"]+)">Next')
    if next_page == "":
        next_page = scrapertools.find_single_match(data, '<a href=\'([^\']+)\' title=\'Next Page\'>')
    if next_page:
        next_page = urlparse.urljoin(item.url,next_page)
        itemlist.append(Item(channel=item.channel, action="lista", title="[COLOR blue]Página Siguiente >>[/COLOR]", url=next_page) )
    return itemlist


def findvideos(item):
    logger.info()
    itemlist = []
    data = httptools.downloadpage(item.url, canonical=canonical).data
    
    # Nuevo reproductor: los enlaces ya no están en un iframe, se piden por POST
    # a /api/stream.php con el postId y el reproductor elegido (player1, player2...).
    post_id = scrapertools.find_single_match(data, r'data-post-id="(\d+)"')
    nonce = scrapertools.find_single_match(data, r"nonce:\s*'([0-9a-fA-F]+)'")
    api = scrapertools.find_single_match(data, r"api:\s*'([^']+)'") or '/api/stream.php'
    players = []
    for player in re.findall(r'data-player=["\']([^"\']+)', data):
        if player not in players:
            players.append(player)
    
    if post_id and nonce:
        url_api = urlparse.urljoin(item.url, api)
        origin = '%s://%s' % (urlparse.urlparse(item.url).scheme, urlparse.urlparse(item.url).netloc)
        for player in players or ['player1', 'player2']:
            post = json.dumps({'postId': int(post_id), 'player': player})
            headers = {'Content-Type': 'application/json',
                       'X-Stream-Nonce': nonce,
                       'Referer': item.url,
                       'Origin': origin}
            response = httptools.downloadpage(url_api, post=post, headers=headers,
                                              ignore_response_code=True, canonical=canonical)
            result = response.json or {}
            if not result:
                try:
                    result = json.loads(response.data)
                except Exception:
                    result = {}
            video_url = result.get('url', '')
            if video_url:
                video_url = urlparse.urljoin(url_api, video_url)
                itemlist.append(Item(channel=item.channel, title='%s', url=video_url,
                                     action='play', contentTitle=item.contentTitle))
            nonce = result.get('nextNonce') or nonce
    
    # Compatibilidad con el reproductor antiguo (iframe en playerplace)
    if not itemlist:
        data = re.sub(r'\n|\r|\t|&nbsp;|<br>|\s{2,}', "", data)
        matches = re.compile(r'<div class="playerplace">.*?<iframe src="([^"]+)"', re.DOTALL).findall(data)
        for url in matches:
            if ".xyz" not in url:
                itemlist.append(Item(channel=item.channel, title='%s', url=url, action='play',
                                     contentTitle=item.contentTitle))
    
    itemlist = servertools.get_servers_itemlist(itemlist, lambda x: x.title % x.server)
    # Requerido para AutoPlay
    autoplay.start(itemlist, item)
    return itemlist

