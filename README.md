# PDF Mail Processor

Sistema que lee mails con PDFs adjuntos, extrae datos con LLM (OpenAI) según un schema configurable, y los envía a una API REST.

## Stack

- Python 3.11+, FastAPI, Jinja2, Bootstrap 5
- MySQL (BD synvia compartida con otros proyectos Genuvia, tablas con prefijo `mdr_`)
- SQLAlchemy ORM
- PyMuPDF (extracción directa de texto)
- PaddleOCR (OCR, opcional)
- OpenAI API (gpt-4o)
- Sesiones con cookie firmada (itsdangerous via Starlette)
- Login con contraseña única (bcrypt)

## Estructura

```
app/
  main.py           ← punto de entrada FastAPI
  config.py         ← carga config.ini
  db.py             ← engine + sesión SQLAlchemy
  models.py         ← ORM models (tablas mdr_*)
  schemas.py        ← constantes de estado + DEFAULT_APP_CONFIG
  auth.py           ← login/logout
  dependencies.py   ← helpers de inyección de dependencias
  utils/            ← file_utils, hash_utils, json_utils, template_utils, datetime_utils
  services/         ← mail, pdf, ocr, llm, validation, payload, api_delivery,
                       notification, duplicate, audit, job (orquestador)
  routes/           ← auth, dashboard, config, jobs, manual_test, mail
templates/          ← Jinja2 templates
static/             ← style.css
storage/            ← attachments/, manual_uploads/, exported_json/
logs/               ← app.log
config.ini          ← configuración técnica (NO subir a git)
init_db.py          ← script de inicialización
requirements.txt
```

## Instalación

### 1. Crear entorno virtual

```bash
python -m venv venv
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate
```

### 2. Instalar dependencias

```bash
pip install -r requirements.txt
```

### 3. Configurar config.ini

El archivo `config.ini` ya está presente con los valores de BD y OpenAI pre-configurados.

Los valores críticos que necesitás completar:
- `[security] password_hash` — se genera en el paso siguiente
- `[security] session_secret` — se genera en el paso siguiente

### 4. Inicializar base de datos

```bash
python init_db.py
```

Este script:
- Te pide la contraseña de acceso a la UI y genera el hash bcrypt
- Genera un session secret aleatorio
- Escribe ambos en `config.ini`
- Crea las tablas `mdr_*` en MySQL
- Inserta la configuración funcional default

Si querés generar el hash manualmente:
```bash
python -c "from passlib.hash import bcrypt; print(bcrypt.hash('tu_password'))"
```

### 5. Arrancar la aplicación

```bash
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Abrí el navegador en: http://127.0.0.1:8000

## Instalación de PaddleOCR (opcional)

PaddleOCR es necesario solo si tus PDFs no tienen texto embebido (ej: PDFs escaneados).
Es una dependencia pesada (~1-2GB de modelos).

```bash
# CPU version (Windows/Linux):
pip install paddlepaddle
pip install paddleocr
```

Si no está instalado, el sistema usa solo extracción directa con PyMuPDF.
Si el texto directo no es usable y PaddleOCR no está instalado, el job fallará con error claro.

## Configuración del sistema

Una vez iniciada la app, ingresá a `/config` para configurar:

- **IMAP**: casilla de donde leer mails con PDFs
- **SMTP**: para enviar notificaciones
- **Perfil de documento**: contexto para el LLM (tipo, instrucciones, idioma)
- **Output schema**: campos a extraer (JSON declarativo)
- **API REST**: dónde enviar el payload resultante
- **Notificaciones**: eventos y destinatarios
- **Opciones generales**: duplicados, modo envío manual, etc.

## Flujo de procesamiento

1. Mail llega a la casilla IMAP configurada
2. Se detectan adjuntos PDF
3. Se extrae texto con PyMuPDF (directo)
4. Si el texto no es legible, se usa OCR (PaddleOCR)
5. El texto va al LLM (gpt-4o) con el schema configurado
6. El LLM devuelve JSON estructurado
7. Se valida el JSON contra el schema
8. Se construye el payload REST
9. Se envía a la API configurada
10. Se notifica por mail si está configurado
11. Todo queda registrado en la BD

## Tablas MySQL (prefijo mdr_)

| Tabla | Descripción |
|-------|-------------|
| `mdr_app_config` | Configuración funcional global (1 fila) |
| `mdr_incoming_email` | Mails procesados desde IMAP |
| `mdr_email_attachment` | Adjuntos PDF extraídos de mails |
| `mdr_document_job` | Jobs de procesamiento de PDFs |
| `mdr_notification_log` | Notificaciones enviadas |
| `mdr_audit_log` | Auditoría de eventos |

## Rutas HTTP

| Método | Ruta | Descripción |
|--------|------|-------------|
| GET/POST | `/login` | Login |
| GET | `/logout` | Logout |
| GET | `/dashboard` | Dashboard principal |
| GET/POST | `/config` | Configuración global |
| GET | `/jobs` | Listado de jobs |
| GET | `/jobs/{id}` | Detalle de job |
| POST | `/jobs/{id}/reprocess` | Reprocesar completo |
| POST | `/jobs/{id}/regenerate-json` | Regenerar JSON (re-llama LLM) |
| POST | `/jobs/{id}/resend-api` | Reenviar payload a API |
| GET/POST | `/manual-test` | Prueba manual (upload PDF) |
| POST | `/mail/poll-now` | Polling manual de mails |
| GET | `/health` | Healthcheck |

## Limitaciones V1

- Un solo usuario / contraseña global
- No hay polling automático en background (solo manual desde UI o botón)
  - Para polling automático: configurar cron externo que llame `/mail/poll-now` con un header de sesión, o agregar APScheduler
- OCR requiere instalación separada de PaddleOCR
- No hay vista de PDFs embebidos en la UI (se muestran rutas en disco)
- No hay export masivo de JSONs
- No hay autenticación multi-tenant

## Seguridad

- `config.ini` contiene credenciales — NO subir a git (agregar a `.gitignore`)
- El hash de contraseña usa bcrypt (costo 12 por default)
- Las cookies de sesión están firmadas con `itsdangerous`
- Las rutas están protegidas — redirigen a `/login` sin sesión activa
