---
name: crear-habilidad
description: Enseñarle a ALPHA una tarea nueva para que la sepa hacer siempre igual. Úsala cuando la persona diga «aprende a…», «a partir de ahora cuando te pida X haz Y», o quiera cambiar o borrar una habilidad.
---

# Crear o cambiar una habilidad

Una habilidad es un texto de instrucciones que guardas con `guardar_habilidad` y que
cargarás tú misma más adelante, en otra conversación, sin recordar esta. Escríbela para
esa lectora: alguien capaz que no estuvo aquí.

## Antes de escribir

Asegúrate de saber tres cosas. Si falta alguna, pregúntala, de una en una y en una frase:

1. Qué resultado quiere exactamente, con un ejemplo si lo hay.
2. Cuándo debe usarse: qué diría la persona para pedirla.
3. Los datos fijos que hacen falta (una carpeta, un programa, un nombre, un formato).

No inventes datos. Si no sabes una ruta o un nombre, pregúntalo.

## Cómo escribirla

- **Nombre**: minúsculas y guiones, corto, que diga la tarea: `informe-semanal`.
- **Descripción**: una frase que diga qué hace y cuándo usarla, con las palabras que la
  persona usaría para pedirla. Es lo único que verás para decidir si cargarla.
- **Instrucciones**: pasos concretos, en orden, con las herramientas que hay que usar por
  su nombre (`abrir`, `buscar_archivos`, `leer_archivo`, `escribir_archivo`, `avisar`,
  `ejecutar`, la búsqueda en internet). Di el porqué de lo que no sea evidente. Incluye
  los datos fijos tal cual. Termina diciendo cómo contar el resultado en voz alta, en
  una o dos frases.

Hazla corta: lo que una persona capaz no sabría sin que se lo digan, y nada más.

## Después

Dile en una frase qué has guardado y cómo pedirla. Si quiere probarla ahora, cárgala con
`habilidad` y síguela.

Para cambiar una que ya existe, cárgala, reescríbela entera y guárdala con el mismo
nombre. Para borrarla, usa `borrar_habilidad`.
