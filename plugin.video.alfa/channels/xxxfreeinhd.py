# -*- coding: utf-8 -*-
#------------------------------------------------------------
from core import urlparse as alfa_urlparse
import re

from platformcode import config, logger
from core import scrapertools
from core import servertools
from core.item import Item
from core import httptools
from core import urlparse
from bs4 import BeautifulSoup
from modules import autoplay



IDIOMAS = {'vo': 'VO'}
list_language = list(IDIOMAS.values())
list_quality = []
list_servers = ['vidlox']

##          https://watchxxxfree.com/

####          Just a moment...     FUNCIONA CON WARP
# El reto "Just a moment" de este sitio es un antibot propio (SGAntiBot):
# pide un script con el Referer de la página, deja la cookie antibot y al
# repetir la petición devuelve el HTML real. Se resuelve en resolver_antibot().

forced_proxy_opt = 'ProxySSL'

timeout = 15

canonical = {
             'channel': 'xxxfreeinhd', 
             'host': config.get_setting("current_host", 'xxxfreeinhd', default=''), 
             'host_alt': ["https://xxxfree.watch/"], 
             'host_black_list': [], 
             # 'set_tls': None, 'set_tls_min': False, 'retries_cloudflare': 7, 'forced_proxy_ifnot_assistant': forced_proxy_opt, 
             # 'cf_assistant': False, 'CF_stat': True, 
             # 'CF': False, 'CF_test': False, 'alfa_s': True
             
             'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 1, 'cf_assistant': False, 'forced_proxy_ifnot_assistant': forced_proxy_opt, 
             'CF': False, 'CF_test': False, 'alfa_s': True
            }
host = canonical['host'] or canonical['host_alt'][0]


def mainlist(item):
    logger.info()
    itemlist = []

    autoplay.init(item.channel, list_servers, list_quality)

    itemlist.append(item.clone(title="Nuevos" , action="lista", url=alfa_urlparse.build_url(host, query='filter=latest')))
    itemlist.append(item.clone(title="Mas vistos" , action="lista", url=alfa_urlparse.build_url(host, query='filter=most-viewed')))
    itemlist.append(item.clone(title="Mas valorado" , action="lista", url=alfa_urlparse.build_url(host, query='filter=popular')))
    itemlist.append(item.clone(title="Mas largo" , action="lista", url=alfa_urlparse.build_url(host, query='filter=longest')))
    itemlist.append(item.clone(title="Canal" , action="catalogo", url=host))
    itemlist.append(item.clone(title="Categorias" , action="categorias", url=alfa_urlparse.build_url(host, 'categories/')))
    itemlist.append(item.clone(title="Buscar", action="search"))

    autoplay.show_option(item.channel, itemlist)

    return itemlist


def search(item, texto):
    logger.info()
    _url_query_texto = texto
    texto = texto.replace(" ", "+")
    item.url = alfa_urlparse.build_url(host, query=[('s', u'{}'.format(_url_query_texto)), ('filter', 'latest')])
    try:
        return lista(item)
    except Exception:
        import sys
        for line in sys.exc_info():
            logger.error("%s" % line)
        return []


def categorias(item):
    logger.info()
    itemlist = []
    soup = create_soup(item.url)
    matches = soup.find_all('article')
    for elem in matches:
        url = elem.a['href']
        title = elem.a['title']
        if elem.img.get('src', ''):
            thumbnail = elem.img['src']
        else:
            thumbnail = elem.img['data-src']
        plot = ""
        itemlist.append(Item(channel=item.channel, action="lista", title=title, url=url,
                             fanart=thumbnail, thumbnail=thumbnail , plot=plot) )
    next_page = soup.find('a', class_='current')
    if next_page and next_page.parent.find_next_sibling("li"):
        next_page = next_page.parent.find_next_sibling("li").a['href']
        itemlist.append(Item(channel = item.channel, action="categorias", title="[COLOR blue]Página Siguiente >>[/COLOR]", url=next_page) )
    return itemlist


def catalogo(item):
    logger.info()
    itemlist = []
    soup = create_soup(item.url)
    matches = soup.find_all('a', href = re.compile(r"/studio/[A-z0-9-]+"))
    for elem in matches:
        url = elem['href']
        title = elem.get_text(" ", strip=True).replace(" Free", "")
        thumbnail = ""
        plot = ""
        itemlist.append(Item(channel=item.channel, action="lista", title=title, url=url,
                             fanart=thumbnail, thumbnail=thumbnail , plot=plot) )
    return itemlist


def resolver_antibot(url, data):
    """Resuelve el reto SGAntiBot de xxxfree.watch.

    La página de reto trae un script '?antibot...=1' que, pedido con el
    Referer de la página, responde con la cookie antibot. Repitiendo la
    petición original se obtiene el HTML real.
    """
    try:
        html = data.decode('utf-8', 'ignore') if isinstance(data, bytes) else str(data)
        if 'Just a moment' not in html or 'antibot' not in html:
            return data
        match = re.search(r'''src=["']([^"']*antibot[^"']*)["']''', html)
        if not match:
            return data
        script_url = urlparse.urljoin(url, match.group(1).replace('&amp;', '&'))
        httptools.downloadpage(script_url, headers={'Referer': url}, timeout=timeout, canonical=canonical)
        data2 = httptools.downloadpage(url, timeout=timeout, canonical=canonical).data
        html2 = data2.decode('utf-8', 'ignore') if isinstance(data2, bytes) else str(data2)
        if 'Just a moment' in html2:
            logger.error("Antibot de %s NO superado" % url)
        else:
            logger.info("Antibot de %s superado" % url)
        return data2
    except Exception:
        import traceback
        logger.error(traceback.format_exc())
        return data


def create_soup(url, referer=None, unescape=False):
    logger.info()
    if referer:
        data = httptools.downloadpage(url, headers={'Referer': referer}, timeout=timeout, canonical=canonical).data
    else:
        data = httptools.downloadpage(url, timeout=timeout, canonical=canonical).data
    data = resolver_antibot(url, data)
    if unescape:
        data = scrapertools.unescape(data)
    soup = BeautifulSoup(data, "html5lib", from_encoding="utf-8")
    return soup


def lista(item):
    logger.info()
    itemlist = []
    soup = create_soup(item.url)
    matches = soup.find('main', id='main').find_all('article')
    for elem in matches:
        url = elem.a['href']
        title = elem.a['title']
        if not elem.img:
            thumbnail = ""
        elif elem.img.get('src', ''):
            thumbnail = elem.img['src']
        if "svg" in thumbnail:
            thumbnail = elem.img['data-lazy-src']
        plot = ""
        itemlist.append(Item(channel=item.channel, action="findvideos", title=title, contentTitle=title, url=url,
                             fanart=thumbnail, thumbnail=thumbnail , plot=plot) )
    next_page = soup.find("a", string=re.compile(r"^Next"))
    if next_page:
        next_page = next_page['href']
        next_page =  urlparse.urljoin(item.url,next_page)
        itemlist.append(item.clone(action="lista", title="[COLOR blue]Página Siguiente >>[/COLOR]", url=next_page) )
    return itemlist


def findvideos(item):
    logger.info()
    itemlist = []
    frames = []
    soup = create_soup(item.url).find('div', class_='responsive-player')
    matches = soup.find_all('iframe')
    for elem in matches:
        url = elem['src']
        if "about:" in url:
            url =  elem['data-lazy-src']
        if not url in frames:
            frames.append(url)
            itemlist.append(Item(channel=item.channel, action="play", title= "%s", contentTitle = item.title, url=url))
    itemlist = servertools.get_servers_itemlist(itemlist, lambda i: i.title % i.server.capitalize())
    autoplay.start(itemlist, item)
    return itemlist
