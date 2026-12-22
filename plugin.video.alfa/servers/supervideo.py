# -*- coding: utf-8 -*-

from core import urlparse as alfa_urlparse
import ast
import base64
import random
import sys
import re
import time

import requests

from core import httptools
from core import scrapertools
from platformcode import config, logger
from lib import jsunpack
from core import urlparse

# kwargs = {'set_tls': False, 'set_tls_min': False, 'retries_cloudflare': 5, 'ignore_response_code': True, 'cf_assistant': False}
kwargs = {'set_tls': None, 'set_tls_min': False, 'retries_cloudflare': 6, 'ignore_response_code': True, 
          'timeout': 45, 'cf_assistant': False, 'CF_stat': True, 'CF': True}

host= "https://supervideo.cc"

def test_video_exists(page_url):
    logger.info("(page_url='%s')" % page_url)
    
    global data, response
    
    kwargs['headers'] = {
                         'Referer': alfa_urlparse.build_url(host, '/'),
                         'Origin': host,
                         # 'Content-Type': 'application/json;charset=UTF-8',
                         # 'Accept-Encoding': 'gzip, deflate, br, zstd',
                         # 'Sec-Fetch-Dest': 'empty',
                         # 'Sec-Fetch-Mode': 'cors',
                         # 'Sec-Fetch-Site': 'same-site',
                         # 'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64; rv:137.0) Gecko/20100101 Firefox/137.0'
                        }
    
    # page_url = httptools.downloadpage(page_url, follow_redirects=False).headers["location"]
    
    data = ""
    try:
        response = httptools.downloadpage(page_url, **kwargs)
        data = _texto(response)
    except Exception as e:
        logger.error("[supervideo] fallo al descargar la ficha: %s" % e)
    
    if _borrado(data):
        return False, "[supervideo] El fichero ha sido borrado"
    
    # La web (superplayer.ws) puede devolver un check de Cloudflare Turnstile en vez de la
    # ficha. Si la descarga directa cae en ese captcha se prueban los proxies de Alfa
    # (salir por otra IP suele devolver la ficha normal).
    if not _tiene_reproductor(data):
        logger.info("[supervideo] Sin reproductor en la ficha; probando con los proxies de Alfa")
        texto, proxy = _descargar_con_proxy(page_url, kwargs.get('headers') or {}, _tiene_reproductor)
        if texto:
            data = texto
            logger.info("[supervideo] Ficha obtenida con el proxy %s" % proxy)
        if _borrado(data):
            return False, "[supervideo] El fichero ha sido borrado"
        if not _tiene_reproductor(data):
            return False, "[supervideo] El reproductor no ha cargado (captcha de Cloudflare)"
    return True, ""


def _texto(response):
    data = getattr(response, 'data', '') or ''
    if isinstance(data, bytes):
        data = data.decode('utf-8', 'replace')
    return data


def _borrado(data):
    return ("File is no longer available as it expired or has been deleted" in data
            or "File Not Found" in data)


def _tiene_reproductor(data):
    return "eval(" in data


_USER_AGENT = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
               '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
_PROXY_PRESUPUESTO = 30


def _valor_setting(nombre):
    try:
        valor = config.get_setting(nombre)
    except Exception:
        return ''
    if valor is None:
        return ''
    if isinstance(valor, bytes):
        valor = valor.decode('utf-8', 'replace')
    if not isinstance(valor, str):
        return str(valor)
    if not valor:
        return ''
    if valor[:1] in ('[', '{', '"') or valor.strip().lower() in ('true', 'false'):
        return valor
    for _ in range(4):
        try:
            return base64.b64decode(valor).decode('utf-8')
        except Exception:
            valor += '='
    return valor


def _proxies_activos():
    try:
        valor = config.get_setting('proxy_active')
    except Exception:
        return True
    if valor is None or valor == '':
        return True
    if isinstance(valor, bool):
        return valor
    texto = _valor_setting('proxy_active')
    return str(texto).strip().lower() in ('true', '1', 'si', 'sí', 'yes')


def _proxies():
    if not _proxies_activos():
        return []
    lista = []
    texto = _valor_setting('proxy_CF_list') or _valor_setting('proxy_list')
    if texto:
        try:
            datos = ast.literal_eval(texto)
            if isinstance(datos, (list, tuple)):
                lista = [str(x).strip() for x in datos if x]
            elif isinstance(datos, str):
                lista = [datos.strip()]
        except Exception:
            pass
    if not lista:
        for nombre in ('proxy_CF_addr', 'proxy_addr'):
            texto = _valor_setting(nombre)
            if texto and texto.strip():
                lista = [texto.strip()]
                break
    salida = []
    for proxy in lista:
        if not proxy:
            continue
        if '://' not in proxy:
            proxy = 'http://' + proxy
        if proxy not in salida:
            salida.append(proxy)
    return salida


def _descargar_con_proxy(url, headers, validador):
    proxies = _proxies()
    if not proxies:
        return '', ''
    random.shuffle(proxies)
    cabeceras = {
        'User-Agent': _USER_AGENT,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8',
        'Accept-Language': 'es-ES,es;q=0.8,en-US;q=0.5,en;q=0.3',
    }
    cabeceras.update(headers or {})
    inicio = time.time()
    for proxy in proxies:
        if time.time() - inicio > _PROXY_PRESUPUESTO:
            break
        sesion = requests.Session()
        sesion.trust_env = False
        try:
            respuesta = sesion.get(url, headers=cabeceras,
                                   proxies={'http': proxy, 'https': proxy},
                                   timeout=(5, 12))
            texto = respuesta.text if respuesta.status_code == 200 else ''
            if texto and validador(texto):
                return texto, proxy
        except Exception as e:
            logger.info("[supervideo] proxy %s ha fallado: %s" % (proxy, str(e)[:100]))
        finally:
            sesion.close()
    return '', ''


def get_video_url(page_url, video_password):
    logger.info("(page_url='%s')" % page_url)
    video_urls = []
    
    global data, response
    
    try:
        pack = scrapertools.find_single_match(data, r"text/javascript['\"]?\s*>(eval.*?)\s*</script>")
        unpacked = jsunpack.unpack(pack)
        
        # m3u8_source = scrapertools.find_single_match(unpacked, '\{(?:file|"hls\d+"):"([^"]+)"\}')
        m3u8_source = scrapertools.find_single_match(unpacked, r'\{(?:file|"hls\d+"|src):"([^"]+)"')
        
        if not m3u8_source:
            return video_urls

        if "master.m3u8" in m3u8_source:
            response = httptools.downloadpage(m3u8_source, **kwargs)
            datos = response.data
            if sys.version_info[0] >= 3 and isinstance(datos, bytes):
                datos = "".join(chr(x) for x in bytes(datos))
            
            if not datos or "#EXTM3U" not in datos:
                cabeceras = {'Referer': u'{}/'.format(host), 'Origin': host}
                texto, _ = _descargar_con_proxy(m3u8_source, cabeceras,
                                                lambda t: "#EXTM3U" in t)
                if texto:
                    datos = texto
            
            if datos:
                matches_m3u8 = re.compile(r'#EXT-X-STREAM-INF.*?RESOLUTION=\d+x(\d*)[^\n]*\n([^\n]*)\n', re.DOTALL).findall(datos)
                ##matches_m3u8 = re.compile('#EXT-X-STREAM-INF\:[^\n]*\n([^\n]*)\n', re.DOTALL).findall(datos)
                for quality, url in matches_m3u8:
                    url =urlparse.urljoin(m3u8_source,url)
                    url = alfa_urlparse.add_url_headers(url, {'Referer': u'{}/'.format(u'{}'.format(host)), 'Origin': u'{}'.format(host)})
                    video_urls.append(['[supervideo] %sp' % quality, url])
        else:
            video_urls.append(['[supervideo] m3u', m3u8_source])

    except Exception as e:
        logger.error(e)
        unpacked = data
    return video_urls
