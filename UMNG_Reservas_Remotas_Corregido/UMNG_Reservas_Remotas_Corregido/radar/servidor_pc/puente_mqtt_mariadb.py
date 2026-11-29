# puente_mqtt_mariadb.py - Corre en el PC (no en la Pico).
# Se suscribe a Mosquitto (umng/salones/#) y guarda cada mensaje en MariaDB,
# para luego graficarlo en Grafana.
#
#   pip install -r requirements.txt
#   python puente_mqtt_mariadb.py            (guarda en MariaDB)
#   python puente_mqtt_mariadb.py --solo-ver (solo muestra los mensajes, sin base de datos)
import json
import sys
import time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / 'web_reservas'))
from config_pc import (MQTT_HOST, MQTT_PUERTO, MQTT_USUARIO, MQTT_CLAVE,
                       DB_HOST, DB_USUARIO, DB_CLAVE, DB_BASE)

import paho.mqtt.client as mqtt

BROKER = MQTT_HOST
PUERTO = MQTT_PUERTO
USUARIO = MQTT_USUARIO
CLAVE = MQTT_CLAVE
TEMA = 'umng/salones/#'

DB = dict(host=DB_HOST, port=3306, user=DB_USUARIO, password=DB_CLAVE,
          database=DB_BASE, autocommit=True)

SOLO_VER = '--solo-ver' in sys.argv
conexion_db = None


def db():
    global conexion_db
    if SOLO_VER:
        return None
    import pymysql
    try:
        conexion_db.ping()
    except Exception:
        conexion_db = pymysql.connect(**DB)
    return conexion_db


def vacio_a_none(valor):
    return valor if valor not in ('', None) else None


def guardar(sub, d):
    con = db()
    if con is None:
        return
    with con.cursor() as cur:
        if sub == 'ocupacion':
            cur.execute(
                'INSERT INTO ocupacion (salon, personas, distancias, estado) VALUES (%s,%s,%s,%s)',
                (d['salon'], int(d['personas']), json.dumps(d.get('distancias_m', [])), d.get('estado')))
        elif sub == 'eventos':
            cur.execute(
                'INSERT INTO eventos (salon, tipo, detalle, id_estudiante, estado) VALUES (%s,%s,%s,%s,%s)',
                (d['salon'], d['tipo'], vacio_a_none(d.get('detalle')), vacio_a_none(d.get('id')), d.get('estado')))
        elif sub == 'reserva':
            cur.execute(
                'INSERT INTO reservas (salon, estado, id_estudiante, nombre, codigo, motivo, '
                'fecha_uso, hora_inicio, hora_fin) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',
                (d['salon'], d['estado'], vacio_a_none(d.get('id')), vacio_a_none(d.get('nombre')),
                 vacio_a_none(d.get('codigo')), vacio_a_none(d.get('motivo')),
                 vacio_a_none(d.get('fecha')), vacio_a_none(d.get('inicio')), vacio_a_none(d.get('fin'))))


def al_conectar(cliente, userdata, flags, reason_code, properties):
    if reason_code == 0:
        print('Conectado a Mosquitto en {}:{}'.format(BROKER, PUERTO))
        cliente.subscribe(TEMA)
        print('Escuchando', TEMA)
    else:
        print('Mosquitto rechazo la conexion:', reason_code)


def al_recibir(cliente, userdata, msg):
    texto = msg.payload.decode('utf-8', 'replace')
    hora = time.strftime('%H:%M:%S')
    print('[{}] {}  {}'.format(hora, msg.topic, texto))
    sub = msg.topic.rsplit('/', 1)[-1]
    if sub not in ('ocupacion', 'eventos', 'reserva'):
        return  # conexion y comando no se guardan
    if msg.retain and sub == 'reserva':
        return  # mensaje retenido viejo: ya estaba guardado
    try:
        guardar(sub, json.loads(texto))
    except Exception as exc:
        print('   ! No se guardo en MariaDB:', exc)


cliente = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='puente-mariadb-umng')
if USUARIO:
    cliente.username_pw_set(USUARIO, CLAVE)
cliente.on_connect = al_conectar
cliente.on_message = al_recibir
cliente.connect(BROKER, PUERTO, keepalive=60)
try:
    cliente.loop_forever()
except KeyboardInterrupt:
    print('Fin')
