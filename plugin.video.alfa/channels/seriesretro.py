# -*- coding: utf-8 -*-
# -*- Channel SeriesRetro -*-
# -*- Created for Alfa Addon -*-
# -*- By the Alfa Development Group -*-

import json
import re
import sys

from core import urlparse as alfa_urlparse
from modules import filtertools
from core import httptools
from core import scrapertools
from core import servertools
from core.item import Item
from core import tmdb
from modules import autoplay
from platformcode import config, logger
from channelselector import get_thumb

list_idiomas = ['LAT']
list_servers = ['clipwatching', 'videoapp', 'voe']
list_quality = []

canonical = {
             'channel': 'seriesretro',
             'host': config.get_setting("current_host", 'seriesretro', default=''),
             'host_alt': ["https://seriesretro.com/"],
             'host_black_list': [],
             'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 1,
             'CF': False, 'CF_test': False, 'alfa_s': True,
             # Algunos ISP redirigen seriesretro.com por DNS al servidor de bloqueo.
             # Con forced_proxy el proxy de Alfa se usa desde la primera petición; con
             # forced_proxy_ifnot_assistant/forced_proxy_opt el 404 no se reintenta.
             'forced_proxy': 'ProxyWeb:croxyproxy.com'
            }
host = canonical['host'] or canonical['host_alt'][0]

# La web usa una API JSON (https://seriesretro.com/api/rest):
# /listing?post_type=tvshows&page=4&genres=&years=&order=latest
# /single?post_name=<slug>&post_type=tvshows
# /episodes?post_id=<id de la serie>
# /player?post_id=<id del episodio>
# /search?post_type=tvshows&query=<texto>

def get_source(url, json=False, soup=False, timeout=30):
    logger.info()

    data = httptools.downloadpage(url, canonical=canonical, timeout=timeout, soup=soup)

    if json:
        return data.json
    if soup:
        return data.soup
    return data.data


def _api_url(endpoint, **params):
    query = alfa_urlparse.urlencode(params) if params else ''
    return alfa_urlparse.build_url(host, 'api/rest/%s' % endpoint, query=query)


def _listing_url(genres='', years='', order='latest', page=1, post_type='tvshows'):
    return _api_url('listing', post_type=post_type, genres=genres, years=years,
                    order=order, page=page)


def _image_url(path):
    if not path:
        return ''
    if path.startswith('http://') or path.startswith('https://'):
        return path
    return '%s/wp-content/uploads%s' % (host.rstrip('/'), path if path.startswith('/') else '/' + path)


def _serie_url(slug):
    if not slug:
        return host
    return alfa_urlparse.urljoin(host, 'series/%s/' % alfa_urlparse.quote(slug))


def _episode_url(slug):
    if not slug:
        return host
    return alfa_urlparse.urljoin(host, 'episodio/%s/' % alfa_urlparse.quote(slug))


def _post_item(post, channel):
    title = post.get('title') or ''
    slug = post.get('slug') or ''
    images = post.get('images') or {}
    if not isinstance(images, dict):
        images = {}
    year = (post.get('release_date') or '')[:4]
    try:
        year = int(year)
    except Exception:
        pass

    info = {
        'year': year,
        'plot': post.get('overview') or '',
        'rating': post.get('rating') or '',
    }
    if post.get('original_title'):
        info['original_title'] = post.get('original_title')

    return Item(
        channel=channel,
        action='seasons',
        title=title,
        url=_serie_url(slug),
        thumbnail=_image_url(images.get('poster')),
        fanart=_image_url(images.get('backdrop')),
        contentSerieName=title,
        contentType='tvshow',
        infoLabels=info,
        _id=post.get('_id'),
    )


def _get_posts(url):
    data = get_source(url, json=True)
    if not isinstance(data, dict):
        return [], {}
    data = data.get('data') or {}
    if not isinstance(data, dict):
        return [], {}
    return data.get('posts') or [], data.get('pagination') or {}


def _get_episodes(serie_id):
    if not serie_id:
        return []
    data = get_source(_api_url('episodes', post_id=serie_id), json=True)
    if not isinstance(data, dict):
        return []
    episodes = data.get('data') or []
    return episodes if isinstance(episodes, list) else []


def _serie_id(item):
    serie_id = getattr(item, '_id', None)
    if serie_id:
        return str(serie_id)

    url = item.url or ''
    match = re.search(r'[?&]post_id=(\d+)', url)
    if match:
        return match.group(1)

    match = re.search(r'/(?:series|serie)/([^/?#]+)', url)
    slug = match.group(1) if match else url.rstrip('/').split('/')[-1].split('?')[0]
    if not slug:
        return ''

    data = get_source(_api_url('single', post_name=slug, post_type='tvshows'), json=True)
    data = data.get('data') if isinstance(data, dict) else {}
    if not isinstance(data, dict):
        return ''
    return str(data.get('_id') or '')


def _episode_id(item):
    episode_id = getattr(item, '_id', None)
    if episode_id:
        return str(episode_id)

    url = item.url or ''
    match = re.search(r'[?&]post_id=(\d+)', url)
    if match:
        return match.group(1)

    match = re.search(r'/(?:episode|episodio)/([^/?#]+)', url)
    slug = match.group(1) if match else url.rstrip('/').split('/')[-1].split('?')[0]
    if not slug:
        return ''

    data = get_source(_api_url('single', post_name=slug, post_type='episodes'), json=True)
    data = data.get('data') if isinstance(data, dict) else {}
    if not isinstance(data, dict):
        return ''
    episode = data.get('episode') or {}
    if not isinstance(episode, dict):
        return ''
    return str(episode.get('_id') or '')


def _generos_from_html(html):
    match = re.search(r'genres\s*:\s*(\{.*?\})\s*,\s*years\s*:', html or '', re.DOTALL)
    if not match:
        return []

    try:
        genres = json.loads(match.group(1))
    except Exception:
        logger.error('No se han podido leer los géneros de la web')
        return []

    result = []
    for genre_id, data in genres.items():
        if not isinstance(data, dict):
            continue
        name = scrapertools.unescape(data.get('name') or '')
        if name:
            result.append((genre_id, name))
    result.sort(key=lambda x: x[1].lower())
    return result


def mainlist(item):
    logger.info()
    itemlist = list()

    autoplay.init(item.channel, list_servers, list_quality)

    itemlist.append(
        Item(
            action='list_all',
            channel=item.channel,
            thumbnail=get_thumb("All", auto=True),
            title="Todas",
            url=_listing_url(),
        )
    )

    itemlist.append(
        Item(
            action='list_all',
            channel=item.channel,
            thumbnail=get_thumb("animacion", auto=True),
            title="Animación",
            url=_listing_url(genres='71'),  # 71 = Animación en la web
        )
    )

    itemlist.append(
        Item(
            action='list_all',
            channel=item.channel,
            thumbnail=get_thumb("updated", auto=True),
            title="Actualizadas",
            url=_listing_url(order='modified'),
        )
    )

    itemlist.append(
        Item(
            action='section',
            channel=item.channel,
            thumbnail=get_thumb("genres", auto=True),
            title="Generos",
            url=host,
        )
    )

    itemlist.append(
        Item(
            action='search',
            channel=item.channel,
            thumbnail=get_thumb("search", auto=True),
            title="Buscar...",
        )
    )

    autoplay.show_option(item.channel, itemlist)

    return itemlist


def list_all(item):
    logger.info()
    itemlist = list()

    posts, pagination = _get_posts(item.url)
    for post in posts:
        if isinstance(post, dict):
            itemlist.append(_post_item(post, item.channel))

    tmdb.set_infoLabels_itemlist(itemlist, True)

    try:
        current_page = int(pagination.get('current_page') or 1)
        last_page = int(pagination.get('last_page') or current_page)
        if current_page < last_page:
            itemlist.append(
                Item(
                    channel=item.channel,
                    title="Siguiente >>",
                    url=alfa_urlparse.update_query(item.url, page=current_page + 1),
                    action='list_all',
                )
            )
    except Exception:
        logger.error('No se ha podido calcular la página siguiente')

    return itemlist


def section(item):
    logger.info()
    itemlist = list()

    if item.title == "Generos":
        html = get_source(item.url)
        for genre_id, name in _generos_from_html(html):
            itemlist.append(
                Item(
                    action='list_all',
                    channel=item.channel,
                    title=name,
                    url=_listing_url(genres=genre_id),
                )
            )

    return itemlist


def seasons(item):
    logger.info()
    itemlist = list()

    serie_id = _serie_id(item)
    episodes = _get_episodes(serie_id)
    if not episodes:
        return itemlist

    seasons_list = sorted(set(int(ep.get('season_number') or 0) for ep in episodes if isinstance(ep, dict)))
    infoLabels = item.infoLabels
    titulo_serie = item.contentSerieName or item.title

    for season in seasons_list:
        season_labels = dict(infoLabels)
        season_labels['season'] = season
        itemlist.append(
            Item(
                action='episodesxseason',
                channel=item.channel,
                infoLabels=season_labels,
                contentSerieName=titulo_serie,
                contentType='season',
                title="Temporada %s" % season,
                url=item.url,
                _id=serie_id,
            )
        )

    tmdb.set_infoLabels_itemlist(itemlist, True)

    if config.get_videolibrary_support() and len(itemlist) > 0 and not (item.videolibrary or item.extra):
        itemlist.append(
            Item(
                action="add_serie_to_library",
                channel=item.channel,
                contentType="tvshow",
                contentSerieName=titulo_serie,
                extra="episodios",
                title='[COLOR yellow]Añadir esta serie a la videoteca[/COLOR]',
                url=item.url,
                _id=serie_id,
            )
        )

    return itemlist


def episodios(item):
    logger.info()
    itemlist = list()

    for tempitem in seasons(item):
        if tempitem.action == 'episodesxseason':
            itemlist += episodesxseason(tempitem)

    return itemlist


def episodesxseason(item):
    logger.info()
    itemlist = list()

    infoLabels = item.infoLabels
    season = infoLabels.get('season')
    if season is None:
        season = item.contentSeason
    try:
        season = int(season)
    except Exception:
        season = 0

    try:
        episode_items = [
            ep for ep in _get_episodes(_serie_id(item))
            if isinstance(ep, dict) and int(ep.get('season_number') or 0) == season
        ]
    except Exception:
        episode_items = []

    titulo_serie = item.contentSerieName or item.title

    for ep in episode_items:
        try:
            episode_number = int(ep.get('episode_number') or 0)
        except Exception:
            continue

        episode_labels = dict(infoLabels)
        episode_labels['season'] = season
        episode_labels['episode'] = episode_number
        episode_labels['plot'] = ep.get('overview') or infoLabels.get('plot') or ''
        if ep.get('vote_average'):
            episode_labels['rating'] = ep.get('vote_average')

        still_path = ep.get('still_path') or ''
        thumbnail = 'https://image.tmdb.org/t/p/original' + still_path \
            if still_path.startswith('/') else still_path

        title = "%sx%s - %s" % (season, episode_number, ep.get('title') or '')
        itemlist.append(
            Item(
                action='findvideos',
                channel=item.channel,
                infoLabels=episode_labels,
                contentSerieName=titulo_serie,
                contentEpisodeTitle=ep.get('title') or '',
                contentType='episode',
                thumbnail=thumbnail,
                title=title,
                url=_episode_url(ep.get('slug') or ''),
                _id=ep.get('_id'),
            )
        )

    itemlist.sort(key=lambda x: int(x.contentEpisodeNumber or 0))
    tmdb.set_infoLabels_itemlist(itemlist, True)

    return itemlist


def findvideos(item):
    logger.info()
    itemlist = list()

    infoLabels = item.infoLabels
    episode_id = _episode_id(item)
    if not episode_id:
        return itemlist

    data = get_source(_api_url('player', post_id=episode_id), json=True)
    sources = data.get('data') if isinstance(data, dict) else []
    if not isinstance(sources, list):
        sources = []

    vistos = set()
    for source in sources:
        if not isinstance(source, dict):
            continue

        url = scrapertools.unescape(source.get('url') or '').strip()
        if not url or url in vistos:
            continue
        vistos.add(url)

        itemlist.append(
            Item(
                action='play',
                channel=item.channel,
                infoLabels=infoLabels,
                language='LAT',
                title="%s",
                url=url,
                quality=source.get('quality') or '',
            )
        )

    itemlist = servertools.get_servers_itemlist(
        itemlist,
        lambda i: "%s%s" % (i.server.capitalize(), (" [%s]" % i.quality) if i.quality else "")
    )

    # Requerido para FilterTools
    itemlist = filtertools.get_links(itemlist, item, list_idiomas, list_quality)

    # Requerido para AutoPlay
    autoplay.start(itemlist, item)

    if item.contentType != "episode":
        if config.get_videolibrary_support() and len(itemlist) > 0 and (not item.videolibrary or item.extra != 'findvideos'):
            itemlist.append(
                Item(
                    action="add_pelicula_to_library",
                    contentTitle=item.contentTitle,
                    channel=item.channel,
                    extra="findvideos",
                    title='[COLOR yellow]Añadir esta pelicula a la videoteca[/COLOR]',
                    url=item.url
                )
            )

    return itemlist


def search(item, texto):
    logger.info()

    try:
        texto = texto.strip()
        if not texto:
            return []

        item.url = _api_url('search', post_type='tvshows', query=texto, page=1)
        return list_all(item)
    # Se captura la excepción, para no interrumpir al buscador global si un canal falla
    except Exception:
        for line in sys.exc_info():
            logger.error("%s" % line)
        return []
