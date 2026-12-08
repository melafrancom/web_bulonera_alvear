---
type: support
domain: ops
status: active
updated: 2026-12-05
summary: "Scripts operativos de deploy, backups cifrados, health checks, OLS config y verificación de Redis/MariaDB."
tags: [obsidian/ops, domain/ops]
---

# 📜 Scripts de Deploy y Mantenimiento

> **Mapa neuronal:** **Relacionados:** [SecurityChecklist](../SecurityChecklist.md) · [web_bulonera](../web_bulonera/README.md) · [logs](../logs/README.md)

> Colección de scripts para facilitar el deploy y mantenimiento de Bulonera Web en producción.
>
> **Documentación Relacionada:**
> - [`SecurityChecklist.md`](../SecurityChecklist.md) — Manual de Seguridad, Hardening SEC-INF y Operaciones de Producción.
> - `DEPLOY_INSTRUCTIONS.md` (guía local) — Instrucciones paso a paso del servidor.
> - [`logs/README.md`](../logs/README.md) — Monitoreo de logs generados por estos procesos.

---

## 📋 Índice de Scripts

### 🚀 Deploy
- `deploy.sh` - Script automatizado de deploy completo
- `health_check.sh` - Verificación de estado de todos los servicios

### 💾 Base de Datos
- `backup_database.sh` - Crear backup de MariaDB
- `restore_database.sh` - Restaurar backup de MariaDB
- `fix_mariadb_permissions.sql` - Fix permisos para Docker (SOLO PRIMERA VEZ)
- `migrate_float_to_decimal.sh` - Migración de FloatField a DecimalField

### 🔴 Redis
- `verify_redis_dbs.sh` - Verificar qué DBs usa el ERP

### 🌐 OpenLiteSpeed
- `ols_vhost_config.conf` - Configuración de Virtual Host

---

## 🚀 Scripts de Deploy

### deploy.sh
**Propósito:** Automatizar el proceso completo de deploy

**Uso:**
```bash
cd /var/www/bulonera/web
bash scripts/deploy.sh
```

**Pasos que ejecuta:**
1. Git pull
2. Backup de BD (opcional)
3. Docker build
4. Verificar conexión a BD
5. Aplicar migraciones
6. Collectstatic
7. Restart containers
8. Health check

**Cuándo usar:**
- Deploy de nuevas versiones
- Actualización de código
- Después de cambios en modelos

---

### health_check.sh
**Propósito:** Verificar estado de todos los servicios

**Uso:**
```bash
bash scripts/health_check.sh
```

**Verifica:**
- Docker containers
- MariaDB
- Redis (DBs 3, 4, 5)
- Django (local y público)
- API endpoints
- SSL certificate
- OpenLiteSpeed
- Disk space
- Logs recientes

**Cuándo usar:**
- Después de deploy
- Troubleshooting
- Monitoreo rutinario
- Antes de cambios críticos

---

## 💾 Scripts de Base de Datos

### backup_database.sh
**Propósito:** Crear backup rápido comprimido de MariaDB antes de migraciones o cambios críticos (el respaldo diario cifrado AES-256 + Google Drive de ambas bases corre de forma centralizada en `/usr/local/bin/backup_databases.sh`).

**Uso:**
```bash
sudo bash scripts/backup_database.sh
```

**Características:**
- Backup comprimido (`.sql.gz`)
- Timestamp en nombre de archivo
- Limpieza automática (mantiene últimos 10)
- Guardado en `/var/backups/databases/buloneraalvearDB/` (requiere `sudo` por permisos `0700 root:root`)

**Cuándo usar:**
- Antes de migraciones o cambios puntuales en modelos (auxiliar manual pre-migración)

---

### restore_database.sh
**Propósito:** Restaurar backup de MariaDB

**Uso:**
```bash
bash scripts/restore_database.sh
```

**Características:**
- Lista backups disponibles
- Confirmación antes de restaurar
- Soporte para archivos .gz
- Limpieza de archivos temporales

**Cuándo usar:**
- Recuperación de desastres
- Rollback después de migración fallida
- Restaurar datos perdidos

---

### fix_mariadb_permissions.sql
**Propósito:** Permitir conexiones desde Docker a MariaDB

**Uso:**
```bash
mysql -u root -p < scripts/fix_mariadb_permissions.sql
```

**Qué hace:**
- Cambia permisos de `@'localhost'` a `@'%'`
- Permite conexiones desde subnet Docker (172.x.x.x)
- Flush privileges

**Cuándo usar:**
- SOLO LA PRIMERA VEZ en el VPS
- Si hay error "Can't connect to MySQL server"

**Seguridad:**
- `@'%'` es seguro porque puerto 3306 NO está expuesto a internet
- Verificar con: `sudo ufw status`

---

### migrate_float_to_decimal.sh
**Propósito:** Migrar campos de precio de FloatField a DecimalField

**Uso:**
```bash
bash scripts/migrate_float_to_decimal.sh
```

**Pasos que ejecuta:**
1. Verificar backup reciente (o crear uno)
2. Verificar modelo actual
3. Crear migración
4. Aplicar migración
5. Verificar cambios

**Cuándo usar:**
- Resolver deuda técnica de Fase 4
- Mejorar precisión de precios

**Importante:**
- Requiere backup antes de ejecutar
- Operación irreversible
- Verificar precios después

---

## 🔴 Scripts de Redis

### verify_redis_dbs.sh
**Propósito:** Verificar qué DBs de Redis usa el ERP

**Uso:**
```bash
bash scripts/verify_redis_dbs.sh
```

**Qué hace:**
- Escanea DBs 0-15
- Muestra cantidad de keys por DB
- Lista primeras 5 keys de cada DB
- Recomienda DBs libres para la web

**Cuándo usar:**
- Antes del primer deploy
- Si hay conflictos de Redis
- Para documentar uso de DBs

---

## 🌐 Configuración de OpenLiteSpeed

### ols_vhost_config.conf
**Propósito:** Template de configuración de Virtual Host

**Uso:**
1. Acceder a panel OLS: `https://<vps-ip>:7080`
2. Virtual Hosts → buloneraalvear.online
3. Copiar configuración de este archivo

**Configuración incluida:**
- Proxy a Django (127.0.0.1:8002)
- Static files servidos por OLS
- Media files servidos por OLS
- SSL configuration
- Security headers
- Cache headers
- Rewrite rules (HTTPS redirect)

---

## 📅 Cron Jobs Recomendados

### Backup Diario Cifrado + Google Drive (`root`)
```bash
# Cron activo en root: 06:00 UTC (03:00 AM Argentina)
# Respalda buloneraalvearDB + erp_db en /var/backups/databases/ (0700/0600) y sincroniza a gdrive-backups
0 6 * * * /usr/local/bin/backup_databases.sh >> /var/log/backup_databases.log 2>&1
```

### Health Check Cada Hora
```bash
# Health check cada hora
0 * * * * /var/www/bulonera/web/scripts/health_check.sh >> /var/www/bulonera/logs/health.log 2>&1
```

---

## 🔧 Permisos de Scripts

Hacer ejecutables todos los scripts:
```bash
chmod +x scripts/*.sh
```

---

## 📝 Notas Importantes

1. **Backups:** Siempre crear backup antes de cambios críticos
2. **Logs:** Todos los scripts generan logs en `/var/www/bulonera/logs/`
3. **Confirmación:** Scripts críticos requieren confirmación explícita
4. **Colores:** Scripts usan colores para mejor legibilidad
5. **Exit codes:** Scripts retornan 0 en éxito, 1 en error

---

## 🆘 Troubleshooting

### Script no ejecuta
```bash
# Verificar permisos
ls -la scripts/

# Hacer ejecutable
chmod +x scripts/nombre_script.sh
```

### Error de conexión a BD
```bash
# Verificar permisos MariaDB
mysql -u root -p -e "SELECT User, Host FROM mysql.user WHERE User = 'bulonera_user';"

# Si es necesario, ejecutar fix
mysql -u root -p < scripts/fix_mariadb_permissions.sql
```

### Error de Redis
```bash
# Verificar Redis
redis-cli ping

# Verificar DBs
bash scripts/verify_redis_dbs.sh
```

---

**Última actualización:** 5 de Diciembre de 2026  
**Mantenido por:** Equipo Bulonera Web
