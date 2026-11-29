# Asociar los 15 UID de estudiantes.json con codigos estudiantiles.
# Ejecutar UNA VEZ desde Thonny con MicroPython en la Raspberry Pi Pico 2W.
# No necesita el modulo RC522 conectado.
import json
import os

ARCHIVO = 'estudiantes.json'
TEMPORAL = 'estudiantes_codigos.tmp'
RESPALDO = 'estudiantes_codigos.bak'
MAX_ESTUDIANTES = 15


def existe(ruta):
    try:
        os.stat(ruta)
        return True
    except OSError:
        return False


def leer_json(ruta):
    with open(ruta, 'r') as f:
        return json.load(f)


def validar_base(datos):
    if not isinstance(datos, dict) or not datos:
        raise ValueError('La base debe ser un diccionario no vacio')
    if len(datos) > MAX_ESTUDIANTES:
        raise ValueError('Hay mas de 15 registros; revise el archivo')
    uids = set()
    codigos = set()
    for identificador, ficha in datos.items():
        if not isinstance(ficha, dict):
            raise ValueError('Registro invalido: ' + str(identificador))
        uid = ficha.get('uid')
        if not isinstance(uid, str) or not uid.strip():
            raise ValueError('Falta UID de ' + str(identificador))
        uid = uid.upper().strip()
        if uid in uids:
            raise ValueError('UID duplicado: ' + uid)
        uids.add(uid)
        codigo = ficha.get('codigo', '')
        if codigo is None:
            codigo = ''
        if not isinstance(codigo, str):
            codigo = str(codigo)
        codigo = codigo.strip()
        if codigo:
            if codigo in codigos:
                raise ValueError('Codigo estudiantil duplicado: ' + codigo)
            codigos.add(codigo)
            ficha['codigo'] = codigo


def guardar_seguro(datos):
    # Primero preparar el JSON nuevo y verificar que se puede volver a leer.
    with open(TEMPORAL, 'w') as f:
        json.dump(datos, f)
    comprobado = leer_json(TEMPORAL)
    if comprobado != datos:
        raise ValueError('Error verificando archivo temporal')
    # Conservar el archivo original como respaldo durante el cambio.
    # Si se interrumpe el proceso, NO se sobreescribe el original automaticamente.
    if existe(RESPALDO):
        raise OSError('Ya existe ' + RESPALDO + '. Revise el respaldo antes de continuar.')
    os.rename(ARCHIVO, RESPALDO)
    try:
        os.rename(TEMPORAL, ARCHIVO)
    except Exception:
        if not existe(ARCHIVO) and existe(RESPALDO):
            os.rename(RESPALDO, ARCHIVO)
        raise
    # El respaldo se conserva para recuperacion manual.


if not existe(ARCHIVO):
    # El archivo podria estar ausente tras un corte durante una escritura.
    raise OSError('No se encontro estudiantes.json. Revise los archivos y respaldos.')

datos = leer_json(ARCHIVO)
validar_base(datos)
print('===========================================')
print(' ASOCIAR UID Y CODIGO ESTUDIANTIL - UMNG')
print('===========================================')
print('Estudiantes registrados:', len(datos))
print('El cambio solo se guarda al finalizar.')
print('Pulse ENTER sobre un codigo existente para conservarlo.')
print('Escriba SALIR para cancelar SIN guardar.')
print('')

codigos_usados = {}
for identificador, ficha in datos.items():
    codigo = ficha.get('codigo', '')
    if codigo:
        codigos_usados[codigo] = identificador

pendientes = 0
for identificador, ficha in datos.items():
    uid = ficha['uid']
    actual = ficha.get('codigo', '')
    while True:
        print('-------------------------------------------')
        print('ID:', identificador)
        if actual:
            print('Codigo actual:', actual)
        entrada = input('UID: {} Que codigo es el asociado?: '.format(uid)).strip()
        if entrada.upper() == 'SALIR':
            print('Operacion cancelada. No se modifico el JSON.')
            raise SystemExit
        if not entrada:
            if actual:
                print('Se conserva el codigo:', actual)
                break
            print('Escriba un codigo; no puede quedar vacio.')
            continue
        # Se admiten digitos para codigo estudiantil; guardarlo como texto preserva ceros iniciales.
        if not entrada.isdigit():
            print('Codigo invalido: ingrese solo digitos.')
            continue
        if len(entrada) > 24:
            print('Codigo demasiado largo (maximo 24 digitos).')
            continue
        otro = codigos_usados.get(entrada)
        if otro is not None and otro != identificador:
            print('Ese codigo ya esta asociado a', otro)
            continue
        if actual and codigos_usados.get(actual) == identificador:
            del codigos_usados[actual]
        codigos_usados[entrada] = identificador
        ficha['codigo'] = entrada
        print('Asociacion:', identificador, '->', entrada)
        break
    pendientes += 1

print('')
print('Se prepararon', pendientes, 'registros.')
print('Se revisaron', len(codigos_usados), 'codigos unicos.')
if len(codigos_usados) != len(datos):
    raise ValueError('Quedaron registros sin codigo: no se guardo ningun cambio.')
print('Revise los codigos ANTES de confirmar.')
for identificador, ficha in datos.items():
    print(identificador, ficha['uid'], '->', ficha['codigo'])
confirmacion = input('Escriba GUARDAR para actualizar estudiantes.json: ').strip()
if confirmacion != 'GUARDAR':
    print('Cancelado. Se mantiene el JSON original.')
else:
    validar_base(datos)
    guardar_seguro(datos)
    print('EXITO: estudiantes.json actualizado')
    print('Respaldo anterior:', RESPALDO)
    print('Total de estudiantes:', len(datos))
    print('No vuelva a ejecutar este programa para registrar sin necesidad.')
