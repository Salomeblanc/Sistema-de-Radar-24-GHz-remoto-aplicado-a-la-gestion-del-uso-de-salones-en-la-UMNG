"""Pico de ADMINISTRACION - UMNG. Driver NRF24 aportado por el usuario.

OLED: SoftI2C SDA GP14, SCL GP15. Botones: GP16 avanzar / GP17 seleccionar.
GP17 pulsacion larga >= 700 ms: volver al menu desde ESTADO/CONFIG.
NRF24 SPI1: CE GP8, CSN GP13, SCK GP10, MOSI GP11, MISO GP12.
Enlace BIDIRECCIONAL continuo. La OLED nunca espera indefinidamente.
"""
from machine import Pin, SoftI2C
from ssd1306 import SSD1306_I2C
import os
import time
try:
    import ubinascii as binascii
except ImportError:
    import binascii
from nrf_link import crear_radio, transmitir_y_escuchar
from nrf_auth import autenticar_comando
from config_admin_nrf import (CLAVE_ADMIN_NRF, NRF_INTERVALO_MS,
    NRF_INTERVALO_MEDICION_MS, NRF_TIMEOUT_RESP_MS)

MENU = ('ESTADO', 'CONFIGURACION', 'PAUSAR', 'REANUDAR',
        'APAGAR', 'ENCENDER', 'LIBERAR', 'TRAFICO RF')
CODIGOS = {'PAUSAR':'P', 'REANUDAR':'R', 'APAGAR':'O',
           'ENCENDER':'E', 'LIBERAR':'L'}

b_siguiente = Pin(16, Pin.IN, Pin.PULL_UP)
b_seleccionar = Pin(17, Pin.IN, Pin.PULL_UP)
i2c = SoftI2C(sda=Pin(14), scl=Pin(15), freq=50000)
if 0x3C not in i2c.scan():
    raise RuntimeError('OLED 0x3C no detectada en GP14/GP15')
oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)
try:
    radio = crear_radio()
except Exception as exc:
    print('[ADMIN] ERROR NRF:', repr(exc))
    oled.fill(0)
    oled.text('ERROR NRF24', 0, 0)
    oled.text('Revisar SPI1', 0, 16)
    oled.text('GP8/10/11/12/13', 0, 26)
    oled.text(str(exc)[:16], 0, 44)
    oled.show()
    raise
config_local = radio.leer_config()
print('[ADMIN] NRF REGISTROS:', config_local,
      'RF_SETUP=', hex(radio.read_reg(0x06)),
      'RF_CH=', radio.read_reg(0x05))

seq = 0
sesion = binascii.hexlify(os.urandom(2)).decode().upper()
nonce_remoto = None
objetivos = '?'
mqtt = '?'
modo = '?'
evento = '?'
aviso = '?'
enlace = False
ultimo_rx = None
ultimo_rtt = None
ultimo_error = ''
ultimo_aviso = ''
ultimo_aviso_ms = None
rf_intensivo = False
menu_idx = 0
pagina = 'MENU'      # MENU / ESTADO / CONFIG / CONFIRMACION
cfg_pag = 0
confirmar_hasta = 0
por_confirmar = None
rx_ok = 0
intentos = 0
fallas = 0
ack_hw = 0
ultimo_poll = time.ticks_ms() - NRF_INTERVALO_MS
ultimo_dibujo = time.ticks_ms() - 1000
estado_botones = {16: {'anterior': 1, 'bajo_desde': None, 'largo': False},
                  17: {'anterior': 1, 'bajo_desde': None, 'largo': False}}


def identificador():
    global seq
    seq = (seq + 1) & 0xFFFF
    return sesion + ('%04X' % seq)


def consultar_trama(solicitud, prefijo, espera=NRF_TIMEOUT_RESP_MS):
    """Regresa (respuesta, RTT, hubo_ack_hw). Espera limitada incluso sin enlace."""
    inicio = time.ticks_ms()
    confirmado = transmitir_y_escuchar(radio, solicitud.encode())
    if not confirmado:
        return None, None, False
    while time.ticks_diff(time.ticks_ms(), inicio) < espera:
        if radio.available():
            while radio.available():
                recibido = radio.recv().rstrip(b'\x00').decode('ascii', 'ignore')
                if recibido.startswith(prefijo):
                    return recibido, time.ticks_diff(time.ticks_ms(), inicio), True
        time.sleep_ms(2)
    return None, None, True


def aplicar_estado(trama, demora):
    global nonce_remoto, objetivos, mqtt, modo, evento, aviso, enlace
    global ultimo_rx, ultimo_rtt, ultimo_error
    partes = trama.split(':')
    if len(partes) != 7 or len(partes[6]) != 8:
        ultimo_error = 'TRAMA INVALIDA'
        return False
    _, p, m, md, ev, av, nonce = partes
    if p not in '?0123' or m not in '01' or md not in 'APO':
        ultimo_error = 'DATOS INVALIDOS'
        return False
    objetivos, mqtt, modo, evento, aviso = p, m, md, ev, av
    nonce_remoto = nonce
    enlace = True
    ultimo_rx = time.ticks_ms()
    ultimo_rtt = demora
    ultimo_error = ''
    return True


def poll():
    global intentos, fallas, ack_hw, enlace, objetivos, mqtt, ultimo_error, nonce_remoto, rx_ok
    ident = identificador()
    intentos += 1
    trama, demora, confirmado = consultar_trama('S' + ident, 'R' + ident + ':')
    if confirmado:
        ack_hw += 1
    if trama is not None and aplicar_estado(trama, demora):
        rx_ok += 1
        print('[NRF]', ident, 'OK', demora, 'ms', 'objetivos', objetivos,
              'mqtt', mqtt, 'modo', modo, 'RSSI=n/d')
        return
    fallas += 1
    if ultimo_rx is None or time.ticks_diff(time.ticks_ms(), ultimo_rx) > 1800:
        enlace = False
        objetivos = '?'
        mqtt = '?'
        nonce_remoto = None
    ultimo_error = 'SIN RESPUESTA' if confirmado else 'SIN ACK RADIO'
    if fallas % 5 == 1:
        print('[NRF]', ultimo_error, 'fallas', fallas, 'intentos', intentos)


def ejecutar(codigo):
    global ultimo_error, ack_hw, ultimo_aviso, ultimo_aviso_ms
    if not enlace or not nonce_remoto:
        ultimo_error = 'NRF SIN ENLACE'
        return
    ident = identificador()
    firma = autenticar_comando(CLAVE_ADMIN_NRF, nonce_remoto, ident, codigo)
    trama, demora, confirmado = consultar_trama(
        'C{}:{}:{}'.format(ident, codigo, firma),
        'A{}:{}:'.format(ident, codigo), espera=700)
    if confirmado:
        ack_hw += 1
    if trama is None:
        ultimo_error = 'SIN ACK COMANDO'
        return
    resultado = trama.rsplit(':', 1)[-1]
    ultimo_error = {'OK':'ORDEN APLICADA', 'PEND':'PC CONFIRMANDO',
                    'DUP':'ORDEN REPETIDA', 'OFF':'MQTT NO DISP.',
                    'ERR':'ORDEN RECHAZADA'}.get(resultado, 'RESP: '+resultado)
    ultimo_aviso = ultimo_error
    ultimo_aviso_ms = time.ticks_ms()
    print('[ADMIN COMANDO]', codigo, '->', resultado, demora, 'ms')


def registrar_boton(gpio, valor):
    """Corto/largo por flancos. No espera que se suelte: sigue el NRF."""
    s = estado_botones[gpio]
    anterior = s['anterior']
    ahora = time.ticks_ms()
    evento_btn = None
    if anterior == 1 and valor == 0:
        s['bajo_desde'] = ahora
        s['largo'] = False
    elif anterior == 0 and valor == 0 and not s['largo']:
        if time.ticks_diff(ahora, s['bajo_desde']) >= 700:
            s['largo'] = True
            evento_btn = 'LARGO'
    elif anterior == 0 and valor == 1:
        duracion = time.ticks_diff(ahora, s['bajo_desde'])
        if not s['largo'] and duracion >= 45:
            evento_btn = 'CORTO'
        s['bajo_desde'] = None
    s['anterior'] = valor
    return evento_btn


def manejar_botones():
    global menu_idx, pagina, cfg_pag, por_confirmar, confirmar_hasta
    global ultimo_error, rf_intensivo, ultimo_poll, ultimo_aviso, ultimo_aviso_ms
    ev16 = registrar_boton(16, b_siguiente.value())
    ev17 = registrar_boton(17, b_seleccionar.value())
    ahora = time.ticks_ms()
    if pagina == 'CONFIRMACION' and time.ticks_diff(ahora, confirmar_hasta) >= 0:
        pagina = 'MENU'
        por_confirmar = None
    if ev16 == 'CORTO':
        if pagina == 'MENU':
            menu_idx = (menu_idx + 1) % len(MENU)
        elif pagina == 'CONFIG':
            cfg_pag = (cfg_pag + 1) % 2
        elif pagina == 'CONFIRMACION':
            pagina = 'MENU'
            por_confirmar = None
    if ev17 == 'LARGO':
        pagina = 'MENU'
        por_confirmar = None
    elif ev17 == 'CORTO':
        if pagina == 'MENU':
            opcion = MENU[menu_idx]
            if opcion == 'ESTADO':
                pagina = 'ESTADO'
            elif opcion == 'CONFIGURACION':
                cfg_pag = 0
                pagina = 'CONFIG'
            else:
                por_confirmar = opcion
                confirmar_hasta = time.ticks_add(ahora, 5000)
                pagina = 'CONFIRMACION'
        elif pagina == 'CONFIRMACION':
            opcion = por_confirmar
            pagina = 'MENU'
            por_confirmar = None
            if opcion == 'TRAFICO RF':
                rf_intensivo = not rf_intensivo
                ultimo_error = 'RF INTENSIVO' if rf_intensivo else 'RF NORMAL'
                ultimo_aviso = ultimo_error
                ultimo_aviso_ms = time.ticks_ms()
                ultimo_poll = time.ticks_ms() - 200
            elif opcion in CODIGOS:
                ejecutar(CODIGOS[opcion])


def mostrar(lineas):
    oled.fill(0)
    for k, linea in enumerate(lineas[:8]):
        oled.text(str(linea)[:16], 0, k * 8)
    oled.show()


def redibujar():
    if pagina == 'CONFIG':
        # Leer del hardware en cada pantalla, NO deducir de constantes.
        c = radio.leer_config()
        mhz = 2400 + c['canal']
        if cfg_pag == 0:
            mostrar(['CONFIG NRF [1/2]', 'Canal: %d' % c['canal'],
                'Frec: %d MHz' % mhz, 'Pot TX: %d dBm' % c['pot'],
                'Tasa: '+{'250K':'250kb/s','1M':'1Mb/s','2M':'2Mb/s'}[c['vel']],
                'Cap.nom: '+{'250K':'250kb/s','1M':'1Mb/s','2M':'2Mb/s'}[c['vel']],
                '16: pag. 2', '17L: volver'])
        else:
            mostrar(['CONFIG NRF [2/2]',
                'Mod: GFSK', 'Ancho: MEDIR',
                'LNA:%d ACK:%d' % (c['lna'],c['ack']),
                'CRC: %d' % c['crc'],
                'RF_SETUP:%02X'%radio.read_reg(0x06),
                'PDR: %d%%' % (100*rx_ok//intentos if intentos else 0),
                '16: pag. 1'])
    elif pagina == 'ESTADO':
        mostrar(['ESTADO SALON 101',
            'NRF:'+('OK' if enlace else 'SIN ENLACE'),
            'Objetivos: '+objetivos, 'MQTT:'+mqtt+' MODO:'+modo,
            'EVENTO: '+{'P':'PERMITIDO','D':'DENEGADO','V':'VERIFICANDO', 'L':'LIBERADO','X':'ERROR LIBERAR','I':'SIN EVENTO'}.get(evento,evento), 'Reserva: '+aviso,
            'RTT:%sms' % (str(ultimo_rtt) if ultimo_rtt is not None else '?'),
            '17L: volver'])
    elif pagina == 'CONFIRMACION':
        mostrar(['CONFIRMAR ACCION', '',
            str(por_confirmar), '', '17: CONFIRMAR',
            '16: cancelar', '17L: volver', 'Caduca en 5 s'])
    else:
        aviso_vigente = ultimo_aviso if (ultimo_aviso_ms is not None and time.ticks_diff(time.ticks_ms(), ultimo_aviso_ms) < 5000) else ultimo_error
        mostrar(['UMNG ADMIN SAL101',
            'NRF:'+('OK' if enlace else 'SIN')+' OBJ:'+objetivos,
            'MQTT:'+mqtt+' MODO:'+modo,
            'RTT:%sms OK:%d' % (str(ultimo_rtt or '?'), rx_ok),
            'MENU %d/%d' % (menu_idx+1,len(MENU)),
            '> '+MENU[menu_idx],
            ('RF:INTENSIVO' if rf_intensivo else 'RF:NORMAL'),
            (aviso_vigente or '16 SIG 17 OK')[:16]])


print('[ADMIN] ESTADO continuo, GP16 menu, GP17 seleccionar, GP17 largo volver')
while True:
    try:
        manejar_botones()
        ahora = time.ticks_ms()
        intervalo = NRF_INTERVALO_MEDICION_MS if rf_intensivo else NRF_INTERVALO_MS
        if time.ticks_diff(ahora, ultimo_poll) >= intervalo:
            ultimo_poll = ahora
            antes = rx_ok
            poll()
            if enlace and rx_ok == antes:
                # No significa personas=0: una respuesta perdida no se interpola.
                pass
        if time.ticks_diff(ahora, ultimo_dibujo) >= 300:
            ultimo_dibujo = ahora
            redibujar()
    except Exception as exc:
        print('[ADMIN] Error no fatal:', repr(exc))
        ultimo_error = 'ERROR; VER THONNY'
        time.sleep_ms(120)
    time.sleep_ms(10)
