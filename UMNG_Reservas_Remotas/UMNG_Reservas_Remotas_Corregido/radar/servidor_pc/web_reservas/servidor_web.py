"""Servidor central UMNG - Flask/Waitress + MariaDB + autorizacion RFID por MQTT.
Ejecutar en Python 3 LOCAL del PC. No se ejecuta en la Pico.
"""
import hmac
import json
import math
import os
import secrets
import threading
import time
from datetime import date, datetime, time as hora_tipo, timedelta
from pathlib import Path

import paho.mqtt.client as mqtt
import pymysql
from flask import Flask, jsonify, redirect, render_template, request, session
from waitress import serve

from logica import ahora_bogota, horario_vigente, validar_reserva
from filtro_ocupacion import FiltroOcupacion
from agenda import generar_bloques, es_proxima
from monitor_presencia import MonitorPresencia
from reglas_supervision import motivo_liberacion, presencia_sin_confirmacion
from config_pc import (MQTT_HOST, MQTT_PUERTO, MQTT_USUARIO, MQTT_CLAVE,
                       DB_HOST, DB_USUARIO, DB_CLAVE, DB_BASE,
                       PORTAL_CLAVE, ADMIN_PIN, FLASK_SECRET,
                       SALON, REQUIERE_RADAR, RADAR_MAX_EDAD_SEG, COOKIE_SEGURO)

BASE = 'umng/salones/' + SALON

# Plazo de las reglas de liberacion (sin RFID y desocupacion). Normal: 10 min.
# Para una demostracion corta, en config_pc.py: PLAZO_LIBERACION_MIN = 2
try:
    from config_pc import PLAZO_LIBERACION_MIN
except ImportError:
    PLAZO_LIBERACION_MIN = 10
PLAZO_SEG = int(float(PLAZO_LIBERACION_MIN) * 60)
ARCHIVO_ESTUDIANTES = Path(__file__).with_name('estudiantes.json')

if any(v.startswith('CAMBIAR') for v in (PORTAL_CLAVE, ADMIN_PIN, FLASK_SECRET)) or len(PORTAL_CLAVE) < 12 or len(FLASK_SECRET) < 32:
    raise RuntimeError('Configura PORTAL_CLAVE, ADMIN_PIN y FLASK_SECRET en config_pc.py')
if not ARCHIVO_ESTUDIANTES.is_file():
    raise RuntimeError('Falta copiar estudiantes.json a web_reservas en el PC')
with ARCHIVO_ESTUDIANTES.open('r', encoding='utf-8') as f:
    estudiantes = json.load(f)

# Las claves de identidad se comprueban en el PC; no se envian al navegador.
por_codigo = {}
por_uid = {}
for identificador, ficha in estudiantes.items():
    codigo = str(ficha.get('codigo', '')).strip()
    uid = str(ficha.get('uid', '')).strip().upper()
    if not codigo or not uid or codigo in por_codigo or uid in por_uid:
        raise RuntimeError('Codigos o UID incompletos/duplicados en estudiantes.json')
    estudiante = {'id': identificador, 'codigo': codigo, 'uid': uid,
                  'activo': str(ficha.get('estado', 'activo')).lower() == 'activo'}
    por_codigo[codigo] = estudiante
    por_uid[uid] = estudiante

app = Flask(__name__)
app.secret_key = FLASK_SECRET
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
                  SESSION_COOKIE_SECURE=COOKIE_SEGURO,
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=3),
                  MAX_CONTENT_LENGTH=4096)

estado = {'mqtt': False, 'pico': 'desconocida', 'radar': None, 'radar_t': 0,
          'ultimo_evento': 'Esperando datos'}
lock = threading.RLock()
TIEMPO_VACIO_SEG = 60
filtro_radar = FiltroOcupacion(TIEMPO_VACIO_SEG, RADAR_MAX_EDAD_SEG)
# Solo observaciones en vivo. No equivale a identificacion de una persona.
monitor_presencia = MonitorPresencia(max_edad_seg=RADAR_MAX_EDAD_SEG,
                                     plazo_llegada_seg=PLAZO_SEG, alerta_presencia_seg=20)
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='web-reservas-umng')
if MQTT_USUARIO:
    client.username_pw_set(MQTT_USUARIO, MQTT_CLAVE)


def db():
    con = pymysql.connect(host=DB_HOST, port=3306, user=DB_USUARIO,
                          password=DB_CLAVE, database=DB_BASE, charset='utf8mb4',
                          autocommit=False, cursorclass=pymysql.cursors.DictCursor,
                          connect_timeout=5)
    # Los DATETIME de MariaDB se registran en hora Colombia.
    with con.cursor() as cur:
        cur.execute("SET time_zone = '-05:00'")
    return con


def publicar(sufijo, datos, retain=False):
    if not estado['mqtt']:
        print('Aviso: MQTT sin conexion. Se guardo en SQL pero no se notifico.')
        return False
    mensaje = json.dumps(datos, ensure_ascii=False, default=str)
    info = client.publish(BASE + '/' + sufijo, mensaje, qos=0, retain=retain)
    return info.rc == mqtt.MQTT_ERR_SUCCESS


def publicar_estado_reserva(accion, reg):
    # MQTT como aviso, no como base primaria de datos.
    # El puente anterior ignora estos mensajes (sufijo reserva/estado).
    publicar('reserva/estado', {
        'salon': SALON, 'estado': accion, 'fecha': str(reg['fecha_uso']),
        'inicio': str(reg['hora_inicio']), 'fin': str(reg['hora_fin'])
    }, retain=True)


def guardar_historial(cur, accion, reg):
    # Se inserta junto a la transaccion de reserva para no depender del puente.
    cur.execute(
        'INSERT INTO reservas (salon, estado, id_estudiante, nombre, codigo, motivo, '
        'fecha_uso, hora_inicio, hora_fin) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',
        (SALON, accion, reg['id_estudiante'], reg['nombre'], reg['codigo'],
         reg['motivo'], reg['fecha_uso'], reg['hora_inicio'], reg['hora_fin'])
    )


def autorizacion(uid):
    # Se ejecuta en el PC; registra el primer ingreso valido en SQL.
    # Solo un RFID permitido cuenta como llegada confirmada del reservante.
    persona = por_uid.get(uid)
    if persona is None or not persona['activo']:
        return False, 'carne_no_registrado', ''
    con = db()
    try:
        now = ahora_bogota()
        with con.cursor() as cur:
            cur.execute(
                "SELECT id, id_estudiante, fecha_uso, hora_inicio, hora_fin "
                "FROM reservas_control WHERE salon=%s AND id_estudiante=%s "
                "AND estado='reservado' AND fecha_uso=%s "
                "ORDER BY hora_inicio LIMIT 30 FOR UPDATE",
                (SALON, persona['id'], now.date())
            )
            filas = cur.fetchall()
            vigente = next((f for f in filas if horario_vigente(
                f['fecha_uso'], f['hora_inicio'], f['hora_fin'], now)), None)
            if vigente is not None:
                cur.execute(
                    'UPDATE reservas_control SET ingreso_confirmado_en=COALESCE(ingreso_confirmado_en,NOW()) '
                    "WHERE id=%s AND estado='reservado'", (vigente['id'],)
                )
                con.commit()
                return True, 'reserva_vigente', persona['id']
            con.rollback()
        return False, 'fuera_de_horario_o_sin_reserva', persona['id']
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def al_mensaje(cli, userdata, msg):
    suffix = msg.topic[len(BASE) + 1:]
    try:
        if suffix == 'acceso/solicitud' and msg.retain:
            return  # Nunca ejecutar una solicitud de acceso retenida.
        if suffix == 'conexion':
            with lock:
                estado['pico'] = msg.payload.decode('utf-8', 'replace')
        elif suffix == 'ocupacion':
            d = json.loads(msg.payload.decode('utf-8'))
            with lock:
                ahora = time.monotonic()
                filtro_radar.registrar(d, ahora)
                monitor_presencia.registrar(d, ahora_bogota(), ahora)
                estado['radar'] = d if filtro_radar.personas is not None else None
                estado['radar_t'] = ahora
        elif suffix == 'eventos':
            d = json.loads(msg.payload.decode('utf-8'))
            with lock:
                estado['ultimo_evento'] = d.get('tipo', 'Evento')
        elif suffix == 'acceso/solicitud':
            d = json.loads(msg.payload.decode('utf-8'))
            solicitud = str(d.get('solicitud_id', ''))[:50]
            uid = str(d.get('uid', '')).upper().strip()
            if not solicitud or len(uid) > 30 or len(uid) < 8:
                return
            try:
                permitido, motivo, estudiante_id = autorizacion(uid)
            except Exception as exc:
                print('Error consultando autorizacion:', exc)
                permitido, motivo, estudiante_id = False, 'error_servidor', ''
            # El UID no va en la respuesta, se correlaciona con la solicitud_id.
            publicar('acceso/respuesta', {
                'solicitud_id': solicitud, 'permitido': permitido,
                'motivo': motivo, 'id': estudiante_id
            }, retain=False)
    except Exception as exc:
        print('Error procesando topic {}: {}'.format(suffix, exc))


def al_conectar(cli, userdata, flags, reason_code, properties):
    ok = (reason_code == 0)
    with lock:
        estado['mqtt'] = ok
    if ok:
        for suf in ('acceso/solicitud', 'conexion', 'ocupacion', 'eventos'):
            cli.subscribe(BASE + '/' + suf, qos=0)
        print('Servidor web conectado a Mosquitto')
    else:
        print('Broker rechazo conexion:', reason_code)


def al_desconectar(cli, userdata, disconnect_flags, reason_code, properties):
    with lock:
        estado['mqtt'] = False


# ---------- Supervisor: 10 min sin llegada y presencia no programada ----------

def convertir_hora_sql(valor):
    # PyMySQL devuelve datetime.timedelta para TIME.
    if isinstance(valor, timedelta):
        secs = int(valor.total_seconds())
        return hora_tipo(secs // 3600, (secs // 60) % 60, secs % 60)
    if isinstance(valor, str):
        return hora_tipo.fromisoformat(valor)
    return valor


def hora_de_inicio(fecha, valor):
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)
    return datetime.combine(fecha, convertir_hora_sql(valor), tzinfo=ahora_bogota().tzinfo)


def actualiza_alerta(cur, tipo, activa, personas, detalle, reserva_id=None):
    """Abre una unica alerta activa por tipo y cierra la anterior al normalizarse."""
    cur.execute(
        "SELECT id FROM alertas_salon WHERE salon=%s AND tipo=%s "
        "AND estado='activa' ORDER BY id DESC LIMIT 1 FOR UPDATE",
        (SALON, tipo)
    )
    fila = cur.fetchone()
    if activa and fila is None:
        cur.execute(
            "INSERT INTO alertas_salon "
            "(salon,tipo,estado,personas,reserva_id,detalle) "
            "VALUES (%s,%s,'activa',%s,%s,%s)",
            (SALON, tipo, personas, reserva_id, detalle)
        )
        return 'nueva'
    if not activa and fila is not None:
        cur.execute(
            "UPDATE alertas_salon SET estado='resuelta',resuelta_en=NOW() WHERE id=%s",
            (fila['id'],)
        )
        return 'resuelta'
    return None


def supervisar_una_vez():
    """Libera por RFID no presentado o por abandono tras ingreso validado.

    Reglas:
      - Sin ingreso RFID durante 10 min: liberar AUN SI radar detecta objetivos.
      - Con ingreso RFID: solo liberar con 10 min de cero objetivos confirmados.
      - En ambos casos: NO liberar si hubo desconexion o faltan lecturas validas.
      - Si radar observa presencia sin ingreso RFID, generar alerta en Grafana.
    """
    now = ahora_bogota()
    mono = time.monotonic()
    with lock:
        disponible = bool(estado['mqtt']) and monitor_presencia.actual(mono)
        presencia = disponible and monitor_presencia.presencia_confirmada(now, mono)
        estado_radar, _, _ = filtro_radar.consultar(mono)
        cantidad = monitor_presencia.ultimo_n if disponible else None
        from copy import copy
        muestras = copy(monitor_presencia.lecturas)

    # Trabajar con una copia del monitor: no mantener el candado MQTT mientras
    # MariaDB hace consultas. Las lecturas son instantes de recepcion en el PC.
    ventana = MonitorPresencia(max_edad_seg=RADAR_MAX_EDAD_SEG,
        plazo_llegada_seg=PLAZO_SEG, alerta_presencia_seg=20)
    ventana.lecturas.extend(muestras)
    if muestras:
        ventana.ultima_t_monotonic = muestras[-1][1]
        ventana.ultimo_n = muestras[-1][2]

    flujo_datos_ok = (disponible and
                      ventana.telemetria_continua_reciente(now, mono, segundos=PLAZO_SEG))
    ausencia_10min = (disponible and
                     ventana.ausencia_continua_reciente(now, mono, segundos=PLAZO_SEG))

    con = db()
    publicaciones = []
    nuevas_alertas = []
    try:
        with con.cursor() as cur:
            cur.execute(
                "SELECT * FROM reservas_control WHERE salon=%s AND estado='reservado' "
                "AND fecha_uso=%s AND hora_inicio<=%s AND hora_fin>%s FOR UPDATE",
                (SALON, now.date(), now.time(), now.time())
            )
            vigentes = cur.fetchall()
            cur.execute(
                "SELECT id FROM horario_base WHERE salon=%s AND dia_semana=%s "
                "AND activo=1 AND inicio<=%s AND fin>%s LIMIT 1",
                (SALON, now.weekday(), now.time(), now.time())
            )
            hay_clase = cur.fetchone() is not None

            # Primero procesar la liberacion de reservas vigentes.
            restantes = []
            for reg in vigentes:
                inicio = hora_de_inicio(reg['fecha_uso'], reg['hora_inicio'])
                motivo = motivo_liberacion(
                    (now - inicio).total_seconds(),
                    reg.get('ingreso_confirmado_en') is not None,
                    flujo_datos_ok, ausencia_10min, plazo_seg=PLAZO_SEG
                )
                if motivo is None:
                    restantes.append(reg)
                    continue

                cur.execute(
                    "UPDATE reservas_control SET estado='liberado', liberado_en=NOW(), "
                    "motivo_liberacion=%s WHERE id=%s AND estado='reservado' "
                    "AND ingreso_confirmado_en <=> %s",
                    (motivo, reg['id'], reg.get('ingreso_confirmado_en'))
                )
                if cur.rowcount != 1:
                    # La llegada pudo registrarse durante esta transaccion:
                    # en ese caso, no se debe liberar por no-show.
                    restantes.append(reg)
                    continue
                guardar_historial(cur, 'liberado', reg)
                cur.execute(
                    "INSERT INTO alertas_salon (salon,tipo,estado,reserva_id,detalle) "
                    "VALUES (%s,'liberacion_automatica','informativa',%s,%s)",
                    (SALON, reg['id'], 'Reserva liberada por ' + motivo)
                )
                publicaciones.append(reg)

            # Presencia durante una reserva activa SIN ingreso del carné
            # registrado. No implica que la identidad real sea conocida.
            sin_rfid = bool(restantes) and all(
                r.get('ingreso_confirmado_en') is None for r in restantes)
            alerta_sin_rfid = presencia_sin_confirmacion(
                hay_clase, bool(restantes), not sin_rfid, presencia)
            # La alerta solo se cierra con situacion regularizada o una
            # ventana valida de 60 s sin objetivos. Un corte MQTT NO es vacio.
            res1 = None
            if alerta_sin_rfid:
                res1 = actualiza_alerta(
                    cur, 'presencia_sin_ingreso_rfid', True, cantidad,
                    'Radar detecta objetivos durante una reserva sin ingreso RFID confirmado',
                    restantes[0]['id'] if restantes else None
                )
            elif (not restantes or not sin_rfid or hay_clase or
                  (disponible and estado_radar == 'posiblemente_vacio')):
                res1 = actualiza_alerta(
                    cur, 'presencia_sin_ingreso_rfid', False, cantidad,
                    'Situacion normalizada')
            if res1 == 'nueva':
                nuevas_alertas.append('Presencia sin ingreso RFID confirmado')

            # Si se libera la reserva y el radar sigue viendo objetivos,
            # generar una alerta de presencia fuera de programacion.
            sin_programacion = not restantes and not hay_clase
            alerta_fuera = sin_programacion and presencia
            # No cerrar alertas solo por perdida de telemetria.
            if (disponible and estado_radar == 'posiblemente_vacio') or not sin_programacion:
                actualiza_alerta(cur, 'presencia_sin_programacion', False, cantidad,
                                'Situacion normalizada')
            elif alerta_fuera:
                res2 = actualiza_alerta(
                    cur, 'presencia_sin_programacion', True, cantidad,
                    'Radar detecta objetivos sin clase ni reserva vigente')
                if res2 == 'nueva':
                    nuevas_alertas.append('Presencia fuera de programacion')
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

    for reg in publicaciones:
        print('[SUPERVISION] Reserva liberada automaticamente:', reg['id'],
              '(sin RFID o desocupacion)')
        publicar_estado_reserva('liberado', reg)
    for aviso in nuevas_alertas:
        print('[ALERTA]', aviso, '- Salon', SALON)

def bucle_supervisor():
    while True:
        try:
            supervisar_una_vez()
        except Exception as exc:
            print('[SUPERVISION] Error:', exc)
        time.sleep(3)


client.on_connect = al_conectar
client.on_disconnect = al_desconectar
client.on_message = al_mensaje
client.reconnect_delay_set(min_delay=1, max_delay=15)
client.connect_async(MQTT_HOST, MQTT_PUERTO, keepalive=45)
client.loop_start()


def sesion_ok():
    return session.get('portal') is True


def autorizada():
    # Se solicita token CSRF para cada POST autenticado.
    return (sesion_ok() and hmac.compare_digest(
        str(request.headers.get('X-CSRF-Token', '')),
        str(session.get('csrf', 'NO-CSRF'))
    ))


def rechazar(mensaje, status):
    return jsonify(ok=False, mensaje=mensaje), status


@app.get('/login')
def login():
    return render_template('login.html')


@app.post('/login')
def login_post():
    clave = request.form.get('clave', '')
    if not hmac.compare_digest(clave, PORTAL_CLAVE):
        return render_template('login.html', error='Clave incorrecta'), 403
    session.clear()
    session.permanent = True
    session['portal'] = True
    session['csrf'] = secrets.token_hex(20)
    return redirect('/')


@app.post('/logout')
def salir():
    if not autorizada():
        return rechazar('Sesion o token invalido', 403)
    session.clear()
    return jsonify(ok=True)


@app.get('/')
def inicio():
    if not sesion_ok():
        return redirect('/login')
    return render_template('index.html', csrf=session['csrf'], salon=SALON,
                           requiere_radar=REQUIERE_RADAR)


@app.get('/api/estado')
def api_estado():
    if not sesion_ok():
        return rechazar('Inicia sesion', 401)
    ahora = ahora_bogota()
    con = db()
    try:
        with con.cursor() as cur:
            cur.execute(
                "SELECT id, fecha_uso, hora_inicio, hora_fin FROM reservas_control "
                "WHERE salon=%s AND estado='reservado' AND fecha_uso BETWEEN %s AND %s "
                "ORDER BY fecha_uso, hora_inicio LIMIT 25",
                (SALON, ahora.date(), ahora.date() + timedelta(days=30))
            )
            reservas = cur.fetchall()
    finally:
        con.close()
    horarios = [
        {'id': r['id'], 'fecha': str(r['fecha_uso']),
         'inicio': str(r['hora_inicio'])[:5], 'fin': str(r['hora_fin'])[:5]}
        for r in reservas
    ]
    vigente = any(horario_vigente(r['fecha_uso'], r['hora_inicio'], r['hora_fin'], ahora) for r in reservas)
    with lock:
        m = estado['mqtt']
        radar_estado, confirmados, pendientes = filtro_radar.consultar(time.monotonic())
        if not m:
            radar_estado = 'sin_datos'
        p = estado['pico']
        evento = estado['ultimo_evento']
        n = filtro_radar.personas if radar_estado != 'sin_datos' else None
    return jsonify(ok=True, salon=SALON, estado='reservado' if vigente else 'sin_reserva_actual',
                   horarios=horarios, radar_personas=n,
                   radar_valido=radar_estado != 'sin_datos', pico=p, mqtt=m, evento=evento,
                   radar_estado=radar_estado, radar_vacio_seg=int(confirmados),
                   radar_pendiente_seg=int(math.ceil(pendientes)),
                   requiere_radar=REQUIERE_RADAR,
                   hora_servidor=ahora.strftime('%Y-%m-%d %H:%M:%S'))


@app.get('/api/agenda')
def api_agenda():
    """Muestra solo franjas disponibles, clases y reservas anonimizadas."""
    if not sesion_ok():
        return rechazar('Inicia sesion', 401)
    hoy = ahora_bogota()
    texto_fecha = str(request.args.get('fecha', hoy.date().isoformat()))
    try:
        if len(texto_fecha) != 10:
            raise ValueError()
        fecha = date.fromisoformat(texto_fecha)
        if fecha < hoy.date() or fecha > hoy.date() + timedelta(days=30):
            raise ValueError()
    except (ValueError, TypeError):
        return rechazar('La fecha debe estar entre hoy y los proximos 30 dias', 400)

    con = db()
    try:
        with con.cursor() as cur:
            cur.execute(
                "SELECT inicio, fin FROM horario_base WHERE salon=%s "
                "AND dia_semana=%s AND activo=1 ORDER BY inicio",
                (SALON, fecha.weekday())
            )
            clases = cur.fetchall()
            cur.execute(
                "SELECT hora_inicio AS inicio, hora_fin AS fin "
                "FROM reservas_control WHERE salon=%s AND fecha_uso=%s "
                "AND estado='reservado' ORDER BY hora_inicio",
                (SALON, fecha)
            )
            reservas = cur.fetchall()
    finally:
        con.close()
    agenda = generar_bloques(fecha, clases, reservas, hoy)
    # Las franjas cercanas dependen tambien del radar actual (filtro 60 s).
    # Las franjas futuras NO se bloquean por una medicion tomada hoy.
    if REQUIERE_RADAR:
        with lock:
            radar_estado, _, _ = filtro_radar.consultar(time.monotonic())
            if not estado['mqtt']:
                radar_estado = 'sin_datos'
        if radar_estado != 'posiblemente_vacio':
            for franja in agenda['franjas']:
                if franja['estado'] == 'libre' and es_proxima(
                        fecha, hora_tipo.fromisoformat(franja['inicio']), hoy):
                    franja['estado'] = 'radar'
                    franja['etiqueta'] = 'Verificando radar'
            agenda['resumen']['radar'] = sum(
                f['estado'] == 'radar' for f in agenda['franjas'])
            agenda['resumen']['libre'] -= agenda['resumen']['radar']
    return jsonify(ok=True, salon=SALON, **agenda)


@app.post('/api/reservar')
def reservar():
    if not autorizada():
        return rechazar('Sesion o token invalido', 403)
    try:
        datos = validar_reserva(request.form)
    except ValueError as exc:
        return rechazar(str(exc), 400)
    persona = por_codigo.get(datos['codigo'])
    if persona is None or not persona['activo']:
        return rechazar('Codigo estudiantil no registrado o inactivo', 403)
    with lock:
        radar_estado, confirmados, pendientes = filtro_radar.consultar(time.monotonic())
        broker_ok = estado['mqtt']
    # Aplicar radar SOLO a una reserva que empieza en los proximos 30 min.
    # Una lectura de hoy no predice si el salon estara vacio manana.
    if REQUIERE_RADAR and es_proxima(datos['fecha'], datos['inicio'], ahora_bogota()):
        if not broker_ok or radar_estado == 'sin_datos':
            return rechazar('Radar sin datos recientes o MQTT desconectado', 409)
        if radar_estado == 'ocupado':
            return rechazar('Salon ocupado: radar detecta objetivos', 409)
        if radar_estado == 'verificando':
            return rechazar('Verificando salon vacio: faltan {} s de lecturas validas sin objetivos'.format(
                int(math.ceil(pendientes))), 409)

    con = db()
    bloqueo = False
    try:
        with con.cursor() as cur:
            cur.execute("SELECT GET_LOCK(%s, 5) AS lock_ok", ('umng-reserva-' + SALON,))
            bloqueo = cur.fetchone()['lock_ok'] == 1
            if not bloqueo:
                return rechazar('Servidor ocupado, intenta de nuevo', 503)
            # La clase simulada bloquea ese horario aunque no haya reservas.
            cur.execute(
                "SELECT id FROM horario_base WHERE salon=%s AND dia_semana=%s "
                "AND activo=1 AND inicio < %s AND fin > %s LIMIT 1",
                (SALON, datos['fecha'].weekday(), datos['fin'], datos['inicio'])
            )
            if cur.fetchone():
                return rechazar('Horario ocupado por una clase programada', 409)
            cur.execute(
                "SELECT id FROM reservas_control WHERE salon=%s AND fecha_uso=%s "
                "AND estado='reservado' AND hora_inicio < %s AND hora_fin > %s LIMIT 1",
                (SALON, datos['fecha'], datos['fin'], datos['inicio'])
            )
            if cur.fetchone():
                return rechazar('Ya hay una reserva en ese horario', 409)
            cur.execute(
                "INSERT INTO reservas_control (salon,id_estudiante,codigo,nombre,motivo,fecha_uso,hora_inicio,hora_fin,estado) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'reservado')",
                (SALON, persona['id'], persona['codigo'], datos['nombre'], datos['motivo'],
                 datos['fecha'], datos['inicio'], datos['fin'])
            )
            rid = cur.lastrowid
            guardar_historial(cur, 'reservado', {
                'id_estudiante': persona['id'], 'nombre': datos['nombre'],
                'codigo': datos['codigo'], 'motivo': datos['motivo'],
                'fecha_uso': datos['fecha'], 'hora_inicio': datos['inicio'],
                'hora_fin': datos['fin']
            })
        con.commit()
    except Exception as exc:
        con.rollback()
        print('Error guardando reserva:', exc)
        return rechazar('No fue posible guardar la reserva', 500)
    finally:
        try:
            if bloqueo:
                with con.cursor() as cur:
                    cur.execute("SELECT RELEASE_LOCK(%s)", ('umng-reserva-' + SALON,))
        finally:
            con.close()

    registro = {'id_estudiante': persona['id'], 'nombre': datos['nombre'],
                'codigo': datos['codigo'], 'motivo': datos['motivo'],
                'fecha_uso': datos['fecha'], 'hora_inicio': datos['inicio'], 'hora_fin': datos['fin']}
    publicar_estado_reserva('reservado', registro)
    return jsonify(ok=True, reserva_id=rid,
                   mensaje='Reserva confirmada. Tu carne solo se autorizara dentro del horario indicado.'), 201


@app.post('/api/admin/cancelar')
def cancelar():
    if not autorizada():
        return rechazar('Sesion o token invalido', 403)
    if not hmac.compare_digest(str(request.form.get('pin', '')), ADMIN_PIN):
        return rechazar('PIN administrativo incorrecto', 403)
    try:
        rid = int(request.form.get('reserva_id', '0'))
        assert rid > 0
    except (ValueError, AssertionError):
        return rechazar('ID de reserva invalido', 400)
    con = db()
    try:
        with con.cursor() as cur:
            cur.execute(
                "SELECT * FROM reservas_control WHERE id=%s AND salon=%s AND estado='reservado' FOR UPDATE",
                (rid, SALON)
            )
            registro = cur.fetchone()
            if registro is None:
                con.rollback()
                return rechazar('Reserva no encontrada o ya cancelada', 404)
            cur.execute(
                "UPDATE reservas_control SET estado='cancelado',cancelado_en=NOW() "
                "WHERE id=%s AND estado='reservado'", (rid,)
            )
            guardar_historial(cur, 'cancelado', registro)
        con.commit()
    except Exception as exc:
        con.rollback()
        print('Error cancelando:', exc)
        return rechazar('Error cancelando reserva', 500)
    finally:
        con.close()
    publicar_estado_reserva('cancelado', registro)
    return jsonify(ok=True, mensaje='Reserva cancelada; el horario queda disponible')


if __name__ == '__main__':
    print('Servidor reservas UMNG: http://127.0.0.1:8080')
    print('Zona horaria: America/Bogota. Estudiantes cargados:', len(estudiantes))
    print('Radar obligatorio para reserva:', REQUIERE_RADAR)
    print('Filtro de vacio continuo:', TIEMPO_VACIO_SEG, 'segundos')
    print('Supervisor: sin RFID {} min => libera con o sin presencia; alerta ingreso no confirmado'.format(PLAZO_LIBERACION_MIN))
    threading.Thread(target=bucle_supervisor, daemon=True).start()
    serve(app, host='127.0.0.1', port=8080, threads=6)
