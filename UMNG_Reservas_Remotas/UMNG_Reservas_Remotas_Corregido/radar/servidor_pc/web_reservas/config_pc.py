# Copiar como config_pc.py en esta carpeta y editar.
# No publicar ni compartir el archivo con contrasenas.
MQTT_HOST = '127.0.0.1'
MQTT_PUERTO = 1883
MQTT_USUARIO = None       # Configurar si habilitan usuarios de Mosquitto
MQTT_CLAVE = None
DB_HOST = 'localhost'
DB_USUARIO = 'umng'
DB_CLAVE = 'umng2026'
DB_BASE = 'umng_salones'
# Usar contrasenas independientes, largas y distintas.
PORTAL_CLAVE = 'ComDigital-2026-UMNG'
ADMIN_PIN = 'Admin298371'
FLASK_SECRET = 'f3d0a85411e199179fbae752c0c9b3d92c59490df7cc19516bfe98241a41197e'
COOKIE_SEGURO = True   # False en pruebas http://localhost; True solo HTTPS publico
SALON = '101'
REQUIERE_RADAR = True  # False mientras no este validado, sin afirmar vacio fisico
RADAR_MAX_EDAD_SEG = 20
PLAZO_LIBERACION_MIN = 10