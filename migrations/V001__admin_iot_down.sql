-- =============================================================================
-- REVERSIÓN CONTROLADA V001 (DOWN) — SOLO PARA ENTORNOS DE PRUEBA
-- NO borra tablas ni registros históricos de las prácticas 4.1 y 4.2.
-- Compatible con MySQL 8.0 (Amazon RDS).
-- =============================================================================

USE vehiculo_iot;

DROP TABLE IF EXISTS bitacora_auditoria;
DROP TABLE IF EXISTS sesiones_invitado;
DROP TABLE IF EXISTS asignaciones_vehiculo;
DROP TABLE IF EXISTS modelo_comandos;

SET @db := DATABASE();

-- Revertir columnas agregadas en demos de forma segura en MySQL 8.0
SET @fk_d_mod := (SELECT IF(COUNT(*)>0, 'ALTER TABLE demos DROP FOREIGN KEY fk_demos_modelo', 'SELECT 1')
                  FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
                  WHERE TABLE_SCHEMA=@db AND TABLE_NAME='demos' AND CONSTRAINT_NAME='fk_demos_modelo');
PREPARE s1 FROM @fk_d_mod; EXECUTE s1; DEALLOCATE PREPARE s1;

SET @fk_d_crea := (SELECT IF(COUNT(*)>0, 'ALTER TABLE demos DROP FOREIGN KEY fk_demos_creador', 'SELECT 1')
                   FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
                   WHERE TABLE_SCHEMA=@db AND TABLE_NAME='demos' AND CONSTRAINT_NAME='fk_demos_creador');
PREPARE s2 FROM @fk_d_crea; EXECUTE s2; DEALLOCATE PREPARE s2;

SET @col_d_mod := (SELECT IF(COUNT(*)>0, 'ALTER TABLE demos DROP COLUMN id_modelo', 'SELECT 1')
                   FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA=@db AND TABLE_NAME='demos' AND COLUMN_NAME='id_modelo');
PREPARE s3 FROM @col_d_mod; EXECUTE s3; DEALLOCATE PREPARE s3;

SET @col_d_crea := (SELECT IF(COUNT(*)>0, 'ALTER TABLE demos DROP COLUMN id_creador', 'SELECT 1')
                    FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA=@db AND TABLE_NAME='demos' AND COLUMN_NAME='id_creador');
PREPARE s4 FROM @col_d_crea; EXECUTE s4; DEALLOCATE PREPARE s4;

SET @col_d_tipo := (SELECT IF(COUNT(*)>0, 'ALTER TABLE demos DROP COLUMN tipo_demo', 'SELECT 1')
                    FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA=@db AND TABLE_NAME='demos' AND COLUMN_NAME='tipo_demo');
PREPARE s5 FROM @col_d_tipo; EXECUTE s5; DEALLOCATE PREPARE s5;

-- Revertir columnas agregadas en vehiculos de forma segura en MySQL 8.0
SET @fk_v_mod := (SELECT IF(COUNT(*)>0, 'ALTER TABLE vehiculos DROP FOREIGN KEY fk_vehiculos_modelo', 'SELECT 1')
                  FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS
                  WHERE TABLE_SCHEMA=@db AND TABLE_NAME='vehiculos' AND CONSTRAINT_NAME='fk_vehiculos_modelo');
PREPARE s6 FROM @fk_v_mod; EXECUTE s6; DEALLOCATE PREPARE s6;

SET @col_v_est := (SELECT IF(COUNT(*)>0, 'ALTER TABLE vehiculos DROP COLUMN estado_comercial', 'SELECT 1')
                   FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA=@db AND TABLE_NAME='vehiculos' AND COLUMN_NAME='estado_comercial');
PREPARE s7 FROM @col_v_est; EXECUTE s7; DEALLOCATE PREPARE s7;

SET @col_v_sn := (SELECT IF(COUNT(*)>0, 'ALTER TABLE vehiculos DROP COLUMN numero_serie', 'SELECT 1')
                  FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA=@db AND TABLE_NAME='vehiculos' AND COLUMN_NAME='numero_serie');
PREPARE s8 FROM @col_v_sn; EXECUTE s8; DEALLOCATE PREPARE s8;

SET @col_v_mod := (SELECT IF(COUNT(*)>0, 'ALTER TABLE vehiculos DROP COLUMN id_modelo', 'SELECT 1')
                   FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA=@db AND TABLE_NAME='vehiculos' AND COLUMN_NAME='id_modelo');
PREPARE s9 FROM @col_v_mod; EXECUTE s9; DEALLOCATE PREPARE s9;

DROP TABLE IF EXISTS modelos_vehiculo;
DROP TABLE IF EXISTS usuarios;
DROP TABLE IF EXISTS roles;
