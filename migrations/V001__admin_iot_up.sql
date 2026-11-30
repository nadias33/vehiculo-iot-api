-- =============================================================================
-- MIGRACIÓN VERSIONADA V001 (UP) — MÓDULO 4.3 ADMINISTRACIÓN IoT
-- Esquema destino: vehiculo_iot (Amazon RDS MySQL 8.0)
--
-- ADVERTENCIAS OBLIGATORIAS DE OPERACIÓN:
-- 1. RESPALDO PREVIO: Antes de aplicar en RDS, generar Snapshot manual en AWS RDS
--    y respaldo lógico verificable:
--    mysqldump -h <RDS_ENDPOINT> -u admin -p --single-transaction --routines --triggers vehiculo_iot > backup_pre_v001.sql
-- 2. COMMIT IMPLÍCITO EN MYSQL: Toda sentencia DDL (CREATE/ALTER/DROP) provoca
--    commit implícito en InnoDB; NO existe rollback transaccional automático de DDL.
-- 3. PROBAR PRIMERO EN COPIA AISLADA y verificar conteos con verify_migration.sql.
-- 4. PRINCIPIO ADITIVO: No elimina tablas ni altera IDs históricos de 4.1 y 4.2.
-- =============================================================================

USE vehiculo_iot;

-- 1. ROLES DEL SISTEMA
CREATE TABLE IF NOT EXISTS roles (
    id_rol INT AUTO_INCREMENT PRIMARY KEY,
    nombre_rol VARCHAR(30) NOT NULL UNIQUE,
    descripcion VARCHAR(255) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. USUARIOS / CLIENTES / ADMINISTRADORES
CREATE TABLE IF NOT EXISTS usuarios (
    id_usuario INT AUTO_INCREMENT PRIMARY KEY,
    id_rol INT NOT NULL,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    nombre_completo VARCHAR(150) NOT NULL,
    telefono VARCHAR(30) NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_usuarios_rol (id_rol),
    CONSTRAINT fk_usuarios_rol FOREIGN KEY (id_rol) REFERENCES roles (id_rol)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. MODELOS COMERCIALES DE VEHÍCULOS (Separado de la Unidad Física)
CREATE TABLE IF NOT EXISTS modelos_vehiculo (
    id_modelo INT AUTO_INCREMENT PRIMARY KEY,
    nombre_modelo VARCHAR(80) NOT NULL UNIQUE,
    codigo_modelo VARCHAR(30) NOT NULL UNIQUE,
    descripcion TEXT NULL,
    imagen_url VARCHAR(255) NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. CAPACIDADES DE COMANDOS PERMITIDOS POR MODELO COMERCIAL
CREATE TABLE IF NOT EXISTS modelo_comandos (
    id_modelo INT NOT NULL,
    codigo_comando INT NOT NULL,
    nombre_comando VARCHAR(60) NOT NULL,
    descripcion VARCHAR(255) NULL,
    permitido_invitado BOOLEAN NOT NULL DEFAULT FALSE,
    habilitado BOOLEAN NOT NULL DEFAULT TRUE,
    PRIMARY KEY (id_modelo, codigo_comando),
    CONSTRAINT fk_modcmd_modelo FOREIGN KEY (id_modelo) REFERENCES modelos_vehiculo (id_modelo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. AMPLIACIÓN NO DESTRUCTIVA DE TABLA EXISTENTE: vehiculos (Unidades Físicas)
SET @db := DATABASE();

SET @sql_v_mod := (
    SELECT IF(
        COUNT(*) = 0,
        'ALTER TABLE vehiculos ADD COLUMN id_modelo INT NULL AFTER id_vehiculo, ADD INDEX idx_vehiculos_modelo (id_modelo), ADD CONSTRAINT fk_vehiculos_modelo FOREIGN KEY (id_modelo) REFERENCES modelos_vehiculo(id_modelo)',
        'SELECT 1'
    )
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'vehiculos' AND COLUMN_NAME = 'id_modelo'
);
PREPARE stmt FROM @sql_v_mod; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql_v_sn := (
    SELECT IF(
        COUNT(*) = 0,
        'ALTER TABLE vehiculos ADD COLUMN numero_serie VARCHAR(60) NULL UNIQUE AFTER id_modelo',
        'SELECT 1'
    )
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'vehiculos' AND COLUMN_NAME = 'numero_serie'
);
PREPARE stmt FROM @sql_v_sn; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql_v_est := (
    SELECT IF(
        COUNT(*) = 0,
        "ALTER TABLE vehiculos ADD COLUMN estado_comercial ENUM('disponible','vendido','exhibicion','inactivo') NOT NULL DEFAULT 'disponible' AFTER nombre",
        'SELECT 1'
    )
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'vehiculos' AND COLUMN_NAME = 'estado_comercial'
);
PREPARE stmt FROM @sql_v_est; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 6. ASIGNACIONES COMERCIALES Y AUTORIZACIÓN DE SOPORTE (Propiedad por Unidad)
CREATE TABLE IF NOT EXISTS asignaciones_vehiculo (
    id_asignacion INT AUTO_INCREMENT PRIMARY KEY,
    id_vehiculo INT NOT NULL,
    id_usuario INT NOT NULL,
    fecha_asignacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_baja DATETIME NULL,
    soporte_autorizado BOOLEAN NOT NULL DEFAULT FALSE,
    notas_soporte VARCHAR(255) NULL,
    INDEX idx_asig_vehiculo_activa (id_vehiculo, fecha_baja),
    INDEX idx_asig_usuario_activa (id_usuario, fecha_baja),
    CONSTRAINT fk_asig_vehiculo FOREIGN KEY (id_vehiculo) REFERENCES vehiculos (id_vehiculo),
    CONSTRAINT fk_asig_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios (id_usuario)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. SESIONES TEMPORALES DE INVITADO (Reserva exclusiva sobre unidades en exhibición)
CREATE TABLE IF NOT EXISTS sesiones_invitado (
    id_sesion INT AUTO_INCREMENT PRIMARY KEY,
    token_sesion VARCHAR(64) NOT NULL UNIQUE,
    id_vehiculo INT NOT NULL,
    alias_invitado VARCHAR(60) NOT NULL DEFAULT 'Invitado',
    fecha_inicio DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_expiracion DATETIME NOT NULL,
    activa BOOLEAN NOT NULL DEFAULT TRUE,
    motivo_cierre VARCHAR(60) NULL,
    INDEX idx_sesion_vehiculo_activa (id_vehiculo, activa, fecha_expiracion),
    CONSTRAINT fk_sesion_vehiculo FOREIGN KEY (id_vehiculo) REFERENCES vehiculos (id_vehiculo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. AMPLIACIÓN NO DESTRUCTIVA DE TABLA EXISTENTE: demos (Fábrica vs Privadas)
SET @sql_d_tipo := (
    SELECT IF(
        COUNT(*) = 0,
        "ALTER TABLE demos ADD COLUMN tipo_demo ENUM('FABRICA','PRIVADA_USUARIO') NOT NULL DEFAULT 'FABRICA' AFTER descripcion",
        'SELECT 1'
    )
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'demos' AND COLUMN_NAME = 'tipo_demo'
);
PREPARE stmt FROM @sql_d_tipo; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql_d_crea := (
    SELECT IF(
        COUNT(*) = 0,
        'ALTER TABLE demos ADD COLUMN id_creador INT NULL AFTER tipo_demo, ADD INDEX idx_demos_creador (id_creador), ADD CONSTRAINT fk_demos_creador FOREIGN KEY (id_creador) REFERENCES usuarios(id_usuario)',
        'SELECT 1'
    )
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'demos' AND COLUMN_NAME = 'id_creador'
);
PREPARE stmt FROM @sql_d_crea; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @sql_d_mod := (
    SELECT IF(
        COUNT(*) = 0,
        'ALTER TABLE demos ADD COLUMN id_modelo INT NULL AFTER id_creador, ADD INDEX idx_demos_modelo (id_modelo), ADD CONSTRAINT fk_demos_modelo FOREIGN KEY (id_modelo) REFERENCES modelos_vehiculo(id_modelo)',
        'SELECT 1'
    )
    FROM INFORMATION_SCHEMA.COLUMNS
    WHERE TABLE_SCHEMA = @db AND TABLE_NAME = 'demos' AND COLUMN_NAME = 'id_modelo'
);
PREPARE stmt FROM @sql_d_mod; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 9. BITÁCORA DE AUDITORÍA DE SEGURIDAD Y OPERACIONES COMERCIALES
CREATE TABLE IF NOT EXISTS bitacora_auditoria (
    id_auditoria BIGINT AUTO_INCREMENT PRIMARY KEY,
    id_usuario INT NULL,
    actor_username VARCHAR(60) NOT NULL,
    rol VARCHAR(30) NOT NULL,
    accion VARCHAR(60) NOT NULL,
    recurso VARCHAR(40) NOT NULL,
    id_recurso INT NULL,
    ip_origen VARCHAR(45) NULL,
    fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resultado ENUM('EXITO','DENEGADO','ERROR') NOT NULL,
    detalles VARCHAR(500) NULL,
    INDEX idx_audit_fecha (fecha_hora),
    INDEX idx_audit_recurso (recurso, id_recurso),
    CONSTRAINT fk_audit_usuario FOREIGN KEY (id_usuario) REFERENCES usuarios (id_usuario)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- =============================================================================
-- DATOS SEMILLA IDEMPOTENTES (NO BORRAN NI MODIFICAN HISTORIAL EXISTENTE)
-- =============================================================================

INSERT IGNORE INTO roles (id_rol, nombre_rol, descripcion) VALUES
(1, 'ADMINISTRADOR', 'Empresa fabricante: gestiona modelos, unidades, clientes, asignaciones y demos de fábrica.'),
(2, 'USUARIO', 'Comprador: controla, monitorea y administra DEMOs únicamente de sus unidades asignadas.'),
(3, 'INVITADO', 'Cliente potencial: consulta catálogo público y ejecuta prueba temporal limitada en unidad de exhibición.');

INSERT IGNORE INTO modelos_vehiculo (id_modelo, nombre_modelo, codigo_modelo, descripcion) VALUES
(1, 'Excavadora Hidráulica IoT', 'EXC-IOT-01', 'Excavadora oruga a escala con tracción, rotación de cabina, brazo articulado y pala.'),
(2, 'Vehículo Táctico Batman IoT', 'BAT-IOT-01', 'Vehículo rápido de demostración comercial con tracción delantera/trasera y dirección.');

-- Capacidades por modelo (Excavadora NO. 555-104: 1..13 incl. DETENER=9; Batman: 1, 2, 3, 4, 9)
INSERT IGNORE INTO modelo_comandos (id_modelo, codigo_comando, nombre_comando, descripcion, permitido_invitado, habilitado) VALUES
(1, 1, 'AVANZAR', 'Avance frontal de orugas (Forward)', TRUE, TRUE),
(1, 2, 'RETROCEDER', 'Retroceso de orugas (Backward)', TRUE, TRUE),
(1, 3, 'GIRAR_IZQUIERDA', 'Giro de orugas a la izquierda (Track left)', TRUE, TRUE),
(1, 4, 'GIRAR_DERECHA', 'Giro de orugas a la derecha (Track right)', TRUE, TRUE),
(1, 5, 'SUBIR_GARRA', 'Subir / descargar garra (Uninstall)', FALSE, TRUE),
(1, 6, 'BAJAR_GARRA', 'Cavar / bajar garra (Dig)', FALSE, TRUE),
(1, 7, 'LUZ', 'Encender o apagar luces (Light ON/OFF)', FALSE, TRUE),
(1, 8, 'SONIDO', 'Encender o apagar música (Music ON/OFF)', FALSE, TRUE),
(1, 9, 'DETENER', 'Parada prioritaria obligatoria (STOP)', TRUE, TRUE),
(1, 10, 'CABINA_IZQUIERDA', 'Girar cabina a la izquierda (Turntable left)', FALSE, TRUE),
(1, 11, 'CABINA_DERECHA', 'Girar cabina a la derecha (Turntable right)', FALSE, TRUE),
(1, 12, 'VELOCIDAD', 'Alternar velocidad 50% / 100% (Speed)', FALSE, TRUE),
(1, 13, 'DEMO_AUTO', 'Demostración automática 1 tecla (One-key demo)', FALSE, TRUE),
(2, 1, 'AVANZAR', 'Acelerar hacia adelante', TRUE, TRUE),
(2, 2, 'RETROCEDER', 'Reversa', TRUE, TRUE),
(2, 3, 'GIRAR_IZQUIERDA', 'Giro hacia la izquierda', TRUE, TRUE),
(2, 4, 'GIRAR_DERECHA', 'Giro hacia la derecha', TRUE, TRUE),
(2, 9, 'DETENER', 'Freno de emergencia', TRUE, TRUE);

-- Vincular unidad física histórica #1 a Modelo 1 y estado exhibición solo si aún no tiene modelo
UPDATE vehiculos
SET id_modelo = 1,
    numero_serie = COALESCE(numero_serie, 'EXC-IOT-0001'),
    estado_comercial = CASE WHEN estado_comercial = 'disponible' THEN 'exhibicion' ELSE estado_comercial END
WHERE id_vehiculo = 1 AND id_modelo IS NULL;

-- Cuentas de demostración inicial con hash PBKDF2-HMAC-SHA256 (cambiar contraseñas en producción)
INSERT IGNORE INTO usuarios (id_usuario, id_rol, username, email, password_hash, nombre_completo, activo) VALUES
(1, 1, 'admin', 'admin@rc-iot.local', 'pbkdf2_sha256$120000$a1b2c3d4e5f60718293a4b5c6d7e8f90$fc518ad93ab41e7040ebbb8ddfe1f104379fa78ea23011ab4c74dee0153ee411', 'Nadia Itzel Salvador (Admin)', TRUE),
(2, 2, 'comprador1', 'comprador1@rc-iot.local', 'pbkdf2_sha256$120000$11223344556677889900aabbccddeeff$b7f2f81a287dcd3520416462a47fbac2b6ec02755b0425d6f1577ef1caa888d9', 'Comprador Demostración A', TRUE),
(3, 2, 'comprador2', 'comprador2@rc-iot.local', 'pbkdf2_sha256$120000$ffeeddccbbaa00998877665544332211$32965fdcaaf1e72d4e548e856fe0d8899c2da4cd592cc477ba32aca960a9c71f', 'Comprador Demostración B', TRUE);
