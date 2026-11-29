"""Agenda visible del salon 101: horas de 07:00 a 22:00, bloques de 30 min.

La agenda semanal (clases) se lee de MariaDB y se combina con reservas reales.
El radar NO es una fuente de horarios futuros: sirve para comprobacion fisica
inmediata. No se envian identidades de otros estudiantes al navegador.
"""
from datetime import date, datetime, time, timedelta

APERTURA_MIN = 7 * 60
CIERRE_MIN = 22 * 60
PASO_MIN = 30


def a_minutos(valor):
    """Acepta TIME de MariaDB (timedelta), datetime.time y HH:MM[:SS]."""
    if isinstance(valor, timedelta):
        return int(valor.total_seconds() // 60)
    if isinstance(valor, time):
        return 60 * valor.hour + valor.minute
    if isinstance(valor, str):
        partes = valor.split(':')
        if len(partes) not in (2, 3):
            raise ValueError('Hora invalida: ' + valor)
        return 60 * int(partes[0]) + int(partes[1])
    raise TypeError('Tipo de hora no soportado: ' + str(type(valor)))


def hhmm(minutos):
    return '{:02d}:{:02d}'.format(minutos // 60, minutos % 60)


def se_solapan(a, b, c, d):
    """Rangos semiabiertos [a,b) y [c,d)."""
    return a < d and b > c


def generar_bloques(fecha, clases, reservas, ahora):
    """Devuelve 30 franjas de 30 min y conteos. Sin datos personales."""
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)
    lista_clases = [(a_minutos(f['inicio']), a_minutos(f['fin'])) for f in clases]
    lista_reservas = [(a_minutos(f['inicio']), a_minutos(f['fin'])) for f in reservas]
    minutos_actuales = ahora.hour * 60 + ahora.minute + (1 if (ahora.second or ahora.microsecond) else 0)
    franjas = []
    for inicio in range(APERTURA_MIN, CIERRE_MIN, PASO_MIN):
        fin = inicio + PASO_MIN
        # Conservar el estado institucional y reservado, incluso si ya paso.
        if any(se_solapan(inicio, fin, a, b) for a, b in lista_clases):
            estado = 'clase'
            descripcion = 'Clase programada'
        elif any(se_solapan(inicio, fin, a, b) for a, b in lista_reservas):
            estado = 'reservado'
            descripcion = 'Reservado'
        elif fecha < ahora.date() or (fecha == ahora.date() and inicio < minutos_actuales):
            estado = 'pasado'
            descripcion = 'Horario finalizado'
        else:
            estado = 'libre'
            descripcion = 'Disponible'
        franjas.append({'inicio': hhmm(inicio), 'fin': hhmm(fin),
                        'estado': estado, 'etiqueta': descripcion})
    resumen = {tipo: sum(f['estado'] == tipo for f in franjas)
               for tipo in ('libre', 'clase', 'reservado', 'pasado')}
    return {'fecha': fecha.isoformat(), 'desde': '07:00', 'hasta': '22:00',
            'intervalo_min': PASO_MIN, 'franjas': franjas, 'resumen': resumen}


def es_proxima(fecha, inicio, ahora, ventana_min=30):
    """Radar solo para una entrada inminente, no para una reserva futura."""
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)
    dt = datetime.combine(fecha, inicio, tzinfo=ahora.tzinfo)
    segundos = (dt - ahora).total_seconds()
    return 0 < segundos <= ventana_min * 60
