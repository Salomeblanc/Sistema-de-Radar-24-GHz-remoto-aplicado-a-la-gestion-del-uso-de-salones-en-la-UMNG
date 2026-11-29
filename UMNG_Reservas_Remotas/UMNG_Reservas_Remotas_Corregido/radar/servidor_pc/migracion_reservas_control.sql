-- Ejecutar UNA VEZ en CMD: mysql.exe -u root -p < migracion_reservas_control.sql
-- NO borra las tablas existentes ni las reservas historicas de Grafana.
CREATE DATABASE IF NOT EXISTS umng_salones CHARACTER SET utf8mb4;
USE umng_salones;

CREATE TABLE IF NOT EXISTS reservas_control (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  salon VARCHAR(10) NOT NULL,
  id_estudiante VARCHAR(10) NOT NULL,
  codigo VARCHAR(24) NOT NULL,
  nombre VARCHAR(70) NOT NULL,
  motivo VARCHAR(200) NOT NULL,
  fecha_uso DATE NOT NULL,
  hora_inicio TIME NOT NULL,
  hora_fin TIME NOT NULL,
  estado VARCHAR(20) NOT NULL DEFAULT 'reservado',
  creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  cancelado_en DATETIME NULL,
  INDEX idx_horario (salon, fecha_uso, estado, hora_inicio, hora_fin)
);

-- El usuario umng ya existe en la instalacion anterior; se amplian permisos
-- solamente para gestionar reservas_control. Grafana puede seguir leyendo.
GRANT SELECT, INSERT, UPDATE ON umng_salones.reservas_control TO 'umng'@'localhost';
FLUSH PRIVILEGES;
