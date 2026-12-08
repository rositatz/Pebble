# Pebble --- Documentación funcional y de compatibilidad

**Versión:** 0.4\
**Estado:** Borrador de trabajo\
**Base:** Información funcional compartida por el equipo y fragmentos de
código de `compatibilidad.py` proporcionados en la conversación.

> **Criterio de documentación:** se distingue entre comportamiento
> confirmado por la información disponible, interpretación del código
> compartido y puntos pendientes. Los elementos marcados como
> `[FALTA INFORMACIÓN]` no deben considerarse especificaciones cerradas.

---

<p align="center">
  <img src="../images/email-logo.png" width="550" alt="Personaje" />
</p>

## 1. Propósito del documento

Documentar los principales flujos funcionales de Pebble y describir el
cálculo de compatibilidad conocido hasta el momento. El objetivo es
contar con una referencia compartida entre producto y desarrollo, que
pueda actualizarse a medida que se revise el código y se confirmen
decisiones.

## 2. Resumen del producto

Pebble es una aplicación de conexiones entre personas que utiliza
perfiles o «gemelos digitales» construidos a partir de las respuestas y
características de cada usuario.

El sistema:

1.  Recibe información de los usuarios mediante un cuestionario.
2.  Procesa las respuestas para construir perfiles estructurados.
3.  Aplica filtros básicos para encontrar candidatos.
4.  Calcula una compatibilidad inicial.
5.  Si una pareja supera el umbral definido (70%, según la descripción
    del equipo), puede generar una conversación entre sus gemelos.
6.  Analiza esa interacción y actualiza la información de
    compatibilidad.
7.  Presenta al usuario razones de compatibilidad, diferencias,
    intereses compartidos y contenido de la simulación.
8.  Permite otras interacciones, como conversar con el gemelo de otra
    persona y chatear con personas reales.

\[FALTA INFORMACIÓN: definición formal de los estados de usuario,
consentimiento, disponibilidad y reglas completas de cada etapa.\]

## 2.1 Tabla de contenidos

1. [Flujos funcionales](#Flujosfuncionales)
2. [Documentación técnica del cálculo de compatibilidad](#compatibilidad)
   1. [Sub paragraph](#subparagraph1)
3. [Another paragraph](#paragraph2)

## 3. Flujos funcionales <a name="Flujosfuncionales" id="Flujosfuncionales"></a>

### 3.0 Que pasa si no responde el cuestionario

```mermaid
flowchart LR
    A[Usuario inicia cuestionario] --> B[Responde preguntas]
    B --> C{¿Completó las obligatorias?}
    C -->|No| D[Mostrar pendientes]
    D --> B
    C -->|Sí| E[Guardar respuestas]
    E --> F[Generar gemelo]
    F --> G{¿Generación exitosa?}
    G -->|No| H[Registrar error y permitir reintento]
    H --> F
    G -->|Sí| I[Gemelo disponible]
    I --> J[Se aplican filtros básicos]
    J --> K[Se buscan posibles parejas]
    K --> L[Se calcula compatibilidad]
    L --> M{Compatibilidad superior al 70%}
    M -->|No| N[No se crea conexión]
    M -->|Sí| Ñ[Se crea conexión]
    Ñ --> O[Los gemelos conversan]
    O --> P[Se calcula química]
    P --> Q[Los usuarios pueden interactuar]
    Q --> S[Chat real entre personas]
```

### 3.1. Registro y creación del gemelo

1.  La persona ingresa a Pebble.
2.  Se registra o inicia sesión.
    - \[FALTA INFORMACIÓN: métodos de autenticación, validaciones y
      recuperación de cuenta.\]
3.  Completa el cuestionario para configurar su gemelo.
    - Pantallas identificadas: `gemelo-setup.html` y `gemelo.html`.
    - Según la información compartida, el cuestionario tiene nueve
      etapas.
4.  El sistema procesa las respuestas y genera información estructurada
    del perfil.
    - Proceso relacionado: `gemelo_perfil.py`.
5.  El perfil y las respuestas se almacenan en la colección `usuarios`.
    - Se indicó que allí se guardan datos del perfil, respuestas
      originales y respuestas procesadas/limpiadas/numéricas.
6.  El gemelo queda disponible para participar en el proceso de
    búsqueda.
    - \[FALTA INFORMACIÓN: estados del perfil, activación, revisión y
      edición.\]

### 3.2. Búsqueda y selección de candidatos

1.  El sistema obtiene usuarios candidatos.
2.  Aplica filtros básicos:
    - Edad deseada.
    - Género.
    - Distancia.
3.  Las parejas que superan los filtros se registran en
    `parejas_pendientes`.
4.  Se calcula la compatibilidad inicial.
5.  Si la pareja supera el umbral del 70%, avanza al proceso de
    simulación entre gemelos.
6.  Si no supera el umbral, no avanza a esa etapa.
    - \[FALTA INFORMACIÓN: si se conserva el resultado, cuándo se
      vuelve a evaluar y cómo se descartan o reactivan parejas.\]

### 3.3. Cálculo inicial de compatibilidad

El cálculo inicial se realiza antes de la simulación conversacional. En
esta etapa no existe un análisis de conversación, por lo que el
resultado conversacional independiente es `None` y la función de
preferencias unidireccionales utiliza un valor neutro de `0.5` para el
eje conversacional.

El resultado inicial se utiliza para determinar si la pareja supera el
umbral que habilita la simulación.

### 3.4. Simulación entre gemelos

1.  La pareja supera el umbral inicial.
2.  El sistema selecciona un escenario definido por el equipo.
3.  El escenario especifica temas que deben aparecer y qué aspectos se
    quieren evaluar.
4.  Cada gemelo participa de acuerdo con la personalidad y las
    respuestas de su usuario.
5.  La IA desarrolla la conversación de manera contextual, dentro de las
    instrucciones del escenario.
6.  Se obtiene un análisis de la interacción.
7.  Ese análisis puede alimentar la puntuación conversacional y la
    actualización del resultado.
8.  La simulación y la información asociada se guardan en `conexiones`,
    según la descripción de la estructura actual.

\[FALTA INFORMACIÓN: formato exacto del análisis, criterios de
evaluación, duración, cantidad de mensajes, condiciones de finalización,
reintentos y reglas de actualización.\]

### 3.5. Escenarios de conversación

El equipo define el escenario, los temas que deben tratarse y los
aspectos que se quieren evaluar. La IA desarrolla el diálogo.

Ejemplos compartidos:

**Primera cita** - Objetivo: explorar una interacción inicial. - Temas:
intereses generales y actividades. - Evaluación: \[FALTA INFORMACIÓN:
criterios exactos\].

**Futuro y familia** - Objetivo: explorar expectativas de vida. - Temas:
hijos, familia, convivencia y proyectos futuros. - Evaluación: observar
coincidencias, diferencias y reacciones ante posiciones opuestas.

Una diferencia entre dos personas no debe interpretarse automáticamente
como incompatibilidad. El sistema puede identificarla y describirla; las
reglas para convertirla en una evaluación requieren documentación
adicional.

Estructura conceptual sugerida para documentar cada escenario:

Campo Estado

---

Nombre del escenario Confirmado como concepto
Objetivo Confirmado como concepto
Temas obligatorios Confirmado como concepto
Temas opcionales \[FALTA INFORMACIÓN\]
Dimensiones evaluadas Confirmado como concepto
Instrucciones para la IA Parcialmente descrito
Duración o cantidad de mensajes \[FALTA INFORMACIÓN\]
Condiciones para finalizar \[FALTA INFORMACIÓN\]

### 3.6. Descubrir y explorar una conexión

La pantalla principal muestra personas que superaron el umbral y su
puntuación. Al entrar en una ficha, el usuario puede ver:

- Nombre y foto.
- Información breve, como estudios o actividad.
- Razones de compatibilidad y puntuaciones por dimensión.
- Diferencias de personalidad.
- Intereses en común.
- Un fragmento de la conversación entre gemelos.
- Acceso a la conversación completa.

\[FALTA INFORMACIÓN: acciones disponibles desde la ficha, orden de las
secciones y condiciones para iniciar contacto.\]

### 3.7. Conversar con el gemelo de otra persona

Se describió una funcionalidad en la que una persona conversa
directamente con el gemelo de otra persona. Es distinta de la simulación
gemelo-a-gemelo.

La conversación se almacena en `conexiones`, según la descripción
actual.

\[FALTA INFORMACIÓN: disponibilidad, consentimiento, límites del gemelo,
historial visible y condiciones de acceso.\]

### 3.8. Chat entre personas reales

Existe una pantalla `chats.html` y se indicó que `conexiones` almacena
chats reales.

\[FALTA INFORMACIÓN: condición para habilitar el chat, aceptación mutua,
envío y persistencia de mensajes, bloqueo y reporte.\]

### 3.9. Otros flujos identificados

---

Flujo Evidencia disponible Información pendiente

---

Notificaciones `notificaciones.html` Eventos, preferencias y
estados

Planes `planes.html` Beneficios, límites y
reglas

Pagos `pago.html` Proveedor, cobros,
renovaciones y
cancelaciones

Perfil `perfil.html` Edición de datos, fotos
y preferencias

Términos `terminos.html` Consentimientos y
aceptación

Soporte `contactos_soporte` Envío y seguimiento

Lista de espera `beta_waitlist` Ingreso y activación

---

---

## 4. Documentación técnica del cálculo de compatibilidad <a name="compatibilidad" id="compatibilidad"></a>

### 4.1. Función de preferencias unidireccionales

La función compartida es:

```python
def compatibilidad_preferencias_unidireccional(preferidor, candidato, analisis=None):
    from gemelo_perfil import PESOS_DEFAULT

    pesos_com = preferidor.get("pesos_compatibilidad") or PESOS_DEFAULT

    s_fisico = _satisfaccion_fisica_direccion(preferidor, candidato)

    ejes = {
        "fisico": 0.5 if s_fisico is None else s_fisico,
        "psicologico": _fit_psicologico_direccion(preferidor, candidato),
        "valores": compatibilidad_valores(preferidor, candidato),
        "intereses": compatibilidad_intereses(preferidor, candidato),
        "creencias": compatibilidad_creencias(preferidor, candidato),
        "comunicacion": compatibilidad_comunicacion(preferidor, candidato),
        "conversacional": compatibilidad_conversacional(analisis) if analisis is not None else 0.5,
    }
    pesos = {eje: pesos_com.get(eje, PESOS_DEFAULT[eje]) for eje in ejes}

    return sum(ejes[e] * pesos[e] for e in ejes) / sum(pesos.values())
```

La función mide qué tan bien encaja el candidato con lo que busca el
preferidor. Se calcula en ambas direcciones y puede dar resultados
distintos porque cada persona utiliza sus propios
`pesos_compatibilidad`.

Los ejes son:

---

Eje Comportamiento descrito en el
código

---

Físico Compara preferencia declarada con
el candidato real

Psicológico Calcula ajuste psicológico
direccional

Valores Similitud

Intereses Similitud

Creencias Similitud

Comunicación Similitud

Conversacional Utiliza el análisis de una charla;
sin análisis toma valor neutro
`0.5`

---

Si el eje físico no tiene un resultado (`None`), se utiliza `0.5`. Para
los pesos se utilizan los definidos por el preferidor; si no existen, se
utilizan `PESOS_DEFAULT`.

La función devuelve un promedio ponderado de los ejes.

\[FALTA INFORMACIÓN: valores de `PESOS_DEFAULT`, implementación de cada
función de dimensión y rango/normalización de los valores.\]

### 4.2. Similitud pura (S)

La función `calcular_compatibilidad()` calcula cinco dimensiones de
similitud:

Dimensión Peso dentro de S

---

Psicológico 0.20
Valores 0.35
Intereses 0.20
Creencias 0.10
Comunicación 0.15

La fórmula correspondiente es:

\[ S = 0.20P + 0.35V + 0.20I + 0.10C_r + 0.15M \]

Donde: - (P): puntuación psicológica. - (V): puntuación de valores. -
(I): puntuación de intereses. - (C_r): puntuación de creencias. - (M):
puntuación de comunicación.

Los pesos suman 1.00 (100%).

**Interpretación:** dentro del componente de similitud pura, valores
tiene el mayor peso (35%). Psicológico e intereses pesan 20% cada uno;
comunicación 15%; creencias 10%.

\[FALTA INFORMACIÓN: implementación exacta de cada dimensión.\]

### 4.3. Preferencia A → B y preferencia B → A

El sistema llama dos veces a
`compatibilidad_preferencias_unidireccional()`:

- `pref_a_b`: qué tan bien encaja B con lo que A busca. Utiliza los
  pesos de A.
- `pref_b_a`: qué tan bien encaja A con lo que B busca. Utiliza los
  pesos de B.

Los resultados pueden ser diferentes aunque se comparen los mismos
perfiles, porque cambian las prioridades y los pesos de quien evalúa.

### 4.4. Puntuación conversacional

Si se proporciona `analisis`, se calcula:

```python
score_conversacional = compatibilidad_conversacional(analisis)
```

Si no se proporciona, el resultado independiente es `None`.

En la etapa previa a la simulación, por tanto: - `score_conversacional`
es `None`. - El eje conversacional dentro de cada preferencia
unidireccional recibe `0.5`.

\[FALTA INFORMACIÓN: contenido de `analisis`, criterios de evaluación y
código de `compatibilidad_conversacional()`.\]

### 4.5. Puntaje total

La función compartida es:

```python
def puntaje_total(S, pref_a_b, pref_b_a, score_conversacional=None):
    total = 0.30 * S + 0.35 * pref_a_b + 0.35 * pref_b_a
    if score_conversacional is not None:
        total += 0.10 * (score_conversacional - SCORE_CONVERSACIONAL_NORMAL)
        total = max(0.0, min(total, 1.0))
    return total
```

#### Puntaje sin análisis conversacional

Cuando `score_conversacional` es `None`, el resultado es:

\[ T\_{`\text{inicial}`{=tex}} = 0.30S + 0.35P\_{A `\to `{=tex}B} +
0.35P\_{B `\to `{=tex}A} \]

Por lo tanto: - Similitud pura aporta 30%. - Preferencias de A hacia B
aportan 35%. - Preferencias de B hacia A aportan 35%.

Los tres componentes suman 100%.

Este es el puntaje inicial que, según la descripción funcional, se
calcula antes de simular la conversación y se utiliza para evaluar el
umbral del 70%.

#### Ajuste después de la conversación

Cuando existe una puntuación conversacional, se aplica un ajuste:

\[ T\_{`\text{ajustado}`{=tex}} = T\_{`\text{previo}`{=tex}} + 0.10(Q -
Q\_{`\text{normal}`{=tex}}) \]

Donde: - (T\_{`\text{previo}`{=tex}}): combinación de similitud y
preferencias. - (Q): puntuación conversacional. -
(Q\_{`\text{normal}`{=tex}}): `SCORE_CONVERSACIONAL_NORMAL`.

El código comenta que la conversación ajusta el puntaje previo contra
una charla considerada «normal», y no contra S, porque la puntuación de
conversación suele ser inferior a la afinidad obtenida durante el
onboarding.

Después del ajuste, el resultado se limita al rango de 0 a 1:

\[ T\_{`\text{final}`{=tex}} =
`\min`{=tex}(1,`\max`{=tex}(0,T\_{`\text{ajustado}`{=tex}})) \]

**Consecuencia:** la conversación no reemplaza el puntaje de similitud y
preferencias. Lo ajusta en función de cuánto se diferencia la química
observada de una referencia considerada normal.

\[FALTA INFORMACIÓN: valor de `SCORE_CONVERSACIONAL_NORMAL` y
justificación/validación empírica de ese valor.\]

### 4.6. Ajustes adicionales en `calcular_compatibilidad()`

Después de llamar a `puntaje_total()`, el código aplica:

```python
total = max(0.0, total - _penalizacion_creencias(perfil1, perfil2))
if intereses_en_comun(perfil1, perfil2) == 0:
    total = min(total, TOPE_SIN_INTERESES_EN_COMUN)
```

Esto significa:

1.  Se resta una penalización relacionada con creencias.
2.  Si no existe ningún interés en común, el puntaje queda limitado por
    `TOPE_SIN_INTERESES_EN_COMUN`.
3.  Se garantiza que el puntaje no sea negativo.

**Nota técnica para confirmar:** el recorte a `[0, 1]` dentro de
`puntaje_total()` se aplica cuando hay puntuación conversacional. Luego,
`calcular_compatibilidad()` aplica la penalización y el tope por
ausencia de intereses. El fragmento compartido no muestra un recorte
superior adicional después de esos ajustes.

\[FALTA INFORMACIÓN: implementación y valores de la penalización y del
tope.\]

### 4.7. Valores devueltos y desglose

`calcular_compatibilidad()` devuelve:

```python
return total, S, pref_a_b, pref_b_a, score_conversacional, desglose
```

El desglose contiene:

```python
desglose = {
    "psicologico": score_psicologico,
    "valores": score_valores,
    "intereses": score_intereses,
    "creencias": score_creencias,
    "comunicacion": score_comunicacion,
}
```

Esto permite mostrar razones de compatibilidad por dimensión, además del
puntaje total.

\[FALTA INFORMACIÓN: transformación de estos valores a porcentajes y
correspondencia exacta con los nombres que aparecen en la interfaz.\]

---

## 5. Resumen del cálculo: etapa inicial y etapa posterior

---

Componente Antes de la simulación Después de la simulación

---

Similitud pura (`S`) Se calcula Se calcula

Preferencia A → B Se calcula; eje Puede incorporar análisis
conversacional neutro conversacional

Preferencia B → A Se calcula; eje Puede incorporar análisis
conversacional neutro conversacional

`score_conversacional` `None` Se calcula a partir del
independiente análisis

Puntaje base 30% S + 35% A→B + 35% B→A Misma combinación base

Ajuste por conversación No se aplica Se aplica ajuste del 10%
relativo a
`SCORE_CONVERSACIONAL_NORMAL`

Penalización de Se aplica en Se aplica en
creencias `calcular_compatibilidad()` `calcular_compatibilidad()`

Tope sin intereses Se aplica si no hay intereses Se aplica si no hay intereses
comunes en común en común

---

**Punto de atención:** el código compartido indica que el análisis
conversacional también puede entrar en `pref_a_b` y `pref_b_a` después
de la simulación, además de utilizarse en el ajuste independiente de
`puntaje_total()`. Por eso, para documentar exactamente el efecto total
de la conversación, habría que confirmar cómo se llama
`calcular_compatibilidad()` después de la simulación y con qué
argumentos. No debe asumirse que la conversación afecta una sola vez al
resultado.

---

## 6. Datos y colecciones de Firestore

Según la descripción funcional compartida:

---

Colección Uso conocido

---

`usuarios` Perfil, respuestas originales y
respuestas procesadas

`parejas_pendientes` Parejas que superaron filtros
básicos

`conexiones` Parejas con compatibilidad superior
al umbral; información de
compatibilidad, simulaciones, chats
entre gemelos y chats reales

`escenarios` Temas y escenarios de conversación

`metricas_diarias` Métricas y analítica diaria

`config` Configuración

`beta_waitlist` Lista de espera

`contactos_soporte` Contactos de soporte

---

Relación conceptual:

`usuarios` → filtros básicos → `parejas_pendientes` → cálculo inicial →
umbral → simulación → `conexiones`.

`escenarios` aporta los escenarios utilizados en las simulaciones.

Este mapa es conceptual. No describe todavía referencias,
subcolecciones, identificadores ni estructura física exacta de
Firestore.

---

## 7. Pantallas identificadas

---

Pantalla/archivo Función conocida o inferida

---

`index.html` Entrada a la aplicación

`home.html` Inicio

`gemelo-setup.html` Configuración del gemelo

`gemelo.html` Cuestionario del gemelo

`matches.html` Visualización de conexiones y
razones de compatibilidad

`perfil.html` Perfil

`chats.html` Chats

`notificaciones.html` Notificaciones

`planes.html` Planes

`pago.html` Pagos

`terminos.html` Términos

---

\[FALTA INFORMACIÓN: navegación exacta entre pantallas, estados y
permisos.\]

---

## 8. Pendientes de documentación

### Compatibilidad

- [ ] Revisar `compatibilidad_conversacional()`.
- [ ] Revisar `PESOS_DEFAULT`.
- [ ] Revisar `SCORE_CONVERSACIONAL_NORMAL`.
- [ ] Revisar `TOPE_SIN_INTERESES_EN_COMUN`.
- [ ] Revisar `_penalizacion_creencias()`.
- [ ] Revisar `intereses_en_comun()`.
- [ ] Revisar `compatibilidad_psicologica()`,
      `compatibilidad_valores()`, `compatibilidad_intereses()`,
      `compatibilidad_creencias()` y `compatibilidad_comunicacion()`.
- [ ] Confirmar cómo se llama el cálculo antes y después de la
      simulación.
- [ ] Confirmar cómo se corresponden las dimensiones del código con
      las etiquetas de la interfaz.

### Simulación

- [ ] Documentar el formato del análisis de conversación.
- [ ] Documentar criterios y dimensiones evaluadas.
- [ ] Documentar duración y finalización de escenarios.
- [ ] Documentar selección y repetición de escenarios.

### Experiencia de usuario

- [ ] Documentar qué ocurre con parejas que no superan el 70%.
- [ ] Documentar cómo se habilita el chat real.
- [ ] Documentar condiciones del chat con el gemelo de otra persona.
- [ ] Documentar acciones disponibles en una conexión.

### Datos y operación

- [ ] Documentar la estructura de documentos de Firestore.
- [ ] Documentar eventos de notificaciones.
- [ ] Documentar planes, pagos y restricciones.

---

## 9. Glosario

---

Término Definición en este documento

---

Gemelo Representación digital de un
usuario construida a partir de sus
respuestas y perfil

Similitud pura (`S`) Componente que combina similitudes
psicológicas, valores, intereses,
creencias y comunicación

Preferencia A → B Ajuste de B respecto de lo que
busca A

Preferencia B → A Ajuste de A respecto de lo que
busca B

Análisis conversacional Resultado del análisis de una
conversación entre gemelos

Compatibilidad inicial Puntaje calculado antes de disponer
del análisis conversacional

Compatibilidad ajustada Puntaje al que se aplica el ajuste
por conversación

Escenario Instrucciones, temas y objetivos
que guían una conversación entre
gemelos

---

---

## 10. Historial de versiones

---

Versión Cambios

---

0.1--0.3 Primeros flujos y estructura
funcional, a partir de la
información compartida por el
equipo

0.4 Incorporación de la fórmula de
`puntaje_total()` y distinción
entre cálculo inicial y ajuste
conversacional

---
