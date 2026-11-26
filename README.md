# RAG Ambiental — Computador administrador

Monorepo del componente administrador descrito en [CONTEXT.md](CONTEXT.md): carga de PDFs, extracción de texto,
fragmentación y vectorización **384 dimensiones**, todo **offline**.

```
backend/    FastAPI + SQLite + sqlite-vec + sentence-transformers
frontend/   HTML/CSS/JS vanilla (sin CDN), servido por el backend
CONTEXT.md  Descripción del sistema completo
```

## Puesta en marcha (Windows)

```powershell
# 1. Entorno virtual (en la raíz) y dependencias
python -m venv venv
venv\Scripts\pip install -r backend\requirements.txt

# 2. Descargar el modelo de embeddings (ÚNICA vez que se necesita Internet)
venv\Scripts\python backend\scripts\download_model.py

# 3. Levantar todo: doble clic en start.bat (o .\start.ps1)
```

`start.bat`:
1. La primera vez pide permisos de administrador (UAC) para una configuración única: regla de firewall, dominio
   `rag.home.arpa` y desactivar el apagado automático del punto de acceso. Si se rechaza, arranca igual.
2. Enciende el punto de acceso móvil si está apagado y espera a que su IP esté lista.
3. Arranca backend y frontend y abre el navegador.
4. Mientras corre: si el punto de acceso se apaga lo vuelve a encender, y si el backend o el frontend se caen los
   reinicia. Ctrl+C detiene todo; la ventana queda abierta para leer cualquier error.

| Servicio | URL | Quién accede |
|---|---|---|
| Frontend (administrador) | http://localhost:5500 | Solo este equipo |
| Backend | http://127.0.0.1:8000 | Este equipo (lectura y escritura) |
| Backend, IP fija | http://192.168.137.1:8000 | Celulares conectados al punto de acceso (solo lectura) |
| Backend, dominio de Windows | http://juak.mshome.net:8000 | Ídem; automático, `<nombre del equipo>.mshome.net` |
| Backend, dominio propio | http://rag.home.arpa:8000 | Ídem; requiere la configuración única |
| Swagger | http://127.0.0.1:8000/docs | |

`192.168.137.1` es la IP **fija** que Windows asigna al equipo al compartir conexión. Los dominios los resuelve el DNS
del propio punto de acceso, que es el que reciben los celulares al conectarse. El backend escucha solo en `127.0.0.1` y
en esa IP, no en otras redes del equipo (Wi-Fi externo, VPN).

Parámetros: `-BackendPort`, `-FrontendPort`, `-Dominio`, `-NoIniciarHotspot`, `-NoAbrirNavegador`,
`-SinConfigurar` (no pedir administrador), `-Configurar` (repetir la configuración única).

Para desarrollo con recarga automática: `cd backend; ..\venv\Scripts\python -m uvicorn app.main:app --reload`.

## Endpoints (`/api`)

Documentación completa en [backend/API.md](backend/API.md).

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | Estado de la API |
| GET | `/health/db` | SQLite, sqlite-vec, tablas y modelo listos |
| POST | `/tables/create` | Crea `documents`, `chunks`, `vec_chunks` si no existen (también se ejecuta al arrancar) |
| POST | `/documents/upload` | Campo multipart `files` con 1..N PDFs → lista JSON, un objeto por archivo |
| GET | `/documents` | Lista de documentos vectorizados |
| GET | `/documents/{id}` | Detalle de un documento |
| GET | `/documents/{id}/chunks?include_embeddings=true` | Fragmentos con su página y, opcionalmente, su vector |
| GET | `/search?q=...&k=5&include_embeddings=false` | Vectoriza la pregunta y devuelve los k fragmentos más similares |

Cada objeto de `/documents/upload` trae `status`:
- `processed`: vectorizado.
- `duplicate`: ese mismo contenido (sha256) ya existía; no se vuelve a vectorizar.
- `error`: no es PDF, supera el tamaño, está cifrado o no tiene texto (escaneado sin OCR). El resto del lote sigue.

## Versionado

El nombre base sale del archivo sin el sufijo `_vN`. Subir `Fauna.pdf` y luego una versión modificada de `Fauna.pdf`
guarda `Fauna_v1.pdf` y `Fauna_v2.pdf` en `backend/storage/`.

## Base vectorial

Un solo archivo: `backend/data/knowledge.db` (SQLite + [sqlite-vec](https://github.com/asg017/sqlite-vec)).

- `documents`: metadatos y parámetros de procesamiento de cada versión.
- `chunks`: texto de cada fragmento, con su página.
- `vec_chunks`: tabla virtual `vec0`, `embedding float[384]`, distancia coseno, `chunk_id = chunks.id`.

Consulta KNN de ejemplo:
```sql
SELECT c.text, v.distance
FROM vec_chunks v JOIN chunks c ON c.id = v.chunk_id
WHERE v.embedding MATCH :vector_float32 AND k = 5
ORDER BY v.distance;
```

## Configuración

Opcional, en `backend/.env` (ver [backend/.env.example](backend/.env.example)): rutas, modelo, `CHUNK_SIZE`, `CHUNK_OVERLAP`, `MAX_UPLOAD_MB`.
