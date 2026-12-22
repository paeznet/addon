# -*- coding: utf-8 -*-
from core import urlparse as alfa_urlparse
import json
import re

from core import httptools
from core import scrapertools
from core import servertools
from core import urlparse
from core.item import Item
from platformcode import config, logger
from modules import filtertools
from modules import autoplay
from bs4 import BeautifulSoup

from lib import jsunpack

IDIOMAS = {'vo': 'VO'}
list_language = list(IDIOMAS.values())
list_quality = ['default']
list_servers = ['firestream', 'doodstream', 'lulustream', 'gupload', 'streamwish', 'vidhidepro', 'voe',
                'uqload', 'mp4upload', 'sendvid', 'sharedvid', 'vidoza', 'streamtape']

timeout= 5

# http://hentaisd.tv  http://hentaird.tv/   NO TIENE VIDEOS casi todos los links son de hentaird (que no van)

canonical = {
             'channel': 'hentaisd', 
             'host': config.get_setting("current_host", 'hentaisd', default=''), 
             'host_alt': ["https://hentaisd.tv"], 
             'host_black_list': [], 
             'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 1, 'cf_assistant': False, 
             'CF': False, 'CF_test': False, 'alfa_s': True
            }
host = canonical['host'] or canonical['host_alt'][0]


def mainlist(item):
    logger.info()
    itemlist = []
    
    autoplay.init(item.channel, list_servers, list_quality)
    
    itemlist.append(Item(channel=item.channel, action="series", title="Todos", url=alfa_urlparse.build_url(host, '/hentai/', query='page=1')))
    itemlist.append(Item(channel=item.channel, action="series", title="Sin Censura", url=alfa_urlparse.build_url(host, '/hentai/sin-censura/', query='page=1')))
    itemlist.append(Item(channel=item.channel, action="generos", title="Por géneros", url=alfa_urlparse.build_url(host, '/hentai/generos/')))
    itemlist.append(Item(channel=item.channel, title="Buscar", action="search"))
    
    autoplay.show_option(item.channel, itemlist)
    
    return itemlist


def search(item, texto):
    logger.info()
    _url_query_texto = texto
    texto = texto.replace(" ", "+")
    item.url = alfa_urlparse.build_url(host, '/buscar/', query=[('t', u'{}'.format(_url_query_texto))])
    try:
        return series(item)
    except Exception:
        import sys
        for line in sys.exc_info():
            logger.error("%s" % line)
        return []


def create_soup(url, referer=None, unescape=False):
    logger.info()
    if referer:
        data = httptools.downloadpage(url, headers={'Referer': referer}, canonical=canonical, timeout=timeout).data
    else:
        data = httptools.downloadpage(url, canonical=canonical, timeout=timeout).data
    if unescape:
        data = scrapertools.unescape(data)
    soup = BeautifulSoup(data, "html5lib", from_encoding="utf-8")
    return soup


def generos(item):
    logger.info()
    itemlist = []
    data = httptools.downloadpage(item.url, canonical=canonical).data
    data = re.sub(r"\n|\r|\t|&nbsp;|<br>|<br/>", "", data)
    patron = '<h3 class="media-heading"><a href="([^"]+)" alt="([^"]+)"'
    matches = re.compile(patron, re.DOTALL).findall(data)
    for url, title in matches:
        itemlist.append(Item(channel=item.channel, action="lista", title=title, url=url))
    return itemlist


def series(item):
    logger.info()
    itemlist = []
    soup = create_soup(item.url, referer=host)
    # logger.debug(soup)
    matches = soup.find('main', class_='container').find_all('a', href= re.compile(r"^/hentai/[a-z0-9-]+")) #, attrs={'data-href': re.compile(r"^/post/[a-z0-9]+")}
    logger.debug(matches[1])
    for elem in matches:
        url = elem['href']
        title = elem.img['alt']
        thumbnail = elem.img['src']
        text = elem.find_all('span', class_='px-3')
        url = urlparse.urljoin(host,url)
        logger.debug(url)
        logger.debug(text)
        plot = ""
        itemlist.append(Item(channel=item.channel, action="episodios", title=title, contentTitle = title, url=url,
                             thumbnail=thumbnail, fanart=thumbnail, plot=plot))
    # next_page = scrapertools.find_single_match(data, '<li class="next"><a href="([^"]+)"')
    # if next_page:
        # next_page = urlparse.urljoin(item.url,next_page)
        # itemlist.append(Item(channel=item.channel, action="series", title="[COLOR blue]Página Siguiente >>[/COLOR]", url=next_page) )
    return itemlist


def episodios(item):
    logger.info()
    itemlist = []
    
    soup = create_soup(item.url, referer=host)
    matches = soup.find_all('a', class_='min-w-0', href= re.compile(r"/episode-[0-9-]+")) #, attrs={'data-href': re.compile(r"^/post/[a-z0-9]+")}
    
    for elem in matches:
        url = elem['href']
        if elem.h4:
            title = elem.h4.get_text(strip=True)
        else:
            title = "Episodio %s" % scrapertools.find_single_match(url, 'episode-([0-9-]+)')
        url = urlparse.urljoin(host,url)
        thumbnail = item.thumbnail
        plot = ""
        itemlist.append(Item(channel=item.channel, action="findvideos", title=title, contentTitle = title, url=url,
                             fanart=thumbnail, thumbnail=thumbnail, plot=plot))
    return itemlist


def _servers(soup):
    # Los servidores vienen dentro del snapshot del componente Livewire del reproductor
    for elem in soup.find_all(attrs={'wire:snapshot': True}):
        try:
            snapshot = json.loads(elem['wire:snapshot'])
        except Exception:
            continue
        data = snapshot.get('data') or {}
        if 'servers' not in data:
            continue
        groups = data['servers']
        if isinstance(groups, list):
            groups = groups[0]
        servers = []
        for group in groups.values():
            if isinstance(group, list) and len(group) == 2 and isinstance(group[1], dict):
                group = group[0]
            for server in group:
                if isinstance(server, list):
                    server = server[0]
                if isinstance(server, dict) and server.get('server_name'):
                    servers.append(server)
        return servers, elem['wire:snapshot']
    return [], ''


# {"data":

# {"episode":[null,{"class":"App\\Models\\Episode","key":1868,"s":"mdl"}],
# "episodes":[null,{"keys":[1868,1870,1872],"class":"Illuminate\\Database\\Eloquent\\Collection","modelClass":"App\\Models\\Episode","s":"elcln"}],
# "relatedAnimes":[null,{"keys":[2,3,4,5,8,9,12,14],"class":"Illuminate\\Database\\Eloquent\\Collection",
                        # "modelClass":"App\\Models\\Anime","s":"elcln"}],
# "nextEpisode":[null,{"class":"App\\Models\\Episode","key":1870,"s":"mdl"}],
# "previousEpisode":null,"episodeFilter":"",
# "servers":[{"japanese":[[[{"id":11756,"episode_id":1868,"server_id":11,"audio_language":"japanese","audio_label":"Japon\u00e9s","subtitle_language":"spanish","subtitle_label":"Subt\u00edtulos Espa\u00f1ol","subtitle_short_label":"Sub","code":"ikjtbk3b","quality":null,"embed_code":"<iframe class=\"w-full h-full\" width=\"100%\" height=\"100%\" src=\"\/\/sendvid.com\/embed\/ikjtbk3b\" frameborder=\"0\" allowfullscreen><\/iframe>","direct_url":"iframe","server_name":"SendVid",
            # "server":[{"id":11,"name":"SendVid","domain":null},{"s":"arr"}]},{"s":"arr"}],[{"id":11758,"episode_id":1868,"server_id":42,"audio_language":"japanese","audio_label":"Japon\u00e9s","subtitle_language":"spanish","subtitle_label":"Subt\u00edtulos Espa\u00f1ol","subtitle_short_label":"Sub","code":"bk\/3138_480p.mp4","quality":null,"embed_code":"<iframe class=\"lazyload w-full h-full\" data-src=\"https:\/\/hentaird.tv\/cloud\/index.php?code=bk\/3138_480p.mp4\" width=\"100%\" height=\"100%\" frameborder=\"0\" scrolling=\"no\" allowfullscreen=\"true\" webkitallowfullscreen=\"true\" mozallowfullscreen=\"true\"><\/iframe>","direct_url":"iframe","server_name":"Storage","server":[{"id":42,"name":"Storage","domain":null},{"s":"arr"}]},{"s":"arr"}],[{"id":11760,"episode_id":1868,"server_id":14,"audio_language":"japanese","audio_label":"Japon\u00e9s","subtitle_language":"spanish","subtitle_label":"Subt\u00edtulos Espa\u00f1ol","subtitle_short_label":"Sub","code":"YciYBzCkYHD","quality":null,"embed_code":"<iframe class=\"w-full h-full\" src=\"https:\/\/embed.hentaird.tv\/player\/player.php?id=YciYBzCkYHD&tipo=verystream\" width=\"100%\" height=\"100%\" frameborder=\"0\" scrolling=\"no\" allowfullscreen=\"true\" webkitallowfullscreen=\"true\" mozallowfullscreen=\"true\"><\/iframe>","direct_url":"iframe","server_name":"VeryStream","server":[{"id":14,"name":"VeryStream","domain":null},{"s":"arr"}]},{"s":"arr"}],[{"id":11762,"episode_id":1868,"server_id":12,"audio_language":"japanese","audio_label":"Japon\u00e9s","subtitle_language":"spanish","subtitle_label":"Subt\u00edtulos Espa\u00f1ol","subtitle_short_label":"Sub","code":"qptcsnkfasmedtkp","quality":null,"embed_code":"<iframe class=\"w-full h-full\" src=\"https:\/\/embed.hentaird.tv\/player\/player.php?id=qptcsnkfasmedtkp&tipo=streamango\" width=\"100%\" height=\"100%\" frameborder=\"0\" scrolling=\"no\" allowfullscreen=\"true\" webkitallowfullscreen=\"true\" mozallowfullscreen=\"true\"><\/iframe>","direct_url":"iframe","server_name":"Streamango","server":[{"id":12,"name":"Streamango","domain":null},{"s":"arr"}]},{"s":"arr"}],[{"id":11764,"episode_id":1868,"server_id":13,"audio_language":"japanese","audio_label":"Japon\u00e9s","subtitle_language":"spanish","subtitle_label":"Subt\u00edtulos Espa\u00f1ol","subtitle_short_label":"Sub","code":"7483e9e0b7b55d3e","quality":null,"embed_code":"<iframe class=\"w-full h-full\" src=\"https:\/\/embed.hentaird.tv\/player\/player.php?id=7483e9e0b7b55d3e&tipo=sharedvid&w=600\" width=\"100%\" height=\"100%\" frameborder=\"0\" scrolling=\"no\" allowfullscreen=\"true\" webkitallowfullscreen=\"true\" mozallowfullscreen=\"true\"><\/iframe>","direct_url":"iframe","server_name":"SharedVid","server":[{"id":13,"name":"SharedVid","domain":null},{"s":"arr"}]},{"s":"arr"}],[{"id":11766,"episode_id":1868,"server_id":10,"audio_language":"japanese","audio_label":"Japon\u00e9s","subtitle_language":"spanish","subtitle_label":"Subt\u00edtulos Espa\u00f1ol","subtitle_short_label":"Sub","code":"5b253d27cec43127089b","quality":null,"embed_code":"<div id=\"reproductor\"><iframe width=\"100%\" height=\"100%\" class=\"lazyload w-full h-full\" data-src=\"https:\/\/cdn01.sharedvid.com\/embed\/5b253d27cec43127089b\" frameborder=\"0\" allowfullscreen><\/iframe><\/div>","direct_url":"iframe","server_name":"Static","server":[{"id":10,"name":"Static","domain":null},{"s":"arr"}]},{"s":"arr"}]],{"s":"arr"}]},{"s":"arr"}],"selectedServerId":11756,"selectedServerData":[{"id":11756,"episode_id":1868,"server_id":11,"audio_language":"japanese","audio_label":"Japon\u00e9s","subtitle_language":"spanish","subtitle_label":"Subt\u00edtulos Espa\u00f1ol","subtitle_short_label":"Sub","code":"ikjtbk3b","quality":null,"embed_code":"<iframe class=\"w-full h-full\" width=\"100%\" height=\"100%\" src=\"\/\/sendvid.com\/embed\/ikjtbk3b\" frameborder=\"0\" allowfullscreen><\/iframe>","direct_url":"iframe","server_name":"SendVid","server":[{"id":11,"name":"SendVid","domain":null},{"s":"arr"}]},{"s":"arr"}],"selectedAudio":"japanese","orderDirection":"asc","isInList":false,"isFavorite":false,"commentBody":"","commentsOffset":0,"replyingToId":null,"replyingToUser":null},"memo":{"id":"w14o2eI4KdKufnyG5l5Q","name":"view-episode.view-episode","path":"hentai\/15-bishoujo-hyouryuuki\/episode-1","method":"GET","release":"a-a-a","children":{"rating-621":["div","Kp8fWVqRice0S11CfdkY"],"mark-watched-1868":["button","dZTLaFgQzD5G6YviX8hC"]},"scripts":[],"assets":[],"errors":[],"locale":"en"},"checksum":"e570993523697a246bcd5550d735218b974eb7cbe6b86e25b7d97c7eb2febc2b"}

def findvideos(item):
    logger.info()
    itemlist = []
    
    soup = create_soup(item.url, referer=host)
    servers, _snapshot = _servers(soup)
    for elem in servers:
        url = scrapertools.find_single_match(elem.get('embed_code') or '', r'(?:data-)?src=["\']([^"\']+)["\']')
        if url.startswith('//'):
            url = 'https:%s' %url
        server= elem.get('server_name')
        logger.debug(url +" - " + server.lower())
        itemlist.append(Item(channel=item.channel, action="play", 
                             title="%s" %server,
                             url=url,
                             server= server.lower(),
                             contentTitle=item.contentTitle,
                             language='VO',
                             # quality=elem.get('quality') or '',
                             # extra=str(elem.get('id'))
                             ))
    
    # itemlist = servertools.get_servers_itemlist(itemlist, lambda x: x.title % x.server.capitalize())
    
    # Requerido para FilterTools
    # itemlist = filtertools.get_links(itemlist, item, list_language, list_quality)
    # Requerido para AutoPlay
    autoplay.start(itemlist, item)
    
    return itemlist


# def play(item):
    # logger.info()
    
    ### El POST se hace aquí, solo con el servidor elegido, no al montar el listado de servidores
    # if not item.url or not item.extra:
        # return []
    
    # soup = create_soup(item.url, referer=host)
    # token = soup.find('meta', attrs={'name': 'csrf-token'})
    # _servers_list, snapshot = _servers(soup)
    # if not token or not snapshot:
        # return []
    
    # payload = {'_token': token['content'],
               # 'components': [{'snapshot': snapshot, 'updates': {},
                               # 'calls': [{'path': '', 'method': 'selectServer', 'params': [int(item.extra)]}]}]}
    # headers = {'Content-Type': 'application/json', 'X-Livewire': 'true',
               # 'X-CSRF-TOKEN': token['content'], 'X-Requested-With': 'XMLHttpRequest'}
    # data = httptools.downloadpage(alfa_urlparse.build_url(host, '/livewire/update'),
                                  # post=json.dumps(payload), headers=headers,
                                  # canonical=canonical, timeout=timeout).json
    # try:
        # embed_code = data['components'][0]['effects']['dispatches'][0]['params'][0]['embedCode']
    # except Exception:
        # embed_code = ''
    
    # url = scrapertools.find_single_match(embed_code, r'(?:data-)?src=["\']([^"\']+)["\']')
    # if not url:
        # return []
    # if url.startswith('//'):
        # url = 'https:' + url

    # item.url = url
    # if not item.server or item.server == 'directo':
        # item.server = servertools.get_server_from_url(url)

    # return [item]

