# MotorInferencia
Aldo André Rubio Cortez 22310381 7E

Motor de Inferencia Lógica (3er Parcial)

Programa en Python que analiza reglas en español, construye árboles semánticos (Tableaux) e incluye encadenamiento hacia adelante, encadenamiento hacia atrás e interfaz de voz (tanto en consola como en interfaz gráfica).

Instalación

Requiere Python 3.12 (recomendado en Windows para instalar PyAudio sin errores).

Con uv (recomendado):

uv venv --python 3.12
uv pip install SpeechRecognition pyttsx3 PyAudio


O con pip:

py -m pip install SpeechRecognition pyttsx3 PyAudio


(Si no cuentas con micrófono o falla PyAudio, el programa sigue funcionando normalmente con teclado).

Cómo ejecutar

python Motor3P.py


Al iniciar, elige la opción 1 para abrir la Interfaz Gráfica (recomendado) o usa las opciones del menú en consola.

1. Encadenamiento hacia Adelante

Deduce automáticamente todos los hechos posibles a partir de los hechos iniciales y muestra el orden en que se dispara cada regla.

En la Interfaz Gráfica: Escribe tus reglas y hechos (uno por línea) y presiona  Encad. Adelante.

En Consola: Elige la opción [3].

2. Encadenamiento hacia Atrás

Comprueba si una meta o pregunta se puede demostrar y muestra la cadena de reglas y submetas que la justifican.

En la Interfaz Gráfica: Escribe la pregunta en el campo  Meta (por ejemplo, ¿voy a trabajar?) y presiona  Demostrar Meta (Atrás).

En Consola: Elige la opción [4] y escribe la meta.

3. Interfaz de Voz

Permite dictar reglas, hechos o preguntas por micrófono. El sistema responde en voz alta únicamente los resultados finales.

En la Interfaz Gráfica:

Selecciona tu micrófono en el menú  Mic (esquina superior derecha).

 Dictar Regla/Hecho: dicta una regla o hecho para agregarlo al editor.

 Preguntar Meta por Voz: dicta una pregunta y escucha si se puede demostrar.

 Decir Conclusiones (Adelante): ejecuta encadenamiento hacia adelante y lee las conclusiones.

En Consola: Elige la opción [5] y di uno de estos comandos:

adelante: deduce hechos y lee las conclusiones.

atrás: escucha la meta y responde si se demuestra.

dictar: agrega una nueva regla o hecho.

salir: regresa al menú principal.

Ejemplo rápido de prueba

Pega estas reglas en el programa:

Si es de día, entonces voy a trabajar
Si voy a trabajar y no llueve, entonces salgo temprano
Es de día
No llueve


Adelante: dispara R1 (es de día → voy a trabajar) y luego R2 (voy a trabajar y no llueve → salgo temprano).

Atrás: pregunta ¿salgo temprano? y el sistema demuestra la meta recorriendo R2 → R1 → hechos iniciales.