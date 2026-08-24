# logs_server

Backend para centralizar logs de múltiples aplicaciones, instancias y usuarios.

- **Devs** se registran, crean proyectos, apps y API keys, e invitan a otros devs.
- **Apps** envían logs en lote con su API key; cada log lleva un payload JSON libre
  (`data`) con la estructura que el dev necesite (ej. `{"cuit": ..., "sucursal": ...}`).
- **Consulta** con filtros por instancia, tipo, consumidor y contenido JSON (índice GIN).

## Levantar

```bash
cp .env.example .env   # completar credenciales
docker compose up --build
```

Migraciones (`alembic upgrade head`) corren solas en el arranque. Docs interactivas en
`http://localhost:8080/docs`.

## Flujo de uso

```bash
B=http://localhost:8080/api/v1

# 1. Registro y login del dev
curl -X POST $B/auth/register -d '{"username":"dev1","password":"secreto123"}' -H 'Content-Type: application/json'
TOKEN=$(curl -X POST $B/auth/login -d '{"username":"dev1","password":"secreto123"}' -H 'Content-Type: application/json' | jq -r .access_token)

# 2. Proyecto y app
curl -X POST $B/projects -H "Authorization: Bearer $TOKEN" -d '{"name":"Posta Go"}' -H 'Content-Type: application/json'
curl -X POST $B/projects/1/apps -H "Authorization: Bearer $TOKEN" -d '{"name":"posta-go-api"}' -H 'Content-Type: application/json'

# 3. API key para la app (el texto plano se muestra UNA sola vez)
curl -X POST $B/apps/1/keys -H "Authorization: Bearer $TOKEN" -d '{"description":"prod"}' -H 'Content-Type: application/json'

# 4. La app envía logs en lote (hasta 1000 por request; la instancia se auto-crea)
curl -X POST $B/logs -H "X-API-Key: lg_..." -H 'Content-Type: application/json' -d '{
  "instance": "cliente-acme",
  "logs": [
    {"type": "ERROR", "message": "fallo impresion",
     "consumer": "20-22222222-2",
     "data": {"cuit": "20-22222222-2", "sucursal": "Norte"}}
  ]}'

# 4b. Cliente offline: sube todo lo acumulado de golpe (occurred_at conserva
#     el momento real de cada log; created_at marca la recepción)
curl -X POST $B/logs/batch -H "X-API-Key: lg_..." -H 'Content-Type: application/json' -d '{
  "batches": [
    {"instance": "cliente-acme", "logs": [
      {"type": "INFO", "message": "venta offline", "occurred_at": "2026-08-20T10:00:00Z"}
    ]},
    {"instance": "cliente-otro", "logs": [
      {"type": "ERROR", "message": "sin conexion", "occurred_at": "2026-08-21T09:30:00Z"}
    ]}
  ]}'

# 5. Consulta con filtros (miembros del proyecto)
curl "$B/logs?app_id=1&type=ERROR&consumer=20-22222222-2" -H "Authorization: Bearer $TOKEN"
curl "$B/logs?app_id=1&data=%7B%22sucursal%22%3A%22Norte%22%7D" -H "Authorization: Bearer $TOKEN"  # data @> {"sucursal":"Norte"}

# 6. Invitar a otro dev (debe estar registrado)
curl -X POST $B/projects/1/members -H "Authorization: Bearer $TOKEN" \
  -d '{"username":"dev2","role":"READER"}' -H 'Content-Type: application/json'
```

## Endpoints

| Método | Ruta | Auth | Descripción |
|---|---|---|---|
| POST | `/api/v1/auth/register` | — | Alta de dev |
| POST | `/api/v1/auth/login` | — | Login → token de sesión |
| POST | `/api/v1/auth/logout` | Bearer | Invalida la sesión |
| GET | `/api/v1/auth/me` | Bearer | Sesión actual |
| POST | `/api/v1/projects` | Bearer (DEV) | Crea proyecto (creador = OWNER) |
| GET | `/api/v1/projects` | Bearer | Mis proyectos |
| POST | `/api/v1/projects/{id}/members` | Bearer (OWNER) | Invita un usuario con rol |
| POST | `/api/v1/projects/{id}/apps` | Bearer (OWNER/EDITOR) | Crea app |
| GET | `/api/v1/projects/{id}/apps` | Bearer (miembro) | Apps del proyecto |
| GET | `/api/v1/apps/{id}/instances` | Bearer (miembro) | Instancias de la app |
| POST | `/api/v1/apps/{id}/keys` | Bearer (OWNER/EDITOR/WRITER) | Genera API key |
| GET | `/api/v1/apps/{id}/keys` | Bearer (miembro) | Lista keys (sin secreto) |
| DELETE | `/api/v1/apps/keys/{id}` | Bearer (OWNER/EDITOR) | Revoca API key |
| POST | `/api/v1/logs` | X-API-Key | Ingesta en lote (1 instancia, hasta 1000 logs) |
| POST | `/api/v1/logs/batch` | X-API-Key | Carga diferida offline (multi-instancia, hasta 10.000 logs) |
| GET | `/api/v1/logs` | Bearer (miembro) | Consulta con filtros y cursor |
| GET | `/api/v1/health` | — | Estado de DB/Redis y versión |

Filtros de `GET /logs`: `app_id` (requerido), `instance`, `type`, `consumer`,
`data` (JSON, contención `@>`), `from_date`, `to_date`, `before_id` (cursor), `limit`.

## Diseño

- **Sesiones**: tokens opacos en Redis con TTL (`TOKEN_TTL_SECONDS`); logout = borrar la clave.
- **Passwords**: scrypt (stdlib). **API keys**: solo se persiste el hash SHA-256;
  las keys inválidas se cachean en negativo 60s para que no golpeen la DB.
- **Scopes de API keys**: `WRITE` (solo ingesta: robada no puede leer),
  `READ` (solo consulta de su propia app vía `GET /logs` con `X-API-Key`:
  robada no puede inyectar) o `READ_WRITE`. Usá el mínimo necesario.
- **Rate limit** (Redis, ventana de 60s, configurable en `.env`):
  login/registro por IP (`RATE_LIMIT_AUTH_PER_MIN=20`), ingesta por app en
  `/logs` y `/logs/batch` (`RATE_LIMIT_INGEST_PER_MIN=6000`), consultas por
  usuario o key (`RATE_LIMIT_QUERY_PER_MIN=120`). Devuelve 429.
- **Ingesta**: el lookup de API key y de instancia se cachea en Redis
  (`CACHE_TTL_SECONDS`); el lote se inserta con un solo INSERT masivo.
  `log.id` es BIGINT (a miles de logs/s un int32 se agota en días).
- **Consulta**: siempre paginada (default 100, tope 1000) por cursor `before_id`;
  índice compuesto `(instance_id, id)` para paginar y GIN `jsonb_path_ops`
  sobre `data` para filtros de contención.
- **Escala horizontal**: `UVICORN_WORKERS` en `.env` levanta N procesos
  (el parseo de lotes grandes es CPU-bound); la creación de instancias es
  race-safe entre workers.

## Prueba de stress

```bash
python3 scripts/stress_test.py --requests 300 --concurrency 20 --batch-size 100
```

Crea su propio dev/proyecto/app/key y mide ingesta concurrente, carga diferida
y latencia de consultas (solo stdlib, no requiere instalar nada).

## Desarrollo

```bash
poetry install
poetry run pytest
poetry run ruff check src
```
