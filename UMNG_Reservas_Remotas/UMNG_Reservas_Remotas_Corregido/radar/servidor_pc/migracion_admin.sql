-- Ejecute desde una consola CMD con mysql.exe -u root -p < migracion_admin.sql
-- No borra datos existentes ni cambia las seis tablas de la aplicacion.
USE umng_salones;
CREATE TABLE IF NOT EXISTS admin_comandos (
    solicitud_id VARCHAR(40) NOT NULL PRIMARY KEY,
    salon VARCHAR(10) NOT NULL,
    accion VARCHAR(20) NOT NULL,
    resultado VARCHAR(40) NOT NULL,
    reserva_id BIGINT NULL,
    fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_admin_salon_fecha (salon, fecha_hora)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
GRANT SELECT, INSERT, UPDATE ON umng_salones.admin_comandos TO 'umng'@'localhost';
FLUSH PRIVILEGES;
