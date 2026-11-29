"""Validaciones puras de fecha y horario de reservas (zona America/Bogota)."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo
import re

BOGOTA = ZoneInfo('America/Bogota')


def ahora_bogota():
    return datetime.now(BOGOTA)


def validar_reserva(datos, ahora=None):
    ahora = ahora or ahora_bogota()
    nombre = str(datos.get('nombre', '')).strip()
    codigo = str(datos.get('codigo', '')).strip()
    motivo = str(datos.get('motivo', '')).strip()
    if not nombre or not codigo or not motivo:
        raise ValueError('Completa nombre, codigo y motivo')
    if len(nombre) > 70 or len(codigo) > 24 or len(motivo) > 200:
        raise ValueError('Uno de los campos es demasiado largo')
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(datos.get('fecha', ''))):
        raise ValueError('Fecha invalida (AAAA-MM-DD)')
    if not re.fullmatch(r'\d{2}:\d{2}', str(datos.get('inicio', ''))) or not re.fullmatch(r'\d{2}:\d{2}', str(datos.get('fin', ''))):
        raise ValueError('Horas invalidas (HH:MM)')
    try:
        fecha = date.fromisoformat(str(datos['fecha']))
        inicio = time.fromisoformat(str(datos['inicio']))
        fin = time.fromisoformat(str(datos['fin']))
    except (ValueError, KeyError, TypeError):
        raise ValueError('Fecha u hora incorrecta')
    if inicio >= fin:
        raise ValueError('La hora final debe ser posterior a la inicial')
    # Solo franjas de 30 minutos dentro del horario de servicio.
    if inicio < time(7, 0) or fin > time(22, 0):
        raise ValueError('El horario permitido es de 07:00 a 22:00')
    if inicio.minute % 30 or fin.minute % 30 or inicio.second or fin.second:
        raise ValueError('Selecciona horas en intervalos de 30 minutos')
    if fecha < ahora.date() or fecha > ahora.date() + timedelta(days=30):
        raise ValueError('Solo se permiten reservas desde hoy hasta los proximos 30 dias')
    fecha_hora_inicio = datetime.combine(fecha, inicio, tzinfo=BOGOTA)
    if fecha_hora_inicio <= ahora:
        raise ValueError('La hora inicial debe estar en el futuro')
    return {
        'nombre': nombre, 'codigo': codigo, 'motivo': motivo,
        'fecha': fecha, 'inicio': inicio, 'fin': fin
    }


def horario_vigente(fecha_uso, inicio, fin, ahora=None):
    ahora = ahora or ahora_bogota()
    if isinstance(fecha_uso, str):
        fecha_uso = date.fromisoformat(fecha_uso)
    if isinstance(inicio, str):
        inicio = time.fromisoformat(inicio)
    if isinstance(fin, str):
        fin = time.fromisoformat(fin)
    # MariaDB puede devolver timedelta para campos TIME.
    if isinstance(inicio, timedelta):
        secs = int(inicio.total_seconds())
        inicio = time(secs // 3600, (secs // 60) % 60, secs % 60)
    if isinstance(fin, timedelta):
        secs = int(fin.total_seconds())
        fin = time(secs // 3600, (secs // 60) % 60, secs % 60)
    return (ahora.date() == fecha_uso and inicio <= ahora.time().replace(tzinfo=None) < fin)
