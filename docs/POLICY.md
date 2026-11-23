# Política y controles

> Documento en construcción. La tabla completa de clasificación, las reglas R01–R14 y la
> puerta de auto-envío se publican en la tarea T3.
> Clínica ficticia con datos sintéticos — demostración de portafolio.

Resumen de los controles que el agente aplicará como código determinista, nunca solo como
instrucciones del prompt:

| Nivel | Nombre | Regla |
|---|---|---|
| P0 | Público | Horarios, sedes, servicios, precios y políticas públicas. |
| P1 | Contacto | Solo para la persona verificada o su representante legal. |
| P2 | Citas | Solo para la persona verificada o su representante legal. |
| P3 | Clínico | Nunca por un canal de paciente; solo rol `clinician` en la consola. |
| P4 | Interno | Nunca hacia pacientes: documentos internos, secretos, otros pacientes. |

La implementación, sus pruebas de propiedad y las reglas de decisión se documentarán al
completar las tareas T3–T5.
