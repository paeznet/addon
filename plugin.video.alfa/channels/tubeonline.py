# -*- coding: utf-8 -*-
# -*- Channel TubeOnLine -*-
# -*- Created for Alfa Addon -*-
# -*- By the Alfa Development Group -*-

from core import urlparse as alfa_urlparse
import sys
PY3 = False
if sys.version_info[0] >= 3: PY3 = True; unicode = str; unichr = chr; long = int; _dict = dict

if not PY3: _dict = dict; from lib.AlfaChannelHelper import dict
from lib.AlfaChannelHelper import DictionaryAllChannel
from lib.AlfaChannelHelper import re, traceback
from lib.AlfaChannelHelper import Item, servertools, scrapertools, get_thumb, config, logger, filtertools, autoplay
from lib.alfa_assistant import is_alfa_installed


# El reproductor nuevo rotula los idiomas como ESP/LAT/SUB; las chapas del listado, como es/mx/eng.
IDIOMAS = {'eng': 'VOSE', "mx": "LAT", "es": "CAST",
           'container33': 'VOSE', "container11": "LAT", "container22": "CAST",
           'esp': 'CAST', 'lat': 'LAT', 'sub': 'VOSE'}
list_language = list(set(IDIOMAS.values()))
list_quality_movies = ['HD']
list_quality_tvshow = list_quality_movies
list_quality = list_quality_movies
list_servers = ['moviemaster']

# cf_assistant = "force" if is_alfa_installed() else False
cf_assistant = False
# forced_proxy_opt = None if cf_assistant else 'ProxyCF'
forced_proxy_opt = None
debug = config.get_setting('debug_report', default=False)

canonical = {
             'channel': 'tubeonline', 
             'host': config.get_setting("current_host", 'tubeonline', default=''), 
             'host_alt': ["https://www.tubeonline.net/"], 
             'host_black_list': [], 
             'set_tls': True, 'set_tls_min': True, 'forced_proxy_ifnot_assistant': forced_proxy_opt, 'cf_assistant': cf_assistant, 
             'cf_assistant_ua': True, 'cf_assistant_get_source': True if cf_assistant == 'force' else False, 
             'cf_no_blacklist': True, 'cf_removeAllCookies': False if cf_assistant == 'force' else True,
             'cf_challenge': True, 'cf_returnkey': 'url', 'cf_partial': True, 'cf_debug': debug, 
             'cf_cookies_names': {'cf_clearance': False},
             'CF_if_assistant': True if cf_assistant is True else False, 'retries_cloudflare': -1, 
             'CF_stat': True if cf_assistant is True else False, 'session_verify': True, 
             'CF': False, 'CF_test': False, 'alfa_s': True, 'renumbertools': False
            }

host = canonical['host'] or canonical['host_alt'][0]

timeout = 15
kwargs = {}
debug = config.get_setting('debug_report', default=False)
movie_path = "pelicula/"
tv_path = 'serie/'
language = []
url_replace = []

finds = {'find': dict([('find', [{'tagOR': ['div'], 'id': ['archive-content']},
                                 {'tag': ['div'], 'class': ['yg']}]), 
                       ('find_all', [{'tag': ['a'], 'class': ['yc']}])]), 
         'categories': {'find_all': [{'tag': ['a'], 'href': re.compile(r'/categoria/')}]},
         'search': {'find_all': [{'tag': ['a'], 'class': ['yc']}]}, 
         'get_language': {}, 
         'get_language_rgx': '', 
         'get_quality': {}, 
         'get_quality_rgx': '', 
         'next_page': {}, 
         'next_page_rgx': [[r'\/page\/\d+', '/page/%s/']], 
         'last_page': dict([('find', [{'tag': ['nav'], 'class': ['pager']}]), 
                            ('find_all', [{'tag': ['a'], '@POS': [-2], 
                                           '@ARG': 'href', '@TEXT': r'(?:/|=)(\d+)'}])]), 
         'year': {}, 
         'season_episode': {}, 
         'seasons': dict([('find', [{'tag': ['nav'], 'class': ['seasons']}]), 
                          ('find_all', [{'tag': ['a']}])]),
         'season_num': {},
         'seasons_search_num_rgx': '', 
         'seasons_search_qty_rgx': '', 
         'season_url': host, 
         'episode_url': '%sepisodio/%s-%sx%s', 
         'episodes': {'find_all': [{'tag': ['a'], 'class': ['ep']}]},
         # 'episodes': dict([('find', [{'tag': ['div'], 'id': ['seasons']}]), 
                           # ('find_all', [{'tag': ['div'], 'class': ['se-c']}])]),
         'episode_num': [], 
         'episode_clean': [], 
         'plot': {}, 
         'findvideos': dict([('find', [{'tag': ['div'], 'class': ['player']}]),
                             ('find_all', [{'tag': ['div'], 'class': ['facade']}])]),
         'title_clean': [['(?i)TV|Online|(4k-hdr)|(fullbluray)|4k| - 4k|(3d)|miniserie|\s*\(\d{4}\)', ''],
                         ['[\(|\[]\s*[\)|\]]', '']],
         'quality_clean': [['(?i)proper|unrated|directors|cut|repack|internal|real|extended|masted|docu|super|duper|amzn|uncensored|hulu', '']],
         'language_clean': [], 
         'url_replace': [], 
         'controls': {'duplicates': [], 'min_temp': False, 'url_base64': False, 'add_video_to_videolibrary': True, 'cnt_tot': 24, 
                      'get_lang': False, 'reverse': False, 'videolab_status': True, 'tmdb_extended_info': True, 'seasons_search': False, 
                      'IDIOMAS_TMDB': {0: 'es', 1: 'en', 2: 'es'}}, 
         'timeout': timeout}
AlfaChannel = DictionaryAllChannel(host, movie_path=movie_path, tv_path=tv_path, canonical=canonical, finds=finds, 
                                   idiomas=IDIOMAS, language=language, list_language=list_language, list_servers=list_servers, 
                                   list_quality_movies=list_quality_movies, list_quality_tvshow=list_quality_tvshow, 
                                   channel=canonical['channel'], actualizar_titulos=True, url_replace=url_replace, debug=debug)


def mainlist(item):
    logger.info()
    
    autoplay.init(item.channel, list_servers, list_quality)
    
    itemlist = list()
    
    # itemlist.append(Item(channel=item.channel, title='Últimos Episodios', url=alfa_urlparse.build_url(host, 'episodio/'), action='list_all',
                         # thumbnail=get_thumb('new episodes', auto=True), c_type='episodios'))
    
    itemlist.append(Item(channel=item.channel, title='Series', url=alfa_urlparse.urljoin(host, tv_path), action='list_all',
                         thumbnail=get_thumb('tvshows', auto=True), c_type='series'))
    
    itemlist.append(Item(channel=item.channel, title='Peliculas', url=alfa_urlparse.urljoin(host, movie_path), action='list_all',
                         thumbnail=get_thumb('movies', auto=True), c_type='peliculas'))
    
    # itemlist.append(Item(channel=item.channel, title='Castellano', url=alfa_urlparse.build_url(host, 'idioma/castellano/'), action='list_all',
                         # thumbnail=get_thumb('cast', auto=True), c_type='peliculas', extra="CAST"))
    
    # itemlist.append(Item(channel=item.channel, title='Latino', url=alfa_urlparse.build_url(host, 'idioma/latino/'), action='list_all',
                         # thumbnail=get_thumb('latino', auto=True), c_type='peliculas', extra="LAT"))
    
    # itemlist.append(Item(channel=item.channel, title='Subtitulado', url=alfa_urlparse.build_url(host, 'idioma/subtitulado/'), action='list_all',
                         # thumbnail=get_thumb('vose', auto=True), c_type='peliculas', extra="VOSE"))
    
    itemlist.append(Item(channel=item.channel, title='Géneros', action='section', url=host,
                         thumbnail=get_thumb('genres', auto=True), c_type='peliculas'))
    
    itemlist.append(Item(channel=item.channel, title="Año", action="anno", url=host, 
                         thumbnail=get_thumb('year', auto=True), extra='generos'))
    
    itemlist.append(Item(channel=item.channel, title="Buscar...", action="search", url=host,
                         thumbnail=get_thumb("search", auto=True)))
    
    itemlist = filtertools.show_option(itemlist, item.channel, list_language, list_quality_tvshow, list_quality_movies)
    
    autoplay.show_option(item.channel, itemlist)
    
    return itemlist


def section(item):
    logger.info()
    
    itemlist = AlfaChannel.section(item, **kwargs)
    return [i for i in itemlist if "Porno" not in i.title]


def anno(item):
    logger.info()
    from datetime import datetime
    
    itemlist = []
    
    now = datetime.now()
    year = int(now.year)
    while year >= 1957:
        itemlist.append(item.clone(title="%s" %year, action="list_all", url= '%sfecha-estreno/%s/page/1/' %(host,year) ))
        year -= 1
    
    return itemlist

def list_all(item):
    logger.info()
    
    return AlfaChannel.list_all(item, matches_post=list_all_matches, **kwargs)


def _caratula_de(elem):
    """Carátula de una tarjeta del listado. Hay fichas sin imagen (`span.ph` de relleno)."""
    
    imagen = elem.find("img")
    if not imagen:
        return ''
    
    return imagen.get('data-src', '') or imagen.get('src', '')


def _anio_de(elem):
    """Año de la tarjeta: dentro de `span.yc-m` el primer `span` es el año y el segundo la duración."""
    
    metadatos = elem.find("span", class_="yc-m")
    if not metadatos:
        return '-'
    
    anio = metadatos.find("span")
    if anio:
        return anio.get_text(strip=True)
    
    return metadatos.get_text(strip=True) or '-'


def list_all_matches(item, matches_int, **AHkwargs):
    logger.info()
    matches = []
    findS = AHkwargs.get('finds', finds)
    
    for elem in matches_int:
        elem_json = {}
        #logger.error(elem)
        
        try:
            plus18 = elem.find("a", text="Peliculas Porno +18")
            if plus18:
                continue
            
            if item.c_type == 'search':
                elem_json['url'] = elem.get('href', '')
                elem_json['title'] = elem.find("span", class_="yc-t").get_text(strip=True)
                elem_json['thumbnail'] = _caratula_de(elem)
                elem_json['year'] = _anio_de(elem)
                elem_json['mediatype'] = 'tvshow' if "serie" in elem_json['url'] and not "pelicula" in elem_json['url'] else 'movie'
            
            else:
                if item.c_type == 'episodios':
                    sxe = elem.find("span", class_="b").getText(strip=True)
                    try:
                        season, episode = scrapertools.find_single_match(sxe, '(\d+)x(\d+)')
                        elem_json['season'] = int(season)
                        elem_json['episode'] = int(episode)
                    except Exception:
                        elem_json['season'] = 1
                        elem_json['episode'] = 1
                    elem_json['mediatype'] = 'episode'
                    elem_json['title'] = "%s - %s" % (sxe, elem.find("span", class_="c").getText(strip=True))
                else:
                    elem_json['title'] = elem.find("span", class_="yc-t").get_text(strip=True)
                
                elem_json['url'] = elem['href']
                if not elem_json.get('mediatype'):
                    elem_json['mediatype'] = 'tvshow' if "serie" in elem_json['url'] and not "pelicula" in elem_json['url'] else 'movie'
                elem_json['thumbnail'] = _caratula_de(elem)
                elem_json['year'] = _anio_de(elem)
            
            qlty = elem.find("span", class_="quality")
            if qlty:
                elem_json['quality'] = qlty.getText(strip=True)
            langs = elem.find("div", class_="idi")
            if langs:
                elem_json['language'] = get_languages(langs.find_all("img"))
            plot = elem.find("span", class_="yc-o") or elem.find("div", class_=["texto", "contenido"])
            if plot: 
                elem_json['plot'] = plot.get_text(strip=True)
            
            elem_json['context'] = autoplay.context
            
            elem_json['extra'] = item.extra
        
        except Exception:
            logger.error(elem)
            logger.error(traceback.format_exc())
            continue
        
        if not elem_json['url']: continue
        
        matches.append(elem_json.copy())
    
    return matches


def seasons(item):
    logger.info()
    
    # return AlfaChannel.seasons(item, **kwargs)
    return AlfaChannel.seasons(item, matches_post=seasons_matches, **kwargs)


def seasons_matches(item, matches_int, **AHkwargs):
    logger.info()
    
    matches = []
    findS = AHkwargs.get('finds', finds)
    
    for elem in matches_int:
        elem_json = {}
        # logger.error(elem)
        
        try:
            url = elem['href']
            elem_json['season'] = scrapertools.find_single_match(url, '-temporada-(\d+)')
            elem_json['title'] = "Temporada %s" %elem_json['season']
            elem_json['url'] = alfa_urlparse.urljoin(host, url)
        
        except Exception:
            logger.error(elem)
            logger.error(traceback.format_exc())
            continue
        
        if not elem_json.get('url', ''): 
            continue
        
        matches.append(elem_json.copy())
        logger.info(matches, True)
    return matches


def episodios(item):
    logger.info()
    
    itemlist = []
    
    templist = seasons(item)
    
    for tempitem in templist:
        itemlist += episodesxseason(tempitem)
    
    return itemlist

def episodesxseason(item):
    logger.info()
    
    return AlfaChannel.episodes(item, matches_post=episodesxseason_matches, **kwargs)


def episodesxseason_matches(item, matches_int, **AHkwargs):
    logger.info()
    
    matches = []
    kwargs['matches_post_get_video_options'] = findvideos_matches
    findS = AHkwargs.get('finds', finds)
    
    for elem in matches_int:
        elem_json = {}
        # logger.error(elem)
        
        try:
            elem_json['url'] = elem.get('href', '')
            elem_json['episode'] = elem.find('b', class_='ep-n').get_text(strip=True)
            elem_json['thumbnail'] = elem.find("img").get('src', '')
        
        except Exception:
            logger.error(elem)
            logger.error(traceback.format_exc())
            continue
        
        if not elem_json.get('url', ''): continue
        
        matches.append(elem_json.copy())
    
    return matches


def findvideos(item):
    logger.info()
    
    kwargs['matches_post_episodes'] = episodesxseason_matches
    
    return AlfaChannel.get_video_options(item, item.url, data='', matches_post=findvideos_matches, 
                                         postprocess=findvideos_postprocess,
                                         verify_links=False, findvideos_proc=True, **kwargs)


def findvideos_matches(item, matches_int, langs, response, **AHkwargs):
    """El tema nuevo ya no usa el `doo_player_ajax` de DooPlay.

    Cada `<div class="facade" data-embed="...">` lleva el iframe del reproductor ya escapado
    (`&lt;iframe ... src="..." data-pass="..."&gt;`) y un `data-pass` con el pase del título. Con ese
    pase se pide la lista de servidores (`/servers`) y se entrega la url `/video` de cada uno; el
    conector `moviemaster` es el que sigue la redirección al master HLS. Sin el pase, `/servers`
    contesta 401 `pass_required`.
    """
    logger.info()
    matches = []
    
    reproductor = None
    for elem in matches_int:
        reproductor = _datos_del_reproductor(elem.get('data-embed', ''), item.url)
        if reproductor:
            break
    
    if not reproductor:
        logger.error('tubeonline: la ficha no trae reproductor con pase')
        return matches, langs
    
    vistos = set()
    for servidor in _servidores_del_reproductor(reproductor, item):
        try:
            url = servidor.get('video', '')
            if not url or url in vistos:
                continue
            vistos.add(url)
            
            idioma = (servidor.get('lang') or reproductor['lang'] or '').strip()
            elem_json = {'url': url + _sufijo_de_cabeceras(), 
                         'server': 'moviemaster',
                         'language': [IDIOMAS.get(idioma.lower(), 'VOSE')],
                         'quality': 'HD',
                         'servidor': servidor.get('name', '')}
        
        except Exception:
            logger.error(traceback.format_exc())
            continue
        
        matches.append(elem_json.copy())
    
    return matches, langs


def findvideos_postprocess(elem, new_item, item, **AHkwargs):
    """Añade el nombre del servidor del sitio: si no, todos los enlaces se llaman igual."""
    
    nombre = elem.get('servidor', '')
    if nombre:
        new_item.title = '%s [COLOR grey]%s[/COLOR]' % (new_item.title, nombre)
    
    return new_item


def _sufijo_de_cabeceras():
    """Cabeceras que el conector `moviemaster` tiene que mandar al API.

    El `/video` está atado a la web que pidió el pase: con el `Referer` de otro canal contesta
    403 `sesión no coincide`. El conector pone las suyas por defecto y respeta las que vengan en la
    url detrás de `|`, así que el sitio se las pasa aquí.
    """
    
    return '|Referer=%s&Origin=%s' % (host, host.rstrip('/'))


def _datos_del_reproductor(embed, pagina):
    """Desescapa el iframe de la ficha y devuelve (url del reproductor, pase, tmdb, tipo, temporada, capítulo)."""
    
    if not embed:
        return None
    
    iframe = embed.replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"') \
                  .replace('&#39;', "'").replace('&amp;', '&')
    
    src = scrapertools.find_single_match(iframe, r'src="([^"]+)"')
    pass_url = scrapertools.find_single_match(iframe, r'data-pass="([^"]+)"')
    if not src or not pass_url or 'youtube' in src:
        return None
    
    coincidencia = re.search(r'/embed/(movie|tv)/(\d+)(?:/(\d+)/(\d+))?', src)
    if not coincidencia:
        return None
    tipo, tmdb, temporada, capitulo = coincidencia.groups()
    
    return {'embed': src, 
            'pass': alfa_urlparse.urljoin(pagina, pass_url), 
            'api': alfa_urlparse.urljoin(src, '/').rstrip('/'), 
            'tmdb': tmdb, 'type': tipo, 'season': temporada or '', 'episode': capitulo or '', 
            'lang': scrapertools.find_single_match(src, r'[?&]lang=([A-Za-z]+)')}


def _servidores_del_reproductor(reproductor, item):
    """Pide el pase del título y, con él, la lista de servidores del API del reproductor."""
    
    respuesta = AlfaChannel.httptools.downloadpage(reproductor['pass'], headers={'Referer': item.url}, 
                                                  timeout=timeout)
    pase = (respuesta.json or {}).get('pass', '')
    if not pase:
        logger.error('tubeonline: el reproductor no entrega pase (%s)' % respuesta.code)
        return []
    
    consulta = 'tmdb=%s&type=%s' % (reproductor['tmdb'], reproductor['type'])
    if reproductor['type'] == 'tv':
        consulta += '&season=%s&episode=%s' % (reproductor['season'] or 1, reproductor['episode'] or 1)
    consulta += '&pass=' + AlfaChannel.do_quote(pase, safe='', plus=False)
    
    # El API comprueba el origen: con el `Referer` del embed contesta 403 `origin_mismatch`.
    # Tiene que ir el de la ficha del canal.
    respuesta = AlfaChannel.httptools.downloadpage('%s/servers?%s' % (reproductor['api'], consulta), 
                                                  headers={'Referer': item.url, 
                                                           'Accept': 'application/json'}, 
                                                  timeout=timeout)
    servidores = (respuesta.json or {}).get('servers') or []
    if not servidores:
        logger.error('tubeonline: el API no da servidores (%s)' % respuesta.code)
    
    return servidores


def actualizar_titulos(item):
    logger.info()
    #Llamamos al método que actualiza el título con tmdb.find_and_set_infoLabels
    
    return AlfaChannel.do_actualizar_titulos(item)


def search(item, texto, **AHkwargs):
    logger.info()
    kwargs.update(AHkwargs)
    
    try:
        _url_query_texto = texto
        texto = AlfaChannel.do_quote(texto, '', plus=True)
        item.url = alfa_urlparse.build_url(host, 'search', query=[('q', _url_query_texto)])
        
        if texto:
            item.c_type = 'search'
            item.texto = texto
            return list_all(item)
        else:
            return []
    
    # Se captura la excepción, para no interrumpir al buscador global si un canal falla
    except Exception:
        for line in sys.exc_info():
            logger.error("%s" % line)
        return []


def newest(categoria, **AHkwargs):
    logger.info()
    kwargs.update(AHkwargs)
    
    logger.debug("AQUI HAY NIVEL " + categoria)
    
    itemlist = []
    item = Item()
    
    item.title = "newest"
    item.category_new = "newest"
    item.channel = canonical['channel']
    
    try:
        if categoria == 'series':
            item.url = alfa_urlparse.build_url(host, 'episodio/')
            item.c_type = 'episodios'
            item.action = "list_all"
            itemlist = list_all(item)
        
        if len(itemlist) > 0 and ">> Página siguiente" in itemlist[-1].title:
            itemlist.pop()
    
    # Se captura la excepción, para no interrumpir al canal novedades si un canal falla
    except Exception:
        for line in sys.exc_info():
            logger.error("{0}".format(line))
        logger.error(traceback.format_exc())
        return []
    
    return itemlist


def get_languages(elems):
    langs = list()
    for elem in elems:
        lang = scrapertools.find_single_match(elem["src"].strip(), r'/([^/]+).png$')
        if lang:
            langs.append(IDIOMAS.get(lang, lang))
    return langs