-- base_datos.sql - Tablas en MariaDB para guardar lo que llega por MQTT
-- Ejecutar:  mysql -u root -p < base_datos.sql
CREATE DATABASE IF NOT EXISTS umng_salones CHARACTER SET utf8mb4;
USE umng_salones;

CREATE TABLE IF NOT EXISTS ocupacion (
  id INT AUTO_INCREMENT PRIMARY KEY,
  fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  salon VARCHAR(10) NOT NULL,
  personas TINYINT NOT NULL,
  distancias VARCHAR(60),
  estado VARCHAR(20),
  INDEX (salon, fecha_hora)
);

CREATE TABLE IF NOT EXISTS eventos (
  id INT AUTO_INCREMENT PRIMARY KEY,
  fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  salon VARCHAR(10) NOT NULL,
  tipo VARCHAR(40) NOT NULL,
  detalle VARCHAR(200),
  id_estudiante VARCHAR(10),
  estado VARCHAR(20),
  INDEX (salon, fecha_hora)
);

CREATE TABLE IF NOT EXISTS reservas (
  id INT AUTO_INCREMENT PRIMARY KEY,
  fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  salon VARCHAR(10) NOT NULL,
  estado VARCHAR(20) NOT NULL,
  id_estudiante VARCHAR(10),
  nombre VARCHAR(70),
  codigo VARCHAR(24),
  motivo VARCHAR(200),
  fecha_uso DATE NULL,
  hora_inicio TIME NULL,
  hora_fin TIME NULL
);

-- Usuario para el puente MQTT y para Grafana
CREATE USER IF NOT EXISTS 'umng'@'localhost' IDENTIFIED BY 'umng2026';
GRANT SELECT, INSERT ON umng_salones.* TO 'umng'@'localhost';
FLUSH PRIVILEGES;
