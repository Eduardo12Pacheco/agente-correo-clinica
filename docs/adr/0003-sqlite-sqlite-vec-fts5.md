# ADR 0003 — SQLite + sqlite-vec + FTS5 para persistencia local

## Contexto

El producto debe funcionar sin servidores ni cuentas: un solo proceso local atiende
la API, la UI y el agente de correo. Necesitamos persistencia transaccional para
pacientes, citas, hilos, tickets, borradores, auditoría y trazas; búsqueda híbrida
léxica y semántica sobre la base de conocimiento; y durabilidad del *checkpoint* de
LangGraph para sobrevivir reinicios. El volumen esperado es pequeño (decenas de
miles de filas, menos de 2 000 fragmentos de KB), por lo que la simplicidad
operativa pesa más que la concurrencia de escritura.

## Decisión

Usamos un único archivo SQLite en `${CLINIC_HOME}/clinic.sqlite` con WAL,
`synchronous=NORMAL`, `foreign_keys=ON` y `busy_timeout=5000`, a través de
SQLAlchemy 2.1 con mapeo tipado (`Mapped[...]`). El esquema se versiona con Alembic:
`clinic-mail serve` migra automáticamente al arrancar y `doctor` comprueba la
revisión. La configuración de Alembic se construye en código con
`importlib.resources`, de modo que no depende de un `alembic.ini` en el directorio
de trabajo.

Cada columna lleva `info={"classification": "P0"…"P4"}` y un test de arquitectura
falla ante cualquier columna sin etiqueta. El borrado LOPDP anonimiza los valores
P1–P3, conserva la cadena de auditoría con un *tombstone* y elimina los `.eml`
crudos; no se borran filas de auditoría.

La auditoría es una tabla append-only con `sha256(prev_hash + canonical_json(row))`
y triggers `BEFORE UPDATE`/`BEFORE DELETE` que abortan la operación. Los eventos se
serializan con `BEGIN IMMEDIATE` más un cerrojo en proceso para que 4 hilos puedan
añadir 200 eventos sin romper la cadena.

La búsqueda semántica usará `sqlite-vec` en tablas `vec0` separadas para los
índices `public` e `internal`, con FTS5 para BM25 y fusión RRF (k=60). Si la
extensión no se puede cargar (Python sin extensiones o binario empaquetado), se
usa un índice vectorial de fuerza bruta en Python sobre `float32` BLOB; ambos
implementan el mismo contrato. Las tablas FTS5 y `vec0` las crea el indexador de
RAG porque la dimensión depende del modelo de *embeddings*; el esquema base ya
incluye `kb_documents`, `kb_chunks` y `kb_meta`.

## Consecuencias

- Ventajas: instalación sin servicios, copia de seguridad = copiar un archivo,
  transacciones ACID, WAL permite leer mientras se escribe, auditoría verificable
  sin infraestructura externa, y el *fallback* de fuerza bruta mantiene la RAG
  funcional en binarios donde `sqlite-vec` no carga.
- Costes: un solo escritor (suficiente para una clínica y para la demo), hay que
  vigilar `SQLITE_BUSY` con `busy_timeout`, y las migraciones deben probarse contra
  Windows/macOS además de Linux. `sqlite-vec` no publica sdist: el *wheel* se
  elige por plataforma y el empaquetado PyInstaller debe incluir su biblioteca.
- Las fechas se guardan como texto ISO-8601 con offset mediante un `TypeDecorator`
  porque el tipo `DATETIME` de SQLite pierde la zona horaria; así la API siempre
  devuelve instantes conscientes de `America/Guayaquil`.

## Alternativas consideradas

- **PostgreSQL**: mejor concurrencia y búsqueda vectorial nativa (`pgvector`), pero
  exige un servidor, credenciales y backups; contradice el requisito *local-first*.
- **DuckDB**: analítica excelente, pero su modelo transaccional y de escritura
  concurrente no encaja con una bandeja de correo que actualiza filas por evento.
- **Archivos JSON + índice en memoria**: simple para una demo, pero sin
  transacciones, sin unicidad de tickets ni cadena de auditoría fiable.
- **Base de datos vectorial dedicada (Chroma/Qdrant)**: un servicio más que
  instalar y versionar; `sqlite-vec` mantiene todo en el mismo archivo y permite
  separar scopes por tabla.
