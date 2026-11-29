"""Agente local Windows: aplica solicitudes LIBERAR de la Pico via MQTT.
Ejecutar ademas de servidor_web.py y puente_mqtt_mariadb.py.
Nunca se confia en una peticion NRF/MQTT sin firma; MariaDB es autoridad.
Requiere migracion_admin.sql; config_pc.py; config_admin_nrf.py; nrf_auth.py.
"""
import json
import hmac
import threading

import paho.mqtt.client as mqtt
import pymysql
from config_pc import (MQTT_HOST, MQTT_PUERTO, MQTT_USUARIO, MQTT_CLAVE,
                       DB_HOST, DB_USUARIO, DB_CLAVE, DB_BASE, SALON)
from config_admin_nrf import CLAVE_ADMIN_NRF
from nrf_auth import autenticar_liberacion, clave_configurada

if not clave_configurada(CLAVE_ADMIN_NRF):
    raise RuntimeError('Completa CLAVE_ADMIN_NRF y copiala identica en ambas Picos')

BASE = 'umng/salones/' + SALON
mutex = threading.Lock()
cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
                      client_id='umng-admin-control-pc')
if MQTT_USUARIO:
    cliente.username_pw_set(MQTT_USUARIO, MQTT_CLAVE)


def db():
    con = pymysql.connect(host=DB_HOST, port=3306, user=DB_USUARIO,
                          password=DB_CLAVE, database=DB_BASE,
                          charset='utf8mb4', autocommit=False,
                          cursorclass=pymysql.cursors.DictCursor)
    with con.cursor() as cur:
        cur.execute("SET time_zone = '-05:00'")
    return con


def responder(solicitud_id, ok, motivo, reserva_id=None):
    cliente.publish(BASE + '/admin/respuesta', json.dumps({
        'solicitud_id': solicitud_id,
        'ok': bool(ok), 'motivo': motivo, 'reserva_id': reserva_id
    }), qos=1, retain=False)


def procesar_liberacion(d):
    if d.get('salon') != SALON or d.get('accion') != 'liberar':
        return False, 'salon_o_accion_invalida', None
    solicitud_id = d.get('solicitud_id')
    firma = d.get('firma')
    if not isinstance(solicitud_id, str) or not 10 <= len(solicitud_id) <= 40:
        return False, 'id_invalido', None
    if not isinstance(firma, str) or len(firma) != 24:
        return False, 'firma_invalida', None
    esperado = autenticar_liberacion(CLAVE_ADMIN_NRF, SALON, solicitud_id)
    if not hmac.compare_digest(firma, esperado):
        return False, 'firma_incorrecta', None
    con = db()
    try:
        with con.cursor() as cur:
            # Llave unica: impide que un MQTT antiguo cancele otra reserva.
            cur.execute('INSERT IGNORE INTO admin_comandos (solicitud_id, salon, accion, resultado) '
                        'VALUES (%s, %s, %s, %s)',
                        (solicitud_id, SALON, 'liberar', 'en_proceso'))
            if cur.rowcount != 1:
                con.rollback()
                return False, 'comando_duplicado', None
            cur.execute(
                'SELECT * FROM reservas_control WHERE salon=%s AND estado=%s '
                'AND fecha_uso=CURRENT_DATE() '
                'AND hora_inicio<=CURRENT_TIME() AND hora_fin>CURRENT_TIME() '
                'ORDER BY hora_inicio LIMIT 1 FOR UPDATE',
                (SALON, 'reservado')
            )
            reserva = cur.fetchone()
            if reserva is None:
                cur.execute('UPDATE admin_comandos SET resultado=%s WHERE solicitud_id=%s',
                            ('sin_reserva_vigente', solicitud_id))
                con.commit()
                return False, 'sin_reserva_vigente', None
            cur.execute("UPDATE reservas_control SET estado='liberado', liberado_en=NOW(), "
                        "motivo_liberacion='administracion_nrf' WHERE id=%s AND estado='reservado'",
                        (reserva['id'],))
            if cur.rowcount != 1:
                raise RuntimeError('No se actualizo la reserva')
            cur.execute('INSERT INTO reservas (salon,estado,id_estudiante,nombre,codigo,motivo,'
                        'fecha_uso,hora_inicio,hora_fin) '
                        'VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                        (SALON, 'liberado', reserva['id_estudiante'], reserva['nombre'],
                         reserva['codigo'], reserva['motivo'], reserva['fecha_uso'],
                         reserva['hora_inicio'], reserva['hora_fin']))
            cur.execute('INSERT INTO alertas_salon (salon,tipo,estado,reserva_id,detalle) '
                        "VALUES (%s,'liberacion_administrativa','informativa',%s,%s)",
                        (SALON, reserva['id'], 'Reserva liberada desde consola NRF'))
            cur.execute('UPDATE admin_comandos SET resultado=%s, reserva_id=%s '
                        'WHERE solicitud_id=%s', ('ok', reserva['id'], solicitud_id))
        con.commit()
        return True, 'liberado', reserva
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def al_conectar(cli, userdata, flags, reason_code, properties):
    if reason_code == 0:
        cli.subscribe(BASE + '/admin/solicitud', qos=1)
        print('[ADMIN-PC] Suscrito al control administrativo:', BASE)
    else:
        print('[ADMIN-PC] Conexion rechazada:', reason_code)


def al_mensaje(cli, userdata, msg):
    if msg.retain:
        return
    try:
        dato = json.loads(msg.payload.decode('utf-8'))
    except Exception:
        return
    solicitud_id = dato.get('solicitud_id')
    if not isinstance(solicitud_id, str):
        return
    with mutex:
        try:
            ok, motivo, reg = procesar_liberacion(dato)
            rid = reg['id'] if reg else None
            if ok:
                print('[ADMIN-PC] Reserva {} liberada por NRF'.format(rid))
                # El portal maneja su agenda leyendo directamente MariaDB.
                cliente.publish(BASE + '/reserva/estado', json.dumps({
                    'salon': SALON, 'estado': 'liberado', 'fecha': str(reg['fecha_uso']),
                    'inicio': str(reg['hora_inicio']), 'fin': str(reg['hora_fin'])
                }), qos=1, retain=True)
            else:
                print('[ADMIN-PC] Rechazo:', motivo)
            responder(solicitud_id, ok, motivo, rid)
        except Exception as exc:
            print('[ADMIN-PC] Error SQL:', exc)
            responder(solicitud_id, False, 'error_base_de_datos')

cliente.on_connect = al_conectar
cliente.on_message = al_mensaje
cliente.reconnect_delay_set(min_delay=1, max_delay=15)
print('ADMIN PC UMNG - liberacion por NRF autenticada / MQTT')
cliente.connect(MQTT_HOST, MQTT_PUERTO, keepalive=45)
cliente.loop_forever()
