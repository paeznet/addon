# -*- coding: utf-8 -*-
# --------------------------------------------------------
# FrameStream (framestream.cv) - utilidades compartidas
# --------------------------------------------------------
#
# El reproductor de FrameStream no entrega un HLS normal:
#
#   1. GET /hls/<slug> con cabeceras X-Stream-Token / X-Security-Token /
#      X-Internal-Player / X-Verified-Human-Token.
#      La respuesta es JSON cifrado (AES-256-CBC) en base64url. Dentro van
#      `_rs` (la clave de los segmentos) y `master_url`.
#   2. El master y la variante tambien son JSON cifrado; al descifrarlos se
#      obtiene el m3u8.
#   3. Los segmentos y el #EXT-X-MAP son PNG con un bloque `ENC1` pegado
#      despues del IEND. Ese bloque es AES-256-CBC con la clave `_rs`.
#
# por eso Kodi no puede leer las URLs remotas directamente: hay que
# descifrar las listas y cada segmento. Este modulo pone un proxy HTTP local
# (127.0.0.1) que hace ese trabajo sobre la marcha. El servicio de Alfa lo
# arranca al iniciar Kodi; si no estuviera, el conector lo arranca como
# respaldo.
#
# El proxy no guarda configuracion de sesion: la URL local lleva en el query
# la URL remota (base64url) y la clave `_rs` (hex). Asi el proceso del
# conector y el del servicio no necesitan compartir memoria.
# --------------------------------------------------------

import base64
import hashlib
import hmac
import json
import os
import random
import re
import string
import struct
import sys
import tempfile
import threading
import time
import traceback

try:
    import urllib.parse as urlparse
except ImportError:  # Kodi antiguo con Python 2
    import urlparse

try:
    from collections import OrderedDict
except ImportError:
    OrderedDict = dict

try:
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
except ImportError:  # Python 2
    from BaseHTTPServer import BaseHTTPRequestHandler, HTTPServer as ThreadingHTTPServer

try:
    import ipaddress
except ImportError:
    ipaddress = None

import requests

from platformcode import config, logger

# Kodi 21 trae Cryptodome en su propio Python; lib/Crypto es el respaldo de
# Alfa para instalaciones antiguas. pyaes (dependencia obligatoria del addon)
# es el ultimo recurso: es puro Python y lento, pero siempre esta.
#
# OJO: Alfa llama a patch.fix_path(), que quita del sys.path las rutas que
# acaban en "packages" (entre ellas system/Python/Lib/site-packages, donde
# vive Cryptodome). Por eso se deshace el parche solo durante la importacion,
# igual que hace lib/crylink.py.
_AES = None
_AES_MOTOR = ''
_pyaes = None


def _carga_aes():
    global _AES, _AES_MOTOR, _pyaes

    anterior = sys.path
    try:
        import patch as _patch
    except Exception:
        _patch = None

    try:
        if _patch is not None:
            _patch.unfix_path()
        from Cryptodome.Cipher import AES as _modulo
        _AES = _modulo
        _AES_MOTOR = 'Cryptodome'
        return
    except Exception:
        pass
    finally:
        sys.path = anterior

    try:
        from lib.Crypto.Cipher import AES as _modulo
        _AES = _modulo
        _AES_MOTOR = 'Crypto'
        return
    except Exception:
        pass

    try:
        import pyaes as _modulo
        _pyaes = _modulo
        _AES_MOTOR = 'pyaes'
    except Exception:
        _pyaes = None


_carga_aes()

try:
    requests.packages.urllib3.disable_warnings()
except Exception:
    pass

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36")

PNG_SIG = b'\x89PNG\r\n\x1a\n'
ENC_PREFIX = b'ENC1'
POW_SALT = 'streaming_embed_pow_salt'
HUMAN_FILE = 'framestream_human.json'
PORT_FILE = 'framestream.port'

CACHE_MAX = 12
CABECERAS_CDN = {'User-Agent': UA, 'Accept': '*/*'}

_PUERTO = []
_SERVIDOR = None
_SERVIDOR_LOCK = threading.Lock()
_CACHE = OrderedDict()
_CACHE_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# claves y descifrado
# ---------------------------------------------------------------------------
def _xor(texto, valor):
    """Devuelve bytes: cada byte de `texto` xor `valor`."""
    if not isinstance(texto, bytes):
        texto = texto.encode('utf-8')
    return bytes(bytearray([b ^ valor for b in bytearray(texto)]))


def material_claves():
    """Clave que usan tanto el HMAC del token como el AES de las respuestas."""
    return (_xor('X0*7c9_S~5', 0x13)
            + _xor('B2a6kLd8g.', 0x13)
            + _xor('k?Pigo{I]OanVNt(U)z0X.y,^-', 0x12))


def _texto(dato):
    if isinstance(dato, bytes):
        return dato.decode('utf-8', 'replace')
    return dato or ''


def _b64u_decodifica(texto):
    texto = _texto(texto).strip().replace('-', '+').replace('_', '/')
    if not texto:
        return b''
    texto += '=' * (-len(texto) % 4)
    return base64.b64decode(texto)


def _b64u_codifica(dato):
    if not isinstance(dato, bytes):
        dato = dato.encode('utf-8')
    return base64.urlsafe_b64encode(dato).rstrip(b'=').decode('ascii')


def _aes_cbc(key, iv, ciphertext):
    if _AES is not None:
        cons = _AES.new(key, _AES.MODE_CBC, iv)
        claro = cons.decrypt(ciphertext)
    elif _pyaes is not None:
        cons = _pyaes.Decrypter(_pyaes.AESModeOfOperationCBC(key, iv))
        claro = cons.feed(ciphertext) + cons.feed()
    else:
        raise RuntimeError('no hay libreria AES disponible')
    if not claro:
        return claro
    pad = claro[-1]
    if not isinstance(pad, int):
        pad = ord(pad)
    if 1 <= pad <= 16 and claro[-pad:] == bytes(bytearray([pad])) * pad:
        claro = claro[:-pad]
    return claro


def descifra_payload(texto):
    """Descifra la respuesta de /hls, master o variante.

    Devuelve el dict JSON (con `m3u8`/`vtt`...) o None. Si ya viene en claro
    tambien lo admite.
    """
    texto = _texto(texto).strip()
    if not texto:
        return None

    if texto.startswith('{') or texto.startswith('['):
        try:
            return json.loads(texto)
        except Exception:
            return None

    if texto.startswith('#EXTM3U') or texto.startswith('#EXT'):
        return {'m3u8': texto}

    try:
        buf = _b64u_decodifica(texto)
    except Exception:
        return None

    if len(buf) <= 16:
        return None

    try:
        claro = _aes_cbc(hashlib.sha256(material_claves()).digest(), buf[:16], buf[16:])
    except Exception as e:
        logger.error('[framestream] no se pudo descifrar el payload: %s' % e)
        return None

    claro_txt = _texto(claro).strip()
    try:
        return json.loads(claro_txt)
    except Exception:
        return {'m3u8': claro_txt}


def descifra_segmento(dato, key_hex):
    """Saca el payload del PNG (tras IEND) y descifra el bloque ENC1."""
    if not dato:
        return dato

    try:
        key = bytes.fromhex(key_hex)
    except Exception:
        return dato

    payload = dato
    if dato[:8] == PNG_SIG:
        pos = 8
        encontrado = False
        while pos + 12 <= len(dato):
            largo = struct.unpack('>I', dato[pos:pos + 4])[0]
            tipo = dato[pos + 4:pos + 8]
            pos = pos + 12 + largo
            if tipo == b'IEND':
                encontrado = True
                break
        if encontrado and pos <= len(dato):
            payload = dato[pos:]

    if payload[:4] == ENC_PREFIX and len(payload) > 20:
        try:
            return _aes_cbc(key, payload[4:20], payload[20:])
        except Exception as e:
            logger.error('[framestream] no se pudo descifrar el segmento: %s' % e)
            return dato

    return payload


# ---------------------------------------------------------------------------
# token de reproduccion y verificacion "humana" (proof of work)
# ---------------------------------------------------------------------------
def token_stream(slug):
    """X-Stream-Token / X-Security-Token tal y como los arma el reproductor."""
    ahora = int(time.time())
    rnd = ''.join(random.choice(string.ascii_lowercase + string.digits) for _ in range(8))
    mensaje = '%s:%s:%s' % (slug, ahora, rnd)
    firma = hmac.new(material_claves(), mensaje.encode('utf-8'), hashlib.sha256).hexdigest()[:16]
    return '%s.%s.%s' % (ahora, rnd, firma)


def _ruta_datos(nombre):
    try:
        ruta = config.get_data_path()
        if ruta:
            if not os.path.isdir(ruta):
                os.makedirs(ruta)
            return os.path.join(ruta, nombre)
    except Exception:
        pass
    return os.path.join(tempfile.gettempdir(), nombre)


def _caducidad(token):
    ahora = int(time.time())
    caduca = ahora + 3600
    for parte in _texto(token).split(':'):
        if parte.isdigit():
            valor = int(parte)
            # el token que reparte el servidor tiene el formato
            # <id>:<caduca>:<emitido>:<firma>
            if valor > ahora - 86400 and valor > caduca:
                caduca = valor
    return caduca


def _lee_token_humano():
    try:
        fichero = open(_ruta_datos(HUMAN_FILE), 'r')
        datos = json.load(fichero)
        fichero.close()
    except Exception:
        return ''
    if datos.get('token') and int(datos.get('caduca', 0)) > time.time() + 60:
        return datos['token']
    return ''


def _guarda_token_humano(token):
    try:
        datos = {'token': token, 'caduca': _caducidad(token)}
        fichero = open(_ruta_datos(HUMAN_FILE), 'w')
        json.dump(datos, fichero)
        fichero.close()
    except Exception as e:
        logger.error('[framestream] no se pudo guardar el token humano: %s' % e)


def token_humano(base, page_url, forzar=False):
    """Token de /api/verify-human. La primera vez resuelve el PoW (rapido)."""
    if not forzar:
        guardado = _lee_token_humano()
        if guardado:
            return guardado

    timestamp = int(time.time() * 1000)
    nonce = 0
    pow_hash = ''
    while nonce < 50000:
        pow_hash = hashlib.sha256(('%s:%s:%s' % (timestamp, nonce, POW_SALT)).encode('utf-8')).hexdigest()
        if pow_hash.startswith('00'):
            break
        nonce += 1

    cuerpo = json.dumps({'nonce': nonce, 'timestamp': timestamp, 'powHash': pow_hash})
    cabeceras = {'Content-Type': 'application/json',
                 'Accept': 'application/json, text/plain, */*',
                 'User-Agent': UA,
                 'Referer': page_url,
                 'Origin': base}
    try:
        respuesta = requests.post(base + '/api/verify-human', data=cuerpo,
                                  headers=cabeceras, timeout=30, verify=False)
    except Exception as e:
        logger.error('[framestream] fallo pidiendo el token humano: %s' % e)
        return ''

    if respuesta.status_code != 200:
        logger.error('[framestream] verify-human respondio %s: %s'
                     % (respuesta.status_code, _texto(respuesta.text)[:160]))
        return ''

    try:
        datos = respuesta.json()
    except Exception:
        datos = {}
    token = datos.get('token') if isinstance(datos, dict) else ''
    if not token:
        logger.error('[framestream] verify-human no devolvio token')
        return ''

    _guarda_token_humano(token)
    return token


def parte_url(page_url):
    """https://framestream.cv/e/whm27 -> (https://framestream.cv, whm27)."""
    url = _texto(page_url).strip()
    if '|' in url:
        url = url.split('|', 1)[0]
    trozo = urlparse.urlparse(url)
    if not trozo.scheme or not trozo.netloc:
        return '', ''
    base = '%s://%s' % (trozo.scheme, trozo.netloc)
    match = re.search(r'/(?:e|d)/([A-Za-z0-9_-]+)', trozo.path or '')
    return base, (match.group(1) if match else '')


# ---------------------------------------------------------------------------
# descargas
# ---------------------------------------------------------------------------
def _descarga(url, timeout=30, headers=None):
    try:
        respuesta = requests.get(url, headers=(headers or CABECERAS_CDN),
                                 timeout=timeout, verify=False)
        return respuesta.status_code, respuesta.content
    except Exception as e:
        logger.error('[framestream] fallo la descarga %s: %s' % (url, e))
        return 0, b''


def cabeceras_playlist(base, slug):
    """Cabeceras que exige /hls y las listas (master y variante)."""
    page_url = base.rstrip('/') + '/e/' + slug
    stream = token_stream(slug)
    cabeceras = {'User-Agent': UA,
                 'Accept': '*/*',
                 'Referer': page_url,
                 'Origin': base,
                 'X-Stream-Token': stream,
                 'X-Security-Token': stream,
                 'X-Internal-Player': '1'}
    humano = token_humano(base, page_url)
    if humano:
        cabeceras['X-Verified-Human-Token'] = humano
    return cabeceras


def obtener_datos(page_url):
    """Devuelve (codigo, payload, base, slug) de /hls/<slug>."""
    base, slug = parte_url(page_url)
    if not base or not slug:
        return 0, {}, base, slug

    token = token_humano(base, page_url)
    if not token:
        return 0, {}, base, slug

    for intento in (0, 1):
        stream = token_stream(slug)
        cabeceras = {'User-Agent': UA,
                     'Accept': 'application/json, text/plain, */*',
                     'Referer': page_url,
                     'Origin': base,
                     'X-Stream-Token': stream,
                     'X-Security-Token': stream,
                     'X-Internal-Player': '1',
                     'X-Verified-Human-Token': token}
        try:
            respuesta = requests.get(base + '/hls/' + slug, headers=cabeceras,
                                     timeout=30, verify=False)
        except Exception as e:
            logger.error('[framestream] fallo pidiendo /hls/%s: %s' % (slug, e))
            return 0, {}, base, slug

        if respuesta.status_code == 403 and intento == 0:
            # El token humano ha caducado o falta: se renueva y se reintenta.
            token = token_humano(base, page_url, forzar=True)
            if token:
                continue

        if respuesta.status_code == 404:
            return 404, {}, base, slug

        if respuesta.status_code != 200:
            return respuesta.status_code, {}, base, slug

        return 200, descifra_payload(respuesta.text) or {}, base, slug

    return 403, {}, base, slug


def obtener_playlist(url, base=None, slug=None):
    """Descarga y descifra un master/variante. Devuelve el texto m3u8."""
    if not url:
        return ''
    cabeceras = cabeceras_playlist(base, slug) if base and slug else None
    codigo, datos = _descarga(url, headers=cabeceras)
    if codigo != 200 or not datos:
        logger.error('[framestream] la playlist respondio %s' % codigo)
        return ''
    payload = descifra_payload(_texto(datos))
    if isinstance(payload, dict):
        return payload.get('m3u8') or ''
    return ''


# ---------------------------------------------------------------------------
# parser del master
# ---------------------------------------------------------------------------
def variantes_master(m3u8, base_url):
    """Lista de variantes del master: [{url, resolucion, ancho, alto, banda}]."""
    variantes = []
    attrs = None
    for linea in (m3u8 or '').splitlines():
        limpia = linea.strip()
        if limpia.startswith('#EXT-X-STREAM-INF:'):
            attrs = limpia.split(':', 1)[1]
        elif limpia and not limpia.startswith('#') and attrs is not None:
            url = urlparse.urljoin(base_url, limpia)
            m_res = re.search(r'RESOLUTION=(\d+)x(\d+)', attrs)
            m_banda = re.search(r'BANDWIDTH=(\d+)', attrs)
            ancho = int(m_res.group(1)) if m_res else 0
            alto = int(m_res.group(2)) if m_res else 0
            banda = int(m_banda.group(1)) if m_banda else 0
            variantes.append({'url': url,
                              'resolucion': ('%sx%s' % (ancho, alto)) if ancho and alto else '',
                              'ancho': ancho, 'alto': alto, 'banda': banda})
            attrs = None
    return variantes


def etiqueta_variante(variante):
    if variante.get('alto'):
        return '%sp' % variante['alto']
    if variante.get('banda'):
        return '%.1f Mbps' % (variante['banda'] / 1000000.0)
    return 'auto'


def url_local_variante(url, key_hex, base, slug):
    """URL http://127.0.0.1:<puerto>/fs/v.m3u8?... para una variante."""
    puerto = puerto_proxy()
    if not puerto:
        puerto = arranca_proxy()
    if not puerto:
        return ''
    # La informacion va en el PATH (no en el query): platformtools separa el
    # query de las URLs .m3u8 para pasarlo como manifest_params/stream_params,
    # y inputstream.adaptive lo reenviaria a los segmentos. Con el path, Kodi
    # recibe la URL completa tal cual.
    #
    # El ultimo trozo es SIEMPRE "f.m3u8": Alfa intenta base64decodificar el
    # ultimo trozo de la URL para detectar proxies; con "f.m3u8" la decodifica
    # falla siempre y se queda con la URL local completa.
    return 'http://127.0.0.1:%s/fs/v/%s/%s/%s/%s/f.m3u8' % (
        puerto, _b64u_codifica(url), key_hex,
        _b64u_codifica(base), _b64u_codifica(slug))


# ---------------------------------------------------------------------------
# proxy HTTP local
# ---------------------------------------------------------------------------
def _url_permitida(url):
    try:
        trozo = urlparse.urlparse(url)
    except Exception:
        return False
    if trozo.scheme not in ('http', 'https'):
        return False
    host = (trozo.hostname or '').lower()
    if not host or host == 'localhost' or host.endswith('.local'):
        return False
    if host in ('127.0.0.1', '::1'):
        return False
    if ipaddress is not None:
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_loopback or ip.is_private or ip.is_link_local:
                return False
        except ValueError:
            pass
    return True


def _key_valida(key_hex):
    if not key_hex or not re.match(r'^[0-9a-fA-F]+$', key_hex):
        return False
    return len(key_hex) in (32, 48, 64)


def _cache_lee(clave):
    with _CACHE_LOCK:
        if clave in _CACHE:
            _CACHE.move_to_end(clave)
            return _CACHE[clave]
    return None


def _cache_guarda(clave, dato):
    with _CACHE_LOCK:
        _CACHE[clave] = dato
        _CACHE.move_to_end(clave)
        while len(_CACHE) > CACHE_MAX:
            _CACHE.popitem(last=False)


def _url_segmento(url, key_hex, puerto, base, slug):
    return 'http://127.0.0.1:%s/fs/s/%s/%s/%s/%s/f.bin' % (
        puerto, _b64u_codifica(url), key_hex,
        _b64u_codifica(base), _b64u_codifica(slug))


def _reescribe_media(m3u8, base_url, key_hex, puerto, base, slug):
    salida = []
    for linea in (m3u8 or '').splitlines():
        limpia = linea.strip()
        if limpia.startswith('#'):
            if 'URI="' in limpia:
                def _cambia(match):
                    destino = urlparse.urljoin(base_url, match.group(1))
                    return 'URI="%s"' % _url_segmento(destino, key_hex, puerto, base, slug)
                limpia = re.sub(r'URI="([^"]+)"', _cambia, limpia)
            salida.append(limpia)
        elif limpia:
            salida.append(_url_segmento(urlparse.urljoin(base_url, limpia),
                                        key_hex, puerto, base, slug))
        else:
            salida.append('')
    return '\n'.join(salida) + '\n'


def _tipo_contenido(dato):
    if not dato:
        return 'application/octet-stream'
    if dato[:1] == b'\x47':
        return 'video/mp2t'
    if len(dato) >= 8 and dato[4:8] in (b'ftyp', b'styp', b'moov', b'moof', b'free', b'mdat'):
        return 'video/mp4'
    if dato[:8] == PNG_SIG:
        return 'image/png'
    return 'application/octet-stream'


class _Manejador(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, formato, *args):
        pass

    def do_GET(self):
        self._atiende()

    def do_HEAD(self):
        self._atiende()

    def _atiende(self):
        try:
            trozo = urlparse.urlparse(self.path)
            partes = [p for p in trozo.path.split('/') if p]

            if partes == ['fs', 'ping']:
                self._envia(200, b'ok', 'text/plain')
                return

            if len(partes) == 7 and partes[0] == 'fs' and partes[1] in ('v', 's'):
                tipo = partes[1]
                url = _texto(_b64u_decodifica(partes[2])).strip()
                key_hex = (partes[3] or '').strip()
                base = _texto(_b64u_decodifica(partes[4])).strip()
                slug = _texto(_b64u_decodifica(partes[5])).strip()
                if not _url_permitida(url) or not _key_valida(key_hex):
                    self._envia(400, b'bad request', 'text/plain')
                    return

                if tipo == 'v':
                    m3u8 = obtener_playlist(url, base or None, slug or None)
                    if not m3u8:
                        self._envia(502, b'playlist unavailable', 'text/plain')
                        return
                    puerto = self.server.server_address[1]
                    salida = _reescribe_media(m3u8, url, key_hex, puerto, base, slug)
                    self._envia(200, salida.encode('utf-8'), 'application/vnd.apple.mpegurl')
                    return

                clave_cache = (url, key_hex.lower())
                dato = _cache_lee(clave_cache)
                if dato is None:
                    cabeceras = cabeceras_playlist(base, slug) if base and slug else CABECERAS_CDN
                    codigo, bruto = _descarga(url, headers=cabeceras)
                    if codigo != 200 or not bruto:
                        self._envia(502, b'segment unavailable', 'text/plain')
                        return
                    dato = descifra_segmento(bruto, key_hex)
                    _cache_guarda(clave_cache, dato)
                self._envia(200, dato, _tipo_contenido(dato))
                return

            self._envia(404, b'not found', 'text/plain')
        except Exception:
            logger.error('[framestream] error en el proxy local:\n%s' % traceback.format_exc())
            try:
                self._envia(502, b'proxy error', 'text/plain')
            except Exception:
                pass

    def _envia(self, codigo, dato, content_type):
        if isinstance(dato, str):
            dato = dato.encode('utf-8')
        cuerpo = dato
        total = len(dato)
        rango = self.headers.get('Range') if self.command != 'HEAD' else None
        if rango:
            match = re.match(r'bytes=(\d*)-(\d*)', rango or '')
            if match:
                if not match.group(1) and match.group(2):
                    # sufijo: bytes=-N = los N ultimos bytes
                    sufijo = int(match.group(2))
                    ini = max(0, total - sufijo)
                    fin = total - 1
                else:
                    ini = int(match.group(1)) if match.group(1) else 0
                    fin = int(match.group(2)) if match.group(2) else total - 1
                if fin >= total:
                    fin = total - 1
                if 0 <= ini <= fin < total:
                    cuerpo = dato[ini:fin + 1]
                    self.send_response(206)
                    self.send_header('Content-Range', 'bytes %s-%s/%s' % (ini, fin, total))
                else:
                    self.send_response(416)
                    self.send_header('Content-Range', 'bytes */%s' % total)
                    cuerpo = b''
            else:
                self.send_response(codigo)
        else:
            self.send_response(codigo)

        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(cuerpo)))
        self.send_header('Accept-Ranges', 'bytes')
        self.end_headers()
        if self.command != 'HEAD':
            try:
                self.wfile.write(cuerpo)
            except Exception:
                pass


def _ruta_puerto():
    return _ruta_datos(PORT_FILE)


def _guarda_puerto(puerto):
    try:
        fichero = open(_ruta_puerto(), 'w')
        fichero.write(str(puerto))
        fichero.close()
    except Exception as e:
        logger.error('[framestream] no se pudo guardar el puerto: %s' % e)


def _lee_puerto():
    try:
        fichero = open(_ruta_puerto(), 'r')
        texto = fichero.read().strip()
        fichero.close()
        return int(texto)
    except Exception:
        return 0


def _ping(puerto):
    try:
        respuesta = requests.get('http://127.0.0.1:%s/fs/ping' % puerto, timeout=1.5,
                                 proxies={'http': None, 'https': None})
        return respuesta.status_code == 200 and _texto(respuesta.text).strip() == 'ok'
    except Exception:
        return False


def puerto_proxy():
    """Puerto del proxy si ya esta escuchando; 0 si no."""
    if _PUERTO:
        return _PUERTO[0]
    puerto = _lee_puerto()
    if puerto and _ping(puerto):
        _PUERTO.append(puerto)
        return puerto
    return 0


def arranca_proxy(desde=8300, hasta=8400):
    """Arranca el proxy local (lo llama el servicio de Alfa). Devuelve el puerto."""
    global _SERVIDOR
    with _SERVIDOR_LOCK:
        if _SERVIDOR is not None:
            return _SERVIDOR.server_address[1]
        if _PUERTO:
            return _PUERTO[0]
        existente = _lee_puerto()
        if existente and _ping(existente):
            _PUERTO.append(existente)
            return existente
        for puerto in range(desde, hasta):
            try:
                servidor = ThreadingHTTPServer(('127.0.0.1', puerto), _Manejador)
            except Exception:
                continue
            servidor.daemon_threads = True
            _SERVIDOR = servidor
            _PUERTO.append(puerto)
            _guarda_puerto(puerto)
            hilo = threading.Thread(target=servidor.serve_forever)
            hilo.daemon = True
            hilo.start()
            logger.info('[framestream] proxy local escuchando en 127.0.0.1:%s' % puerto)
            return puerto
    logger.error('[framestream] no se pudo abrir el proxy local (%s-%s ocupados)' % (desde, hasta))
    return 0


def para_proxy():
    """Solo para pruebas: cierra el servidor si lo arranco este proceso."""
    global _SERVIDOR
    with _SERVIDOR_LOCK:
        if _SERVIDOR is not None:
            try:
                _SERVIDOR.shutdown()
            except Exception:
                pass
            try:
                _SERVIDOR.server_close()
            except Exception:
                pass
            _SERVIDOR = None
            del _PUERTO[:]
