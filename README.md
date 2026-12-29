# logs_server

Backend para centralizar logs de múltiples aplicaciones, instancias y usuarios.

- **GOD** (admin de plataforma) crea los usuarios **DEV**; no hay registro público.
- **Devs** crean proyectos, apps con su estructura de logs declarada, instancias
  (entornos como `dev`/`production`) y API keys por instancia; e invitan a otros devs.
- **Apps** envían logs en lote con la API key de su instancia; cada log lleva un
  payload JSON (`data`) con la estructura declarada en la app
  (ej. `{"cuit": ..., "sucursal": ...}`). Los niveles (INFO, DEBUG, WARNING,
  ERROR, CRITICAL) son fijos del sistema.
- **Consulta** con filtros por instancia, tipo, consumidor y contenido JSON (índice GIN).

El front web es [logs_front](../logs_front) (estático, consume esta misma API).

## Levantar

```bash
cp .env.example .env   # completar credenciales (incluye GOD_USERNAME/GOD_PASSWORD)
docker compose up --build
```

Migraciones (`alembic upgrade head`) y el seed del usuario GOD (`python -m src.seed`)
corren solos en el arranque. El seed es idempotente: si el usuario ya existe no hace
nada, y si faltan `GOD_USERNAME`/`GOD_PASSWORD` no siembra admin. Docs interactivas
en `http://localhost:8080/docs`.

CORS: `BACKEND_CORS_ORIGINS` (default `["*"]`) tiene que incluir el origen del front.

> **Actualizar una DB existente**: la migración `a1b2c3d4e5f6` pasa las API keys de
> la app a la instancia y **borra las keys existentes** (no se puede saber a qué
> instancia pertenecía cada una). Después de migrar hay que crear las instancias y
> regenerar las keys.

## Flujo de uso

```bash
B=http://localhost:8080/api/v1

# 1. Login del admin (GOD, sembrado desde .env) y alta de un dev
TOKEN=$(curl -s -X POST $B/auth/login -d '{"username":"admin","password":"..."}' -H 'Content-Type: application/json' | jq -r .access_token)
curl -X POST $B/users -H "Authorization: Bearer $TOKEN" -d '{"username":"dev1","password":"secreto123"}' -H 'Content-Type: application/json'

# 2. Login del dev, proyecto y app (con la estructura de sus logs)
TOKEN=$(curl -s -X POST $B/auth/login -d '{"username":"dev1","password":"secreto123"}' -H 'Content-Type: application/json' | jq -r .access_token)
curl -X POST $B/projects -H "Authorization: Bearer $TOKEN" -d '{"name":"Posta Go"}' -H 'Content-Type: application/json'
curl -X POST $B/projects/1/apps -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{
  "name": "posta-go-api",
  "log_schema": [{"name": "cuit", "type": "string"}, {"name": "sucursal", "type": "string"}]}'

# 3. Instancias (entornos) y una API key por instancia
#    (el texto plano de la key se muestra UNA sola vez)
curl -X POST $B/apps/1/instances -H "Authorization: Bearer $TOKEN" -d '{"name":"production"}' -H 'Content-Type: application/json'
curl -X POST $B/apps/instances/1/keys -H "Authorization: Bearer $TOKEN" -d '{"description":"server principal","scope":"WRITE"}' -H 'Content-Type: application/json'

# 4. La app envía logs en lote (hasta 10.000 por request; la key ya sabe
#    a qué instancia van). Sirve igual para clientes offline: occurred_at
#    conserva el momento real de cada log; created_at marca la recepción.
curl -X POST $B/logs -H "X-API-Key: lg_..." -H 'Content-Type: application/json' -d '{
  "logs": [
    {"type": "ERROR", "message": "fallo impresion",
     "consumer": "20-22222222-2",
     "data": {"cuit": "20-22222222-2", "sucursal": "Norte"}}
  ]}'

# 4b. Carga manual con la sesión del usuario (sin API key): la usa el front
#     para importar un CSV de logs acumulados. Mismo body, hasta 10.000 logs.
curl -X POST $B/apps/instances/1/logs -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' -d '{
  "logs": [{"type": "INFO", "message": "venta offline", "occurred_at": "2026-08-20T10:00:00Z"}]}'

# 5. Consulta con filtros (miembros del proyecto)
curl "$B/logs?app_id=1&type=ERROR&consumer=20-22222222-2" -H "Authorization: Bearer $TOKEN"
curl "$B/logs?app_id=1&data=%7B%22sucursal%22%3A%22Norte%22%7D" -H "Authorization: Bearer $TOKEN"  # data @> {"sucursal":"Norte"}

# 6. Invitar a otro dev (debe existir; los crea el GOD)
curl -X POST $B/projects/1/members -H "Authorization: Bearer $TOKEN" \
  -d '{"username":"dev2","role":"READER"}' -H 'Content-Type: application/json'
```

## Endpoints

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| POST | `/api/v1/auth/login` | — | Login → token de sesión |
| POST | `/api/v1/auth/logout` | Bearer | Invalida la sesión |
| GET | `/api/v1/auth/me` | Bearer | Sesión actual |
| POST | `/api/v1/users` | Bearer (GOD) | Crea usuario DEV |
| GET | `/api/v1/users` | Bearer (GOD) | Lista usuarios |
| PATCH | `/api/v1/users/{id}` | Bearer (GOD) | Activa/desactiva usuario |
| POST | `/api/v1/projects` | Bearer (DEV/GOD) | Crea proyecto (creador = OWNER) |
| GET | `/api/v1/projects` | Bearer | Mis proyectos |
| DELETE | `/api/v1/projects/{id}` | Bearer (OWNER) | Elimina el proyecto completo (apps, instancias, keys, logs, miembros). Irreversible |
| POST | `/api/v1/projects/{id}/members` | Bearer (OWNER) | Invita un usuario con rol |
| GET | `/api/v1/projects/{id}/members` | Bearer (miembro) | Miembros del proyecto |
| POST | `/api/v1/projects/{id}/apps` | Bearer (OWNER/EDITOR) | Crea app (con `log_schema`) |
| GET | `/api/v1/projects/{id}/apps` | Bearer (miembro) | Apps del proyecto |
| PATCH | `/api/v1/apps/{id}` | Bearer (OWNER/EDITOR) | Edita nombre / `log_schema` |
| POST | `/api/v1/apps/{id}/instances` | Bearer (OWNER/EDITOR) | Crea instancia (entorno) |
| GET | `/api/v1/apps/{id}/instances` | Bearer (miembro) | Instancias de la app |
| POST | `/api/v1/apps/instances/{id}/keys` | Bearer (OWNER/EDITOR/WRITER) | Genera API key de la instancia |
| POST | `/api/v1/apps/instances/{id}/logs` | Bearer (OWNER/EDITOR/WRITER) | Carga manual de logs con sesión (hasta 10.000) |
| GET | `/api/v1/apps/{id}/keys` | Bearer (miembro) | Lista keys de la app (sin secreto) |
| DELETE | `/api/v1/apps/keys/{id}` | Bearer (OWNER/EDITOR) | Revoca API key (rotación) |
| POST | `/api/v1/logs` | X-API-Key (WRITE) | Ingesta en lote (hasta 10.000 logs) |
| GET | `/api/v1/logs` | Bearer (miembro) o X-API-Key (READ) | Consulta con filtros y cursor |
| GET | `/api/v1/health` | — | Estado de DB/Redis y versión |

Filtros de `GET /logs`: `app_id` (requerido), `instance`, `type`, `consumer`,
`data` (JSON, contención `@>`), `from_date`, `to_date` (sobre `created_at`, la
recepción), `before_id` (cursor), `limit`.

## Diseño

- **Roles de plataforma**: `GOD` (sembrado desde `.env`; crea, lista y
  activa/desactiva usuarios, y también puede crear proyectos) y `DEV` (todo
  usuario creado por `POST /users`). Un usuario desactivado no puede loguearse
  ni ser invitado; la sesión que ya tenía expira por TTL (`TOKEN_TTL_SECONDS`, 24 h por default).
- **Roles de proyecto** (acumulativos): `READER` (solo lee), `WRITER` (+ genera
  keys y carga logs manualmente), `EDITOR` (+ crea/edita apps, crea instancias,
  revoca keys), `OWNER` (+ invita miembros y elimina el proyecto). Cualquier
  miembro ve apps, instancias, keys (sin secreto), miembros y logs.
- **`log_schema`**: lista de campos `{name, type}` (`string`/`number`/`boolean`,
  máx. 50) que describe el `data` de los logs de la app. Es documentación viva
  para la UI y los devs: **no se valida en la ingesta** (un cliente viejo no
  pierde logs por un campo de más o de menos).
- **Sesiones**: tokens opacos en Redis con TTL (`TOKEN_TTL_SECONDS`); logout = borrar la clave.
- **Passwords**: scrypt (stdlib). **API keys**: solo se persiste el hash SHA-256;
  las keys inválidas se cachean en negativo 60s para que no golpeen la DB.
- **Keys por instancia**: cada key pertenece a una instancia (entorno). Una key
  de `dev` robada no puede tocar `production`, y la ingesta no necesita indicar
  instancia en el payload. Rotación: generás una key nueva y revocás la vieja.
- **Scopes de API keys**: `WRITE` (solo ingesta: robada no puede leer),
  `READ` (solo consulta de los logs de su instancia vía `GET /logs` con
  `X-API-Key`: robada no puede inyectar) o `READ_WRITE`. Usá el mínimo necesario.
- **Rate limit** (Redis, ventana de 60s, configurable en `.env`):
  login por IP (`RATE_LIMIT_AUTH_PER_MIN=20`), ingesta `POST /logs` por instancia
  (`RATE_LIMIT_INGEST_PER_MIN=6000`), consultas por usuario o key
  (`RATE_LIMIT_QUERY_PER_MIN=120`). Devuelve 429.
- **Ingesta**: el lookup de API key se cachea en Redis (`CACHE_TTL_SECONDS`);
  el lote se inserta con un solo INSERT masivo. `log.id` es BIGINT
  (a miles de logs/s un int32 se agota en días).
- **Baja de proyecto**: sin `ON DELETE CASCADE` en el esquema, se borra de hoja a
  raíz (logs → keys → instancias → apps → membresías → proyecto) e invalida el
  cache de las keys en Redis para que dejen de servir al instante.
- **Consulta**: siempre paginada (default 100, tope 1000) por cursor `before_id`;
  índice compuesto `(instance_id, id)` para paginar y GIN `jsonb_path_ops`
  sobre `data` para filtros de contención.
- **Escala horizontal**: `UVICORN_WORKERS` en `.env` levanta N procesos
  (el parseo de lotes grandes es CPU-bound).

## Prueba de stress

```bash
python3 scripts/stress_test.py --user admin --password ... --requests 300 --concurrency 20 --batch-size 100
```

Crea su propio proyecto/app/instancia/key y mide ingesta concurrente, carga
diferida y latencia de consultas (solo stdlib, no requiere instalar nada).

## Desarrollo

```bash
poetry install
poetry run pytest
poetry run ruff check src
```
