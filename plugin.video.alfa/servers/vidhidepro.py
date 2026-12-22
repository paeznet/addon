# -*- coding: utf-8 -*-
# --------------------------------------------------------
# Conector vidhide By Alfa development Group
# --------------------------------------------------------

from array import array
import binascii
import json as _json
import re
import time

from core import urlparse as alfa_urlparse
from core import httptools
from core import scrapertools
from platformcode import logger
from lib import jsunpack
from lib import jscrypto
from core import urlparse

video_urls = []

# forced_proxy_opt = 'ProxySSL'
# kwargs = {'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 5, 'forced_proxy_ifnot_assistant': forced_proxy_opt, 'ignore_response_code': True, 'cf_assistant': False}
kwargs = {'set_tls': True, 'set_tls_min': True, 'retries_cloudflare': 5, 'ignore_response_code': True, 'cf_assistant': False}

data = ''
response = None
_url_final = ''

# La ficha nueva de vidhide (vidhigh / filesunny) es una aplicacion JavaScript.
# El id de la ficha se cifra con AES-CBC y se pide a /api/stream/tracking; la
# respuesta llega en la cabecera x-tracking y se descifra con la misma clave.
# Los caracteres de las claves son los que publica el bundle /assets/index-*.js.
VIDHIGH_KEY_CHARS = [u"\U0001d54a", u"\U0001d53c", u"\U0001d56e", u"\U0001d681",
                     u"\U0001d53c", u"\U0001d683", u"\U0001d4da", u"\U0001d4d4",
                     u"\U0001d4e8", u"\U0001d7d9", u"\U0001d7da", u"\U0001d7db"]
VIDHIGH_SALT_CHARS = [u"\U0001f510", u"\U0001f5dd", u"\U0001f511", u"\U0001f6aa",
                      u"\U0001f6e1", u"\u26a1"]


def test_video_exists(page_url):
    global data, response, _url_final
    logger.info("(page_url='%s')" % page_url)

    kwargs.pop('headers', None)
    if "|Referer" in page_url or "|referer" in page_url:
        page_url, referer = page_url.split("|")
        referer = referer.replace('Referer=', '').replace('referer=', '')
        kwargs['headers'] = {'Referer': referer}

    # page_url = httptools.downloadpage(page_url, follow_redirects=False).headers["location"]
    response = httptools.downloadpage(page_url, **kwargs)

    data = _texto(response)
    _url_final = _url_final_de(page_url, response)

    if not getattr(response, 'sucess', True) or "Not Found" in data or "File was deleted" in data \
                           or "is no longer available" in data:
        return False, "[vidhide] El fichero no existe o ha sido borrado"
    return True, ""


def get_video_url(page_url, premium=False, user="", password="", video_password=""):
    logger.info("(page_url='%s')" % page_url)
    global data, _url_final
    video_urls = []

    if not data:
        ok, msg = test_video_exists(page_url)
        if not ok:
            return video_urls

    # Ficha nueva en JavaScript: resolver por la API cifrada de vidhigh.
    if _es_vidhigh(data):
        fuente = _resolver_vidhigh(_url_final or page_url, data)
        if fuente:
            video_urls.append(['[vidhide] m3u', fuente])
            return video_urls

    # Ficha clasica: eval -> jsunpack -> hlsN.m3u8
    enc_data = scrapertools.find_single_match(data, "text/javascript(?:'|\")>(eval.*?)</script>")
    if enc_data:
        try:
            dec_data = jsunpack.unpack(enc_data)
            m3u8_source = scrapertools.find_single_match(dec_data, r'"hls\d":"([^"]+?\.m3u8[^"]+)')
            if not m3u8_source:
                m3u8_source = scrapertools.find_single_match(dec_data, r'"(?:file|source|src)":"([^"]+)"')
            if m3u8_source:
                base = _url_final or page_url
                parsed = urlparse.urlparse(base)
                host = alfa_urlparse.urlunsplit((parsed.scheme or 'https', parsed.netloc, '', '', ''))
                m3u8_source = urlparse.urljoin(host, m3u8_source)
                video_urls.append(['[vidhide] m3u', m3u8_source])
        except Exception as e:
            logger.error(str(e))
    return video_urls


def _url_final_de(page_url, resp):
    for attr in ('url', 'canonical'):
        valor = getattr(resp, attr, '') or ''
        if valor:
            return valor
    return page_url


def _texto(resp):
    valor = getattr(resp, 'data', '') or ''
    if isinstance(valor, bytes):
        valor = valor.decode('utf-8', 'replace')
    return valor


def _es_vidhigh(pagina):
    pagina = pagina or ''
    return '__PRV_AH' in pagina or bool(re.search(r'/assets/index-[^"\']+\.js', pagina))


def _cabecera(resp, nombre):
    cabeceras = getattr(resp, 'headers', None) or {}
    try:
        for clave, valor in cabeceras.items():
            if str(clave).lower() == nombre.lower():
                return valor
    except Exception:
        pass
    return ''


def _clave_hex(chars):
    texto = ''.join('%x' % ord(c[0]) for c in chars)
    texto += '%x' % int(time.time() // 86400)
    return texto[:32].ljust(32, '0')


def _iv_hex(host, chars):
    texto = ''.join('%x' % ord(c[0]) for c in chars)
    texto += binascii.hexlify(host.encode('utf-8')).decode('ascii')
    if len(texto) > 32:
        return texto[:32]
    return texto.ljust(32, '0')


def _bloque_aes(aes, bloque, descifrar):
    valor = array('B', bloque)
    if descifrar:
        aes.decrypt_block(valor)
    else:
        aes.encrypt_block(valor)
    return bytes(valor)


def _pkcs7(datos):
    relleno = 16 - len(datos) % 16
    return datos + bytes([relleno]) * relleno


def _quitar_pkcs7(datos):
    relleno = datos[-1]
    if relleno < 1 or relleno > 16 or datos[-relleno:] != bytes([relleno]) * relleno:
        raise ValueError('bad padding')
    return datos[:-relleno]


def _aes_cbc_encrypt(texto, host, key_chars=None, salt_chars=None):
    key_chars = key_chars or VIDHIGH_KEY_CHARS
    salt_chars = salt_chars or VIDHIGH_SALT_CHARS
    aes = jscrypto.AES(binascii.unhexlify(_clave_hex(key_chars)))
    datos = _pkcs7(texto.encode('utf-8'))
    anterior = binascii.unhexlify(_iv_hex(host, salt_chars))
    salida = b''
    for i in range(0, len(datos), 16):
        bloque = bytes([a ^ b for a, b in zip(datos[i:i + 16], anterior)])
        anterior = _bloque_aes(aes, bloque, False)
        salida += anterior
    return binascii.hexlify(salida).decode('ascii')


def _aes_cbc_decrypt(hexa, host, key_chars=None, salt_chars=None):
    key_chars = key_chars or VIDHIGH_KEY_CHARS
    salt_chars = salt_chars or VIDHIGH_SALT_CHARS
    aes = jscrypto.AES(binascii.unhexlify(_clave_hex(key_chars)))
    datos = binascii.unhexlify(hexa)
    anterior = binascii.unhexlify(_iv_hex(host, salt_chars))
    salida = b''
    for i in range(0, len(datos), 16):
        ctext = datos[i:i + 16]
        bloque = _bloque_aes(aes, ctext, True)
        salida += bytes([a ^ b for a, b in zip(bloque, anterior)])
        anterior = ctext
    return _quitar_pkcs7(salida).decode('utf-8')


def _resolver_vidhigh(url_final, pagina):
    parsed = urlparse.urlparse(url_final or '')
    host = parsed.hostname
    slug = (parsed.path or '').rstrip('/').split('/')[-1]
    if not host or not slug:
        logger.error("[vidhide] url de vidhigh sin host o id: %s" % url_final)
        return ''

    cifrado = _aes_cbc_encrypt(slug, host)
    api = urlparse.urlunsplit(('https', host, '/api/stream/tracking',
                               'c=%s&transport=body' % cifrado, ''))
    opt = dict(kwargs)
    opt['headers'] = {'Referer': url_final, 'Origin': 'https://%s' % host,
                      'Accept': 'application/json, text/plain, */*'}
    resp = httptools.downloadpage(api, **opt)

    token = _cabecera(resp, 'x-tracking')
    if not token:
        cuerpo = _texto(resp)
        try:
            obj = _json.loads(cuerpo) if cuerpo else {}
        except Exception:
            obj = {}
        token = obj.get('tracking') if isinstance(obj, dict) else ''

    if not token:
        logger.error("[vidhide] la API de vidhigh no devolvio tracking (%s)" % _texto(resp)[:200])
        return ''

    try:
        claro = _aes_cbc_decrypt(token, host)
        obj = _json.loads(claro)
    except Exception:
        # Si el sitio cambia las claves, sacarlas del bundle /assets/index-*.js
        claves = _claves_desde_js(url_final, pagina)
        if not claves:
            logger.error("[vidhide] no se pudo descifrar la respuesta de vidhigh")
            return ''
        try:
            claro = _aes_cbc_decrypt(token, host, claves[0], claves[1])
            obj = _json.loads(claro)
        except Exception as e:
            logger.error("[vidhide] fallo al descifrar vidhigh: %s" % e)
            return ''

    stream = obj.get('stream') if isinstance(obj, dict) else None
    if stream is None and isinstance(obj, dict):
        stream = obj.get('data')
    return _primera_fuente(stream)


def _primera_fuente(stream):
    if isinstance(stream, dict):
        for clave in ('hls', 'tiktok', 'tiktok_alt', 'mp4', 'file', 'source', 'src', 'url'):
            valor = stream.get(clave)
            if isinstance(valor, str) and valor.startswith('http'):
                return valor
            if isinstance(valor, dict):
                for sub in ('file', 'source', 'src', 'url'):
                    if isinstance(valor.get(sub), str) and valor[sub].startswith('http'):
                        return valor[sub]
        for clave in ('sources', 'playlist', 'playlists'):
            valor = stream.get(clave)
            if isinstance(valor, list):
                for item in valor:
                    if isinstance(item, dict):
                        for sub in ('file', 'source', 'src', 'url'):
                            if isinstance(item.get(sub), str) and item[sub].startswith('http'):
                                return item[sub]
                    elif isinstance(item, str) and item.startswith('http'):
                        return item
        for valor in stream.values():
            if isinstance(valor, str) and valor.startswith('http') and ('m3u8' in valor or 'master' in valor):
                return valor
    elif isinstance(stream, list):
        for item in stream:
            fuente = _primera_fuente(item)
            if fuente:
                return fuente
    elif isinstance(stream, str) and stream.startswith('http'):
        return stream
    return ''


def _claves_desde_js(url_final, pagina):
    m = re.search(r'https?://[^"\']+/assets/index-[^"\']+\.js', pagina or '')
    if not m:
        m = re.search(r'/assets/index-[^"\']+\.js', pagina or '')
    if not m:
        return None
    js_url = urlparse.urljoin(url_final or '', m.group(0))
    opt = dict(kwargs)
    opt['headers'] = {'Referer': url_final}
    try:
        resp = httptools.downloadpage(js_url, **opt)
        js = _texto(resp)
    except Exception as e:
        logger.error("[vidhide] no se pudo descargar el bundle JS: %s" % e)
        return None
    mk = re.search(r'keyChars=\[(.*?)\]', js, re.S)
    ms = re.search(r'saltChars=\[(.*?)\]', js, re.S)
    if not mk or not ms:
        return None
    return _valores_js(mk.group(1)), _valores_js(ms.group(1))


def _valores_js(texto):
    valores = []
    for valor in re.findall(r'"((?:[^"\\]|\\.)*)"', texto):
        try:
            valores.append(_json.loads('"%s"' % valor))
        except Exception:
            valores.append(valor.replace('\\"', '"').replace('\\\\', '\\'))
    return valores
