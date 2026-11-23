# Seguridad

## Alcance

Este repositorio es una demostración de portafolio con una clínica ficticia y datos
sintéticos. Aun así, trata correo no confiable y datos clasificados, por lo que los reportes
de seguridad se toman en serio.

## Cómo reportar

No abras un issue público con una vulnerabilidad explotable. Usa el reporte privado de
seguridad de GitHub (pestaña **Security → Report a vulnerability**) o contacta al
mantenedor a través de su perfil de GitHub. Incluye:

- versión (`uv run clinic-mail version`) y sistema operativo;
- pasos mínimos para reproducir;
- impacto esperado y cualquier prueba de concepto sin datos reales.

## Modelo de amenaza (resumen)

- **Correo entrante no confiable**: MIME malformado, HTML con contenido oculto, texto con
  instrucciones para el modelo, enlaces de phishing, adjuntos peligrosos y suplantación de
  remitentes. Se mitiga con el parser acotado, los detectores deterministas, los delimitadores
  con nonce y la prohibición de ejecutar herramientas fuera de la puerta de política.
- **Fugas de datos**: P1–P4 nunca deben salir por canales de paciente. Se mitiga con
  clasificación por campo, filtro de salida, verificación de fundamento y auditoría
  encadenada.
- **Acciones no autorizadas**: toda herramienta mutadora se propone y solo se ejecuta tras
  aprobación humana; las llamadas desconocidas o por encima del permiso se bloquean y auditan.
- **Secretos**: solo desde variables de entorno o el llavero del sistema; nunca en SQLite,
  logs, trazas, respuestas de API ni interfaz. Los patrones `sk-` y credenciales se redactan.

El modelo de amenaza detallado y las técnicas de contención se publican en
`docs/adr/0006-email-threat-model.md` (tarea T4) y en `docs/POLICY.md` (tarea T3).
