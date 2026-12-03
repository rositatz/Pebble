#Se conecta a Firestore y lee la colección usuarios.

#Filtra parejas por ubicación, rango de edad y preferencias básicas.

#Revisa qué parejas no han sido evaluadas antes y crea los registros en parejas_evaluacion en estado PENDIENTE.
import os
import json
import random
import re
import unicodedata

from gemelo_perfil import construir_perfil_gemelo

# El cliente de OpenAI se crea recién al usarlo (ver _client()), no al importar
# el módulo: así se puede armar/comparar perfiles y correr los tests sin tener
# el paquete openai instalado ni una API key configurada.
_client = None


def client():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client

def _json_de_texto(texto):
    texto = (texto or "").strip()
    try:
        return json.loads(texto)
    except ValueError:
        pass
    # Bedrock no tiene modo JSON: a veces la respuesta viene entre ``` o con texto alrededor.
    m = re.search(r"\{.*\}", texto, re.DOTALL)
    if not m:
        raise ValueError(f"La respuesta del modelo no trae JSON: {texto[:200]}")
    return json.loads(m.group(0))


def _completar_json(messages):
    """Llamada al modelo que devuelve un JSON ya parseado. Con
    LLM_PROVIDER=bedrock usa el mismo proveedor que el chat de los gemelos."""
    if (os.getenv("LLM_PROVIDER") or "openai").strip().lower() == "bedrock":
        from simulador import _completar_bedrock
        response = _completar_bedrock(messages, temperature=0.2, max_tokens=1500)
    else:
        response = client().chat.completions.create(
            model="gpt-5.6-terra",
            messages=messages,
            response_format={"type": "json_object"},
        )
    return _json_de_texto(response.choices[0].message.content)


# El mapeo atraeMas/persEngancha -> objetivo numérico de personalidad vive
# en gemelo_perfil.MAPA_PREFERENCIAS_PERSONALIDAD (se arma junto con el
# resto del perfil, no acá).
def analizar_conversacion(historial_chat):

    prompt_analisis = f"""
    Analiza la siguiente conversación entre dos usuarios.

    Devuelve únicamente JSON válido, con esta forma exacta (un número
    plano para cada uno de estos campos, en escala 0.0 a 1.0 -- NUNCA un
    objeto anidado ni un string, solo el número):

    - quimica: number
    - interes_mutuo: number
    - comodidad: number
    - tension: number
    - empatia: number
    - humor: number
    - coqueteo: number
    - compatibilidad_emocional: number
    - compatibilidad_intelectual: number
    - red_flags: array de strings (vacío si no hay ninguna)
    - resumen_interaccion: string

    Conversación:
    {historial_chat}
    """

    analisis = _completar_json([
        {
            "role": "system",
            "content": (
                "Eres un analista de comportamiento social "
                "y compatibilidad romántica."
            )
        },
        {
            "role": "user",
            "content": prompt_analisis
        }
    ])

    return analisis
def extraer_aprendizaje_chats(mensajes, intereses_actuales=None):
    """Analiza mensajes REALES que la persona escribió (chat con su propio
    gemelo + chats con matches, solo mensajes propios) y devuelve señales
    para que el gemelo hable/se relacione más parecido a como esa persona
    escribe de verdad. A propósito NO devuelve ni toca personalidad/valores
    numéricos -- esos siguen viniendo solo del onboarding (ver
    main.actualizar_aprendizaje_gemelo), así que esto es puramente
    descriptivo: estilo de escritura + intereses nuevos que se mencionaron
    de verdad, nunca inventados."""

    intereses_actuales = intereses_actuales or []
    texto_mensajes = "\n".join(f"- {m}" for m in mensajes)

    prompt = f"""
    Estos son mensajes reales que una persona escribió en distintas
    conversaciones (con su propio asistente de IA y con otras personas en
    una app de citas). Analizá SOLO su forma de escribir y de relacionarse
    -- no evalúes ni juzgues el contenido.

    Devolvé únicamente JSON válido con esta forma:
    {{
      "estilo": "2-3 oraciones describiendo cómo escribe (largo de
        mensajes, tono, humor, formalidad, muletillas) y cómo se relaciona
        (directo/a, cariñoso/a, reservado/a, etc.). Incluí SIEMPRE una
        frase puntual sobre emojis: si en los mensajes usa emojis de
        verdad, decí cuáles (los que se repitan) y con qué frecuencia
        (mucho, de vez en cuando, muy poco) -- si NO usa ninguno en los
        mensajes, decilo explícitamente ('no usa emojis'). Nunca falta
        esta frase, ni inventes emojis que no aparezcan en el texto real.
        Incluí TAMBIÉN, sin idealizar, qué tan elaboradas/ingeniosas son
        sus respuestas en la práctica real (ej: 'respuestas cortas y
        directas, no busca ser ingenioso/a', o 'construye chistes/
        referencias con elaboración', o 'tarda en encontrar qué decir,
        respuestas simples') -- esto se usa después como techo real de
        qué tan 'brillante' puede sonar el gemelo, así que tiene que ser
        fiel a lo que se ve en el texto, no una versión mejorada.",
      "ejemplos_textuales": ["2 o 3 mensajes copiados TAL CUAL del texto
        de entrada (sin parafrasear, sin corregir, sin mejorar), elegidos
        por ser representativos de su nivel real de elaboración/ingenio
        -- ni los más flojos ni los más logrados, los más típicos.
        Lista vacía si los mensajes son muy pocos o muy cortos para
        elegir algo representativo."],
      "intereses_nuevos": ["intereses o gustos que se notan en los
        mensajes y que NO están ya en esta lista: {', '.join(intereses_actuales) or 'ninguno'}
        -- lista vacía si no hay ninguno claro, nunca inventes"]
    }}

    Mensajes:
    {texto_mensajes}
    """

    resultado = _completar_json([
        {
            "role": "system",
            "content": "Analizás estilo de escritura a partir de mensajes reales. Nunca inventás datos que no estén en el texto."
        },
        {"role": "user", "content": prompt}
    ])
    return {
        "estilo": (resultado.get("estilo") or "").strip(),
        "ejemplos_textuales": [str(e).strip() for e in (resultado.get("ejemplos_textuales") or []) if str(e).strip()],
        "intereses_nuevos": [str(i).strip() for i in (resultado.get("intereses_nuevos") or []) if str(i).strip()],
    }


def extraer_correcciones_gemelo(mensajes_a_gemelo):
    """Analiza mensajes que la persona le escribió a SU PROPIO gemelo (chat
    personal, gemelo.html -- NUNCA charlas con matches) y detecta
    instrucciones EXPLÍCITAS que le dio sobre cómo comportarse o hablar (ej:
    "dejá de decir posta", "no me llames Rosita, decime Rosi", "hablame más
    corto"). Sin esto, una corrección solo vivía en el historial de ESA
    conversación puntual (los últimos mensajes que se mandan en cada llamada,
    ver chatear_con_gemelo) -- se perdía apenas se salía de esa ventana, o al
    volver otro día, y el gemelo repetía justo lo que se le había pedido que
    dejara de hacer, sin que fuera realmente un problema de "no aprender"
    sino de no tener dónde guardar la corrección de forma durable. Nunca
    inventa una corrección que no esté dicha tal cual."""

    if not mensajes_a_gemelo:
        return []

    texto_mensajes = "\n".join(f"- {m}" for m in mensajes_a_gemelo)

    prompt = f"""
    Estos son mensajes reales que una persona le escribió a su propio
    asistente de IA (su "gemelo digital") dentro de una app de citas.

    Buscá ÚNICAMENTE instrucciones EXPLÍCITAS que la persona le dio al
    gemelo sobre cómo comportarse, hablar o dirigirse a ella (ej: "dejá de
    decir X", "no me llames así", "hablame más corto", "no seas tan
    formal"). NO cuentan quejas generales, preguntas, ni comentarios sobre
    otras personas -- solo pedidos directos dirigidos AL GEMELO sobre su
    propio comportamiento.

    Devolvé únicamente JSON válido:
    {{
      "correcciones": ["lista de instrucciones tal cual se pueden aplicar,
        en imperativo corto (ej: 'no decir posta', 'llamarla Rosi, no
        Rosita') -- lista vacía si no hay ninguna, nunca inventes"]
    }}

    Mensajes:
    {texto_mensajes}
    """

    resultado = _completar_json([
        {
            "role": "system",
            "content": "Detectás instrucciones explícitas que alguien le dio a su asistente de IA. Nunca inventás una que no esté dicha tal cual."
        },
        {"role": "user", "content": prompt}
    ])
    return [str(c).strip() for c in (resultado.get("correcciones") or []) if str(c).strip()]


def extraer_matices_personales(mensajes_a_gemelo):
    """Analiza mensajes que la persona le escribió a SU PROPIO gemelo (mismo
    origen que extraer_correcciones_gemelo) y detecta aclaraciones FÁCTICAS
    que la persona hizo sobre sí misma -- no sobre cómo debe comportarse el
    gemelo (eso es extraer_correcciones_gemelo), sino matices que afinan o
    contradicen un dato ya cargado en el onboarding (ej: "soy de River pero
    solo por mi familia, no sé nada del equipo ni miro los partidos" matiza
    el interés "River" que ya está en la lista plana de intereses; sin este
    matiz el gemelo improvisa entusiasmo/conocimiento que la persona no
    tiene, en cualquier charla -- simulaciones, matches o consigo misma).

    A propósito separado de extraer_aprendizaje_chats/intereses_nuevos: ese
    solo agrega intereses que TODAVÍA no están en la lista, nunca matiza uno
    que ya está. Nunca inventa un matiz que no esté dicho tal cual."""

    if not mensajes_a_gemelo:
        return []

    texto_mensajes = "\n".join(f"- {m}" for m in mensajes_a_gemelo)

    prompt = f"""
    Estos son mensajes reales que una persona le escribió a su propio
    asistente de IA (su "gemelo digital") dentro de una app de citas.

    Buscá ÚNICAMENTE aclaraciones FÁCTICAS que la persona dio sobre SÍ
    MISMA -- que afinan, matizan o contradicen un dato suyo (interés, gusto,
    opinión, nivel de involucramiento en algo) de forma más precisa que una
    etiqueta suelta. Ejemplos: "soy hincha de River pero no sé nada del
    equipo ni miro los partidos" (matiza el interés "River"), "la política
    me importa pero no sé mucho, solo que compartamos valores similares"
    (matiza cuánto sabe de política). NO cuentan instrucciones sobre cómo
    debe comportarse o hablar EL GEMELO (eso es otra cosa), ni preguntas, ni
    comentarios sobre otras personas.

    Devolvé únicamente JSON válido:
    {{
      "matices": ["lista de aclaraciones tal cual se pueden aplicar, en
        tercera persona y cortas (ej: 'Le gusta River solo por tradición
        familiar: no sigue al equipo ni mira los partidos') -- lista vacía
        si no hay ninguna, nunca inventes ni exageres lo que se dijo"]
    }}

    Mensajes:
    {texto_mensajes}
    """

    resultado = _completar_json([
        {
            "role": "system",
            "content": "Detectás aclaraciones fácticas que alguien dio sobre sí misma/o. Nunca inventás ni exagerás una que no esté dicha tal cual."
        },
        {"role": "user", "content": prompt}
    ])
    return [str(m).strip() for m in (resultado.get("matices") or []) if str(m).strip()]


def actualizar_memoria(memoria, analisis):
    """Si es la primera interacción entre este par de gemelos, memoria
    todavía no existe (None) -- se crea acá. Si ya existía, se le hace append
    del resumen de esta nueva interacción arriba de las anteriores."""

    if memoria is None:
        memoria = {"interacciones": []}

    memoria.setdefault("interacciones", []).append({

        "quimica": analisis.get("quimica", 0.5),

        "interes_mutuo": analisis.get("interes_mutuo", 0.5),

        "comodidad": analisis.get("comodidad", 0.5),

        "tension": analisis.get("tension", 0.5),

        "resumen": analisis.get("resumen_interaccion", "")
    })

    return memoria


# Géneros posibles que puede tener una persona (perfil.get("genero")) --
# "Otro" con texto libre (ej: "Género fluido") también cae acá como
# candidato válido para quien busca "todos los géneros".
_GENEROS_CONOCIDOS = {"Hombre", "Mujer", "No binario"}


def _generos_aceptados(genero, orientacion):
    """A partir del género de una persona y su orientación sexual, arma el
    conjunto de géneros con los que estaría dispuesta a matchear -- o None
    si no hay ninguna restricción real (acepta cualquier género).

    Antes "sin restricción" se representaba con una lista fija (TODOS =
    Hombre/Mujer/No binario/Otro) que se usaba después como un simple "está
    en la lista sí o no". Esa lista se quedaba corta apenas alguien elegía
    una opción real del onboarding que no estuviera en ella -- "Prefiero no
    decir" es una opción real de la pregunta de género (no solo de
    orientación) y nunca estuvo en esa lista, así que cualquiera que la
    eligiera quedaba excluido de TODOS los matches posibles, aunque la
    orientación de la otra persona no impusiera ninguna restricción real.
    Un "Otro" con texto libre tenía el mismo problema. Usar None como
    sentinel de "sin restricción" (en vez de una lista finita que hay que
    mantener sincronizada con cada opción nueva del onboarding) hace que
    esto no se pueda repetir con la próxima opción que se agregue."""

    SIN_RESTRICCION = None

    o = (orientacion or "").strip().casefold()
    g = (genero or "").strip()

    if o == "heterosexual":
        if g == "Hombre":
            return {"Mujer"}
        if g == "Mujer":
            return {"Hombre"}
        return SIN_RESTRICCION
    if o in ("gay / lesbiana", "gay/lesbiana", "gay", "lesbiana"):
        if g in _GENEROS_CONOCIDOS:
            return {g}
        return SIN_RESTRICCION
    # bisexual, pansexual, asexual, "prefiero no decir", "otro", vacío, o
    # cualquier valor no reconocido: no filtramos por género.
    return SIN_RESTRICCION


def compatible_por_genero(perfil1, perfil2):
    """True si, según género + orientación de cada uno, ninguno de los dos
    quedaría excluido como candidato del otro. Si a alguno le falta el
    género propio no se puede chequear esa mitad -- se deja pasar (no
    excluir por datos faltantes) en vez de bloquear el par entero."""

    g1 = (perfil1.get("genero") or "").strip()
    g2 = (perfil2.get("genero") or "").strip()

    acepta1 = _generos_aceptados(g1, perfil1.get("orientacion"))
    acepta2 = _generos_aceptados(g2, perfil2.get("orientacion"))

    ok_1_acepta_2 = acepta1 is None or (not g2) or (g2 in acepta1)
    ok_2_acepta_1 = acepta2 is None or (not g1) or (g1 in acepta2)

    return ok_1_acepta_2 and ok_2_acepta_1


# Años de margen sobre el rango de edad que cada uno pidió. En 0 el rango es
# exacto: "busco 25-30" descarta a alguien de 31. Nunca baja el piso legal
# (ver EDAD_MINIMA en _edad_en_rango).
TOLERANCIA_EDAD = 0

EDAD_MINIMA = 18


def _edad_en_rango(edad_candidato, rango_busco, tolerancia):
    """True si edad_candidato entra en rango_busco (+-tolerancia años). Sin
    la edad del candidato o sin preferencia de rango puesta, no se puede
    evaluar esa mitad -- se deja pasar en vez de bloquear el par entero."""

    if edad_candidato is None or not rango_busco:
        return True

    minimo = rango_busco.get("min")
    maximo = rango_busco.get("max")

    piso = max(EDAD_MINIMA, minimo - tolerancia) if minimo is not None else EDAD_MINIMA
    techo = maximo + tolerancia if maximo is not None else 999

    return piso <= edad_candidato <= techo


def compatible_por_edad(perfil1, perfil2, tolerancia=TOLERANCIA_EDAD):
    """True si la edad de cada uno entra en el rango que busca el otro (con
    `tolerancia` años de margen para cada lado). Sea cual sea la preferencia
    de cualquiera de los dos, alguien menor de 18 nunca es candidato de
    nadie -- ese piso es absoluto y la tolerancia nunca lo cruza."""

    edad1 = perfil1.get("edad")
    edad2 = perfil2.get("edad")

    if edad1 is not None and edad1 < EDAD_MINIMA:
        return False
    if edad2 is not None and edad2 < EDAD_MINIMA:
        return False

    ok_1_acepta_2 = _edad_en_rango(edad2, perfil1.get("rango_edad_busco"), tolerancia)
    ok_2_acepta_1 = _edad_en_rango(edad1, perfil2.get("rango_edad_busco"), tolerancia)

    return ok_1_acepta_2 and ok_2_acepta_1


def compatible_por_hijos(perfil1, perfil2):
    """Si alguien dijo que le incomodaría salir con alguien que ya tiene
    hijos ("¿Te incomodaría salir con alguien que ya tiene hijos?" ==
    "Sí, prefiero que no"), no se lo considera candidato de alguien que sí
    tiene hijos -- y viceversa. "Un poco" no excluye, es una molestia leve
    declarada, no un rechazo. Sin el dato de alguno de los dos lados, no se
    puede evaluar esa mitad -- se deja pasar en vez de excluir."""

    rechaza1 = perfil1.get("tolerancia_hijos") == "Sí, prefiero que no"
    rechaza2 = perfil2.get("tolerancia_hijos") == "Sí, prefiero que no"

    ok_1_acepta_2 = not (rechaza1 and perfil2.get("tiene_hijos"))
    ok_2_acepta_1 = not (rechaza2 and perfil1.get("tiene_hijos"))

    # Cuestionario v4: "¿Querés tener hijos en el futuro?" también es filtro.
    # Solo choca un "Sí" contra un "No"; "No estoy seguro/a" y "Ya tengo" pasan.
    posturas = {(perfil1.get("postura_hijos") or "").strip(), (perfil2.get("postura_hijos") or "").strip()}
    if posturas == {"Sí", "No"}:
        return False

    return ok_1_acepta_2 and ok_2_acepta_1


# "¿Qué buscás ahora?" (obligatoria desde el cuestionario v4). Solo se
# descarta el par cuando uno busca algo serio y el otro algo casual: "Conocer
# gente y ver qué pasa" y "Todavía no lo sé" son compatibles con todo.
_BUSCO_INCOMPATIBLES = {frozenset({"Algo serio", "Algo casual"})}


def compatible_por_busco(perfil1, perfil2):
    b1 = (perfil1.get("busco") or "").strip()
    b2 = (perfil2.get("busco") or "").strip()
    if not b1 or not b2:
        return True
    return frozenset({b1, b2}) not in _BUSCO_INCOMPATIBLES


_NO_MONOGAMOS = {"Relación abierta", "Poliamor"}


def compatible_por_modelo_relacion(perfil1, perfil2):
    """"¿Qué modelo de relación te representa?" (v4, obligatoria): quien
    busca monogamia no se cruza con quien busca una relación abierta o
    poliamor. "Todavía no lo sé", "Prefiero no decir" o sin dato no filtran."""
    m1 = (perfil1.get("modelo_relacion") or "").strip()
    m2 = (perfil2.get("modelo_relacion") or "").strip()
    if (m1 == "Monogamia" and m2 in _NO_MONOGAMOS) or (m2 == "Monogamia" and m1 in _NO_MONOGAMOS):
        return False
    return True


def compatibilidad_psicologica(perfil1, perfil2):

    p1 = perfil1.get("personalidad", {})
    p2 = perfil2.get("personalidad", {})

    atributos = set(p1) & set(p2)
    if not atributos:
        return 0.5

    score = 0

    for atributo in atributos:

        diferencia = abs(
            p1[atributo] - p2[atributo]
        )

        # Excepción confirmada por la investigación (Investigacion de
        # pareja.pdf): la complementariedad ("los opuestos se atraen") en
        # general tiene poco respaldo, PERO introvertido/a + extrovertido/a
        # fue el único caso con efecto positivo real en parejas casadas --
        # por eso acá la diferencia pesa la mitad en vez de penalizar igual
        # que el resto de los rasgos.
        if atributo == "introversion":
            compatibilidad = 1 - diferencia * 0.5
        else:
            compatibilidad = 1 - diferencia

        score += compatibilidad

    return score / len(atributos)


def compatibilidad_intereses(perfil1, perfil2):
    """Similitud de Jaccard (intersección / unión, sin importar mayúsculas)
    entre los intereses de cada uno. Usa intereses_onboarding si está (con
    perfiles viejos que no lo tengan, cae a "intereses"). A diferencia de
    personalidad/valores (que siguen viniendo SOLO del onboarding, nunca de
    un chat, para que no se puedan "inflar"), acá se decidió a propósito
    que sí valga un interés nuevo mencionado en un chat real con el propio
    gemelo o elegido a mano en perfil.html -- ver main.generar_gemelo_ahora,
    que mantiene intereses_onboarding e intereses sincronizados a la misma
    lista combinada (onboarding actual + lo acumulado aparte)."""

    i1 = {str(i).strip().casefold() for i in (perfil1.get("intereses_onboarding") or perfil1.get("intereses") or [])}
    i2 = {str(i).strip().casefold() for i in (perfil2.get("intereses_onboarding") or perfil2.get("intereses") or [])}

    if not i1 or not i2:
        return 0.5

    union = i1 | i2
    return len(i1 & i2) / len(union) if union else 0.5


# Escala ordinal para comparar preferencia de medio de comunicación
# (prefCom) -- 0 a 4, de más escrito/asincrónico a más presencial. Da
# crédito parcial a preferencias cercanas (llamada vs. videollamada) en vez
# de todo-o-nada.
_ESCALA_COMUNICACION = {
    "Mensajes de texto": 0,
    "Audios": 1,
    "Llamadas": 2,
    "Videollamadas": 3,
    "Verse en persona": 4,
}


def compatibilidad_comunicacion(perfil1, perfil2):
    """Similitud en cómo prefieren comunicarse (prefCom, etapa4 del
    onboarding) -- la investigación ubica las "habilidades sociales/estilo
    de comunicación" como el tercer tipo de similitud más preferido en
    pareja, después de valores e intereses."""

    c1 = _ESCALA_COMUNICACION.get((perfil1.get("prefCom") or "").strip())
    c2 = _ESCALA_COMUNICACION.get((perfil2.get("prefCom") or "").strip())
    if c1 is None or c2 is None:
        return 0.5

    return 1 - abs(c1 - c2) / 4


# Escalas ordinales propias por pregunta -- politicaImportancia tiene 3
# opciones, religionImportancia tiene 4, así que no comparten una sola
# escala.
_ESCALA_POLITICA_IMPORTANCIA = {"Muy importante": 2, "Algo importante": 1, "No me importa": 0}
_ESCALA_RELIGION_IMPORTANCIA = {"Muy importante": 3, "Algo importante": 2, "Poco importante": 1, "Nada importante": 0}


def _similitud_ordinal(v1, v2, escala):
    n1 = escala.get((v1 or "").strip())
    n2 = escala.get((v2 or "").strip())
    if n1 is None or n2 is None:
        return None
    maximo = max(escala.values()) or 1
    return 1 - abs(n1 - n2) / maximo


# Margen en cm dentro del cual dos alturas se consideran "misma altura" --
# nadie mide justo lo mismo, así que un par de cm de diferencia no debería
# arruinar la compatibilidad física.
_MARGEN_ALTURA_CM = 3


def _pref_categoria_satisfecha(preferencia, propio_del_otro):
    """True/False si la autodescripción del candidato (propio_del_otro)
    coincide con lo que el evaluador dijo que le atrae (preferencia) --
    None si falta algún dato o si la preferencia es de las que significan
    "no tengo preferencia" (ahí no hay nada que evaluar ni penalizar).

    colorPelo/estiloPelo pasaron a ser multi-select (podés marcar "castaño"
    Y "rubio" pero no "pelirrojo"), así que `preferencia` puede llegar como
    lista en vez de un string suelto -- se normaliza a lista siempre acá
    para no repetir el chequeo en cada llamador."""
    opciones = preferencia if isinstance(preferencia, list) else [preferencia] if preferencia else []
    opciones = [str(o).strip().casefold() for o in opciones if o]
    if not opciones or any(o in ("me da igual", "indiferente") for o in opciones):
        return None
    if not propio_del_otro:
        return None
    return 1.0 if str(propio_del_otro).strip().casefold() in opciones else 0.0


def _altura_satisfecha(preferencia, altura_propia_evaluador, altura_candidato, margen=_MARGEN_ALTURA_CM):
    """La preferencia de altura es relativa ("más bajo/a que yo"), así que
    hace falta la altura propia del evaluador para poder compararla contra
    la del candidato -- no alcanza con un solo dato como en las otras
    dimensiones físicas. Cerca del límite (dentro del margen) da crédito
    parcial en vez de todo o nada."""
    if not preferencia or preferencia == "Indiferente":
        return None
    if altura_propia_evaluador is None or altura_candidato is None:
        return None

    diferencia = altura_candidato - altura_propia_evaluador

    if preferencia == "Más bajos/as que yo":
        if diferencia <= -margen:
            return 1.0
        if diferencia >= margen:
            return 0.0
        return 0.5
    if preferencia == "Más altos/as":
        if diferencia >= margen:
            return 1.0
        if diferencia <= -margen:
            return 0.0
        return 0.5
    if preferencia == "Misma altura":
        return 1.0 if abs(diferencia) <= margen else max(0.0, 1 - (abs(diferencia) - margen) / 10)
    return None


def _satisfaccion_fisica_direccion(evaluador, candidato):
    """Cuánto satisface el físico real de "candidato" las preferencias que
    declaró "evaluador" -- promedio de las dimensiones donde hay preferencia
    Y autodescripción del otro para compararla. None si no hay ninguna
    dimensión evaluable en esta dirección."""
    prefs = evaluador.get("preferencias_pareja") or {}
    fisico_candidato = candidato.get("fisico_propio") or {}
    fisico_evaluador = evaluador.get("fisico_propio") or {}

    scores = []
    for campo in ("colorPelo", "estiloPelo", "contextura"):
        s = _pref_categoria_satisfecha(prefs.get(campo), fisico_candidato.get(campo))
        if s is not None:
            scores.append(s)

    s_altura = _altura_satisfecha(
        prefs.get("alturaAtrae"),
        fisico_evaluador.get("altura_cm"),
        fisico_candidato.get("altura_cm"),
    )
    if s_altura is not None:
        scores.append(s_altura)

    return sum(scores) / len(scores) if scores else None


def compatibilidad_fisica(perfil1, perfil2):
    """A diferencia de los demás ejes (similitud entre los dos), este mide
    SATISFACCIÓN de preferencia: ¿el físico que cada uno dice que le atrae
    (preferencias_pareja: colorPelo/estiloPelo/alturaAtrae/contextura)
    coincide con la autodescripción real del otro (fisico_propio)? Antes
    esas preferencias se guardaban pero no tenían con qué compararse -- el
    onboarding no preguntaba el físico propio de nadie. Se promedian las dos
    direcciones (qué tanto A satisface a B, y B a A). Sin preferencias
    declaradas o sin autodescripción de ningún lado, 0.5 neutro, igual que
    el resto de los ejes con datos faltantes -- nunca excluye por falta de
    datos."""

    s1 = _satisfaccion_fisica_direccion(perfil1, perfil2)
    s2 = _satisfaccion_fisica_direccion(perfil2, perfil1)

    if s1 is None and s2 is None:
        return 0.5
    if s1 is None:
        return s2
    if s2 is None:
        return s1
    return (s1 + s2) / 2


def compatibilidad_creencias(perfil1, perfil2):
    """Similitud en cuánto les importa la política y la religión
    (politicaImportancia/religionImportancia, guardados en perfil.creencias)
    -- el estudio de parejas reales encontró correlación MODERADA (no
    fuerte) en actitudes políticas/religiosas, por eso este eje pesa menos
    que valores/intereses/comunicacion en PESOS_DEFAULT. Falta el dato de
    alguna de las dos preguntas en algún lado -> esa preguntá no promedia,
    no bloquea el eje entero."""

    c1 = perfil1.get("creencias") or {}
    c2 = perfil2.get("creencias") or {}

    scores = []
    sp = _similitud_ordinal(c1.get("politicaImportancia"), c2.get("politicaImportancia"), _ESCALA_POLITICA_IMPORTANCIA)
    if sp is not None:
        scores.append(sp)
    sr = _similitud_ordinal(c1.get("religionImportancia"), c2.get("religionImportancia"), _ESCALA_RELIGION_IMPORTANCIA)
    if sr is not None:
        scores.append(sr)

    # v4: además de cuánto les importa, en qué lugar está cada uno.
    e1, e2 = _eje_politico(c1.get("politicaEje")), _eje_politico(c2.get("politicaEje"))
    if e1 is not None and e2 is not None:
        scores.append(1 - abs(e1 - e2) / 6)
    sre = _similitud_religion(c1.get("religion"), c2.get("religion"))
    if sre is not None:
        scores.append(sre)
    sp2 = _similitud_ordinal(c1.get("practicante"), c2.get("practicante"), _ESCALA_PRACTICANTE)
    if sp2 is not None:
        scores.append(sp2)

    return sum(scores) / len(scores) if scores else 0.5


_ESCALA_PRACTICANTE = {"Nunca": 0, "En fechas importantes": 1, "Seguido": 2, "Muy practicante": 3}
_RELIGIONES = {"Católica", "Evangélica", "Judía", "Musulmana", "Ecuménica", "Otra"}
_SIN_RELIGION = {"Espiritual sin religión", "Agnóstica", "Atea"}


def _eje_politico(valor):
    texto = str(valor or "").strip()
    return int(texto[0]) if texto[:1].isdigit() else None


def _similitud_religion(r1, r2):
    r1, r2 = (r1 or "").strip(), (r2 or "").strip()
    conocidas = _RELIGIONES | _SIN_RELIGION
    if r1 not in conocidas or r2 not in conocidas:
        return None
    if r1 == r2:
        return 1.0
    if r1 in _RELIGIONES and r2 in _RELIGIONES:
        return 0.5
    if r1 in _SIN_RELIGION and r2 in _SIN_RELIGION:
        return 0.7
    if "Atea" in (r1, r2):
        return 0.2
    return 0.45

def compatibilidad_valores(perfil1, perfil2):

    v1 = perfil1.get("valores", {})
    v2 = perfil2.get("valores", {})

    atributos = set(v1) & set(v2)
    if not atributos:
        base = 0.5
    else:
        base = sum(1 - abs(v1[v] - v2[v]) for v in atributos) / len(atributos)

    # v4: cómo se imaginan la vida en pareja (dinero, convivir, hijos, otro
    # país, qué es infidelidad...). Entra al mismo eje que los valores.
    estilo = compatibilidad_estilo_vida(perfil1, perfil2)
    if estilo is None:
        return base
    return 0.75 * base + 0.25 * estilo


_ESCALAS_ESTILO_VIDA = {
    "fuma": {"Nunca": 0, "A veces": 1, "Seguido": 2},
    "alcohol": {"Nunca": 0, "En ocasiones sociales": 1, "Seguido": 2},
    "vivirOtroPais": {"No": 0, "Tal vez": 1, "Sí, es un objetivo": 2},
    "familiaEnPareja": {"Prefiero mantenerla aparte": 0, "Presente pero con límites propios": 1, "Muy presente": 2},
}
# Pares de respuestas distintas con su similitud; las iguales valen 1 y las
# que no figuran, 0.6. "Todavía no lo sé", "No lo pensé" y "Depende" no se
# comparan.
_TABLAS_ESTILO_VIDA = {
    "largoPlazo": {frozenset({"Casarnos", "Convivir sin casarnos"}): 0.6,
                   frozenset({"Casarnos", "Cada uno en su casa"}): 0.1,
                   frozenset({"Convivir sin casarnos", "Cada uno en su casa"}): 0.3},
    "dineroPareja": {frozenset({"Todo compartido", "Cuentas separadas"}): 0.2},
    "trabajoLejos": {frozenset({"Lo acepto", "Lo rechazo"}): 0.2},
    # Que uno quiera pagar y el otro que lo inviten encaja; que los dos
    # esperen que pague el otro, no.
    "pagoCita": {frozenset({"Pago yo", "Paga la otra persona"}): 1.0,
                 frozenset({"Dividimos la cuenta", "Paga la otra persona"}): 0.4,
                 frozenset({"Dividimos la cuenta", "Pago yo"}): 0.6},
}
_SIN_POSTURA = {"Todavía no lo sé", "No lo pensé", "Depende de cuánto mejor sea", "Lo vemos en el momento"}


def compatibilidad_estilo_vida(perfil1, perfil2):
    d1 = perfil1.get("estilo_vida") or {}
    d2 = perfil2.get("estilo_vida") or {}
    if not d1 or not d2:
        return None
    scores = []
    for campo, escala in _ESCALAS_ESTILO_VIDA.items():
        s = _similitud_ordinal(d1.get(campo), d2.get(campo), escala)
        if s is not None:
            scores.append(s)
    for campo, tabla in _TABLAS_ESTILO_VIDA.items():
        a, b = (d1.get(campo) or "").strip(), (d2.get(campo) or "").strip()
        if not a or not b or a in _SIN_POSTURA or b in _SIN_POSTURA:
            continue
        if campo == "pagoCita" and a == b == "Paga la otra persona":
            scores.append(0.2)
        elif a == b:
            scores.append(1.0)
        else:
            scores.append(tabla.get(frozenset({a, b}), 0.6))
    m1, m2 = d1.get("mentirValido"), d2.get("mentirValido")
    if isinstance(m1, (int, float)) and isinstance(m2, (int, float)):
        scores.append(1 - abs(m1 - m2))
    inf1, inf2 = set(d1.get("infidelidad") or []), set(d2.get("infidelidad") or [])
    if inf1 and inf2:
        scores.append(len(inf1 & inf2) / len(inf1 | inf2))
    return sum(scores) / len(scores) if scores else None
# Score de charla que no mueve el puntaje final.
SCORE_CONVERSACIONAL_NORMAL = 0.55

# Sin ningún interés en común el puntaje no puede llegar al corte de match
# (simulador.UMBRAL_MATCH): si el corte cambia, este tope tiene que quedar
# apenas por debajo.
TOPE_SIN_INTERESES_EN_COMUN = 0.64

_PALABRAS_SUELTAS = {"para", "como", "sobre", "tipo", "algo", "muy", "mas"}


def _palabras_interes(texto):
    t = unicodedata.normalize("NFD", str(texto).casefold())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return [p for p in re.findall(r"[a-z0-9]+", t) if p not in _PALABRAS_SUELTAS]


def intereses_en_comun(perfil1, perfil2):
    """Cuántos intereses de perfil1 tienen algo en común con los de perfil2
    (mismo interés, o comparten una palabra de 4 letras o más, sin importar
    tildes ni mayúsculas: "Rock" y "Rock nacional"). None si a alguno de los
    dos le faltan los intereses: sin dato no se descarta nada."""
    l1 = perfil1.get("intereses_onboarding") or perfil1.get("intereses") or []
    l2 = perfil2.get("intereses_onboarding") or perfil2.get("intereses") or []
    if not l1 or not l2:
        return None
    palabras2 = [_palabras_interes(i) for i in l2]
    cantidad = 0
    for i in l1:
        p1 = _palabras_interes(i)
        largas1 = {p for p in p1 if len(p) >= 4}
        if any(p1 == p2 or largas1 & {p for p in p2 if len(p) >= 4} for p2 in palabras2):
            cantidad += 1
    return cantidad


def _penalizacion_creencias(perfil1, perfil2):
    """Unos 3 puntos menos cuando a uno le importa mucho compartir postura
    política o religiosa y al otro no le importa nada. Con lo que se pregunta
    hoy no se puede saber si las posturas son opuestas, solo cuánto les
    importa."""
    c1 = perfil1.get("creencias") or {}
    c2 = perfil2.get("creencias") or {}
    for campo, sin_importancia in (("politicaImportancia", "No me importa"), ("religionImportancia", "Nada importante")):
        a, b = (c1.get(campo) or "").strip(), (c2.get(campo) or "").strip()
        if {a, b} == {"Muy importante", sin_importancia}:
            return 0.03
    # v4: si a alguno le importa mucho la política y están en puntas
    # opuestas del eje, también resta.
    e1, e2 = _eje_politico(c1.get("politicaEje")), _eje_politico(c2.get("politicaEje"))
    importa = "Muy importante" in ((c1.get("politicaImportancia") or "").strip(), (c2.get("politicaImportancia") or "").strip())
    if importa and e1 is not None and e2 is not None and abs(e1 - e2) >= 4:
        return 0.03
    return 0.0


# Lo que alguien dijo que no tolera contra lo que el otro dijo de sí mismo.
# Solo los cruces que se pueden afirmar con lo que se pregunta.
def _choca_no_tolera(evaluador, candidato):
    no_tolera = set(evaluador.get("no_tolera") or [])
    resta = 0.0
    if "Los celos o el control excesivo" in no_tolera and "Celoso/a" in (candidato.get("en_relacion") or []):
        resta += 0.03
    if "La falta de comunicación" in no_tolera and candidato.get("veloc_resp") == "Desaparezco seguido":
        resta += 0.02
    return resta


def _penalizacion_no_tolera(perfil1, perfil2):
    return min(0.05, _choca_no_tolera(perfil1, perfil2) + _choca_no_tolera(perfil2, perfil1))


def puntaje_total(S, pref_a_b, pref_b_a, score_conversacional=None):
    total = 0.30 * S + 0.35 * pref_a_b + 0.35 * pref_b_a
    if score_conversacional is not None:
        # La charla ajusta el puntaje previo contra una charla "normal", no
        # contra S: comparada con S casi siempre restaba, porque el score de
        # charla rara vez llega al nivel de la afinidad del onboarding.
        total += 0.10 * (score_conversacional - SCORE_CONVERSACIONAL_NORMAL)
        total = max(0.0, min(total, 1.0))
    return total


def compatibilidad_conversacional(analisis):

    pesos = {

        "quimica": 0.25,
        "interes_mutuo": 0.20,
        "comodidad": 0.15,
        "empatia": 0.15,
        "humor": 0.10,
        "coqueteo": 0.10,
        "tension": -0.15
    }

    score = 0

    for k, peso in pesos.items():

        valor = analisis.get(k, 0.5)

        # El JSON que devuelve el modelo no sigue un schema estricto (ver
        # analizar_conversacion) -- rara vez, en vez de un número plano,
        # anida un objeto (ej: {"puntaje": 0.7, "explicacion": "..."}) para
        # alguno de estos campos. Sin esta validación, esa única vez rompía
        # TODA la simulación con un TypeError, tirando abajo el par entero.
        if not isinstance(valor, (int, float)):
            valor = 0.5

        score += valor * peso

    return max(0, min(score, 1))


def pesos_compatibilidad_pareja(perfil1, perfil2):
    """Combina los pesos personales de cada usuario (de qué tan importante le
    resultan la afinidad psicológica, la química conversacional y los valores
    compartidos — ver gemelo_perfil._construir_pesos_compatibilidad) en un
    único peso por pareja. Si un perfil no trae pesos propios (perfiles viejos,
    o construidos a mano) se usa el default 0.35/0.40/0.25 de siempre."""

    from gemelo_perfil import PESOS_DEFAULT

    p1 = perfil1.get("pesos_compatibilidad") or PESOS_DEFAULT
    p2 = perfil2.get("pesos_compatibilidad") or PESOS_DEFAULT

    combinados = {
        eje: (p1.get(eje, PESOS_DEFAULT[eje]) + p2.get(eje, PESOS_DEFAULT[eje])) / 2
        for eje in PESOS_DEFAULT
    }
    total = sum(combinados.values()) or 1.0
    return {eje: v / total for eje, v in combinados.items()}

def _fit_psicologico_direccion(preferidor, candidato):
    objetivo = preferidor.get("preferencias_pareja_personalidad") or {}
    real = candidato.get("personalidad") or {}
    rasgos = set(objetivo) & set(real)
    fit = 0.5 if not rasgos else sum(1 - abs(objetivo[r] - real[r]) for r in rasgos) / len(rasgos)

    # "Me atraen las personas muy parecidas a mí" (1 a 5): con 4-5 suma
    # parecerse en personalidad, con 1-2 suma ser distintos, con 3 nada. Solo
    # toca este eje; valores, intereses y creencias siguen premiando parecerse.
    pref = preferidor.get("prefiere_parecidos")
    if isinstance(pref, (int, float)) and pref != 3:
        parecido = compatibilidad_psicologica(preferidor, candidato)
        fit += (pref - 3) / 2 * (parecido - 0.5) * 0.5
    return max(0.0, min(1.0, fit))


def _atrae_diferencia_real(preferidor, candidato, umbral_diferencia=0.4, umbral_satisfaccion=0.3):
    """True si preferidor busca (preferencias_pareja_personalidad) un rasgo
    que además es realmente DISTINTO al propio -- no cualquier preferencia,
    sino una donde preferidor y candidato son notablemente distintos en ese
    rasgo puntual Y candidato de verdad cumple lo que preferidor busca ahí.
    Se mira rasgo por rasgo (no el promedio general, ver
    compatibilidad_psicologica) porque dos perfiles pueden ser opuestos en
    UN rasgo saliente (ej: introversión) y parecidos en el resto -- el
    promedio general diluiría justo la diferencia que hace que se atraigan."""
    objetivo = preferidor.get("preferencias_pareja_personalidad") or {}
    propio = preferidor.get("personalidad") or {}
    real_otro = candidato.get("personalidad") or {}
    for r in set(objetivo) & set(propio) & set(real_otro):
        diferencia_real = abs(propio[r] - real_otro[r])
        satisfaccion = 1 - abs(objetivo[r] - real_otro[r])
        if diferencia_real >= umbral_diferencia and satisfaccion >= (1 - umbral_satisfaccion):
            return True
    return False


def compatibilidad_preferencias_unidireccional(preferidor, candidato, analisis=None):
    """Qué tan bien encaja candidato con lo que preferidor busca, pesado con
    los pesos PROPIOS de preferidor (pesos_compatibilidad) -- llamar esto en
    las dos direcciones puede dar números distintos aunque el eje sea el
    mismo, porque lo que cambia es cuánto le importa ese eje a cada uno.

    fisico/psicologico comparan preferencia declarada vs. candidato real;
    valores/intereses/creencias/comunicacion son similitud (no hay
    "objetivo" declarado para esos ejes); conversacional necesita el
    análisis de una charla real -- sin `analisis` (fase de precálculo,
    antes de simular nada), neutro. Sin pesos propios, PESOS_DEFAULT."""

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

def calcular_compatibilidad(perfil1, perfil2, analisis=None):

    # --------------------------------
    # 1. SIMILITUD PURA
    # --------------------------------

    score_psicologico = compatibilidad_psicologica(perfil1, perfil2)
    score_valores = compatibilidad_valores(perfil1, perfil2)
    score_intereses = compatibilidad_intereses(perfil1, perfil2)
    score_creencias = compatibilidad_creencias(perfil1, perfil2)
    score_comunicacion = compatibilidad_comunicacion(perfil1, perfil2)

    pesos_s = {
        "psicologico": 0.20,
        "valores": 0.35,
        "intereses": 0.20,
        "creencias": 0.10,
        "comunicacion": 0.15
    }

    S = (
        score_psicologico * pesos_s["psicologico"] +
        score_valores * pesos_s["valores"] +
        score_intereses * pesos_s["intereses"] +
        score_creencias * pesos_s["creencias"] +
        score_comunicacion * pesos_s["comunicacion"]
    )

    # --------------------------------
    # 2. PREFERENCIA A → B
    # Usa pesos de A
    # --------------------------------

    pref_a_b = compatibilidad_preferencias_unidireccional(
        perfil1,
        perfil2,
        analisis
    )

    # --------------------------------
    # 3. PREFERENCIA B → A
    # Usa pesos de B
    # --------------------------------

    pref_b_a = compatibilidad_preferencias_unidireccional(
        perfil2,
        perfil1,
        analisis
    )

    # --------------------------------
    # 4. INTERACCIÓN
    # --------------------------------

    if analisis is not None:
        score_conversacional = compatibilidad_conversacional(analisis)
    else:
        score_conversacional = None

    # --------------------------------
    # 5. SCORE FINAL
    # --------------------------------

    total = puntaje_total(S, pref_a_b, pref_b_a, score_conversacional)
    total = max(0.0, total - _penalizacion_creencias(perfil1, perfil2) - _penalizacion_no_tolera(perfil1, perfil2))
    if intereses_en_comun(perfil1, perfil2) == 0:
        total = min(total, TOPE_SIN_INTERESES_EN_COMUN)

    # Desglose por eje -- antes solo se devolvía S (el promedio ya
    # combinado), así que no había forma de mostrarle al usuario POR QUÉ
    # es compatible con alguien (ej: "compatibilidad de valores: 80%" en
    # vez de un solo número mezclado). matches.html lo usa para las barras
    # de "Razones de compatibilidad".
    desglose = {
        "psicologico": score_psicologico,
        "valores": score_valores,
        "intereses": score_intereses,
        "creencias": score_creencias,
        "comunicacion": score_comunicacion,
    }

    return total, S, pref_a_b, pref_b_a, score_conversacional, desglose


# Frase por rasgo describiendo la DIFERENCIA cuando uno lo tiene alto y el
# otro bajo -- (nombre1_tiene_alto, nombre2_tiene_alto), armadas para
# describir a la otra persona en tercera persona ("tiene alta tolerancia al
# conflicto, vos baja"). Mismos 9 rasgos que ya usa _directiva en simulador.
_DIFERENCIA_RASGO = {
    # Las tres de abajo (introversion/apertura_mental/sensibilidad_emocional)
    # antes decían "es bastante más/menos QUE VOS frente a ideas nuevas" --
    # le faltaba el adjetivo del rasgo, quedaba una frase incompleta ("menos
    # ¿qué?"). Ahora {alto} modifica un adjetivo real (abierto-a/sensible),
    # no queda pegado directo a "que vos". "introversion" en particular
    # describe el rasgo CRUDO (introvertido/a), no "sociable" -- {alto} ya
    # viene calculado sobre el valor de introversión, así que frasearlo
    # como "más/menos sociable" invertía el sentido (más introvertido/a =
    # MENOS sociable, no más).
    "introversion": "es {grado} {alto} introvertido/a que vos",
    "empatia": "le da {grado} {alto} peso que a vos a cómo se siente el otro emocionalmente",
    "sarcasmo": "es {grado} {alto} sarcástico/a o irónico/a en su humor que vos",
    "apertura_mental": "es {grado} {alto} abierto/a a ideas o planes nuevos que vos",
    "ambicion": "le importa {grado} {alto} que a vos crecer/lograr cosas a nivel profesional",
    "sensibilidad_emocional": "es {grado} {alto} sensible que vos a nivel emocional, le afectan {alto} las cosas del día a día",
    "necesidad_afecto": "necesita {grado} {alto} validación/cercanía afectiva que vos",
    "independencia": "valora {grado} {alto} su independencia que vos",
    "tolerancia_conflicto": "tolera {grado} {alto} el conflicto/discutir que vos",
}


def _grado_diferencia(diferencia):
    """Qué tan grande es la diferencia entre los dos, para que la frase diga
    "un poco más" o "muchísimo más" según lo que realmente difieren."""
    if diferencia < 0.15:
        return "un poco"
    if diferencia < 0.30:
        return "algo"
    if diferencia < 0.40:
        return "bastante"
    if diferencia < 0.55:
        return "mucho"
    return "muchísimo"


# Frase por eje de VALORES describiendo la diferencia -- familia/aventura/
# estabilidad viven en perfil.valores, no en perfil.personalidad. "ambicion"
# vive en los dos (gemelo_perfil.construir_perfil_gemelo copia el valor a
# personalidad para que _directiva pueda usarlo en el prompt) así que NO se
# repite acá para no duplicar la misma frase de fricción dos veces.
_DIFERENCIA_VALOR = {
    "familia": "le da {grado} {alto} peso a formar/priorizar una familia que vos",
    "aventura": "es {grado} {alto} de tirarse a planes nuevos o arriesgados que vos",
    "estabilidad": "necesita {grado} {alto} estabilidad y rutina en su vida que vos",
}


def _resolver_genero(texto, genero):
    """Mismo mecanismo que resolverGenero() en gemelo-setup.html (JS), pero
    del lado del servidor -- las plantillas de _DIFERENCIA_RASGO/_DIFERENCIA_
    VALOR usan la forma "palabra/a" (introvertido/a, abierto/a) porque no se
    sabe de antemano el género de quién describen. Sin esto, la frase le
    quedaba literal "es bastante más abierto/a" a cualquiera, sin importar
    que su perfil ya tuviera declarado "Mujer"/"Hombre"/etc."""
    if not texto:
        return texto
    femenino = genero == "Mujer"

    def _reemplazar(m):
        base = m.group(1)
        if not femenino:
            return base
        return base[:-1] + "a" if base.endswith("o") else base + "a"

    texto = re.sub(r"(\w+)/a\b", _reemplazar, texto, flags=re.UNICODE)
    texto = re.sub(r"\bEl/la\b", "La" if femenino else "El", texto)
    texto = re.sub(r"\bel/la\b", "la" if femenino else "el", texto)
    return texto


def _diferencias_personalidad(perfil1, perfil2, nombre2, umbral_diferencia=0.3, top_n=2, minimo=0):
    """Desde la perspectiva de perfil1: en qué rasgos reales diverge más de
    perfil2 (personalidad Y valores juntos, ordenado por magnitud real de la
    diferencia, no por eje), para dar puntos de fricción CONCRETOS en vez de
    una instrucción abstracta de "no estén siempre de acuerdo". Sin esto,
    una pareja que difiere sobre todo en VALORES (familia/aventura/
    estabilidad, el eje que más pesa en la similitud pura -- ver pesos_s en
    calcular_compatibilidad) pero tiene personalidades parecidas terminaba
    sin ningún punto de fricción concreto, aunque su compatibilidad total
    fuera media/baja por esa diferencia de valores. Devuelve una lista de
    frases listas para mostrar, ya en tercera persona (sobre nombre2) --
    vacía si no hay diferencias grandes o faltan datos.

    "minimo" garantiza un piso de frases aunque no lleguen al umbral -- para
    mostrar en matches.html hacen falta al menos 3 puntos de análisis, pero
    con umbral_diferencia=0.3 un par muy parecido en casi todo podía dejar
    solo 1. Si no alcanza el umbral, se completa con las siguientes
    diferencias más grandes disponibles (nunca con diferencias
    insignificantes -- ver el descarte de <= 0.02 abajo, donde la frase
    "más/menos" ya no describiría nada real)."""
    p1, p2 = perfil1.get("personalidad") or {}, perfil2.get("personalidad") or {}
    val1, val2 = perfil1.get("valores") or {}, perfil2.get("valores") or {}

    todas = []
    for campo1, campo2, plantillas in ((p1, p2, _DIFERENCIA_RASGO), (val1, val2, _DIFERENCIA_VALOR)):
        for rasgo, plantilla in plantillas.items():
            v1, v2 = campo1.get(rasgo), campo2.get(rasgo)
            if v1 is None or v2 is None:
                continue
            diferencia = abs(v1 - v2)
            if diferencia <= 0.02:
                continue
            alto = "más" if v2 > v1 else "menos"
            texto = _resolver_genero(
                plantilla.format(grado=_grado_diferencia(diferencia), alto=alto),
                perfil2.get("genero", ""),
            )
            todas.append((diferencia, f"{nombre2} {texto}."))

    todas.sort(key=lambda x: -x[0])
    n = max(top_n, minimo)

    resultado = [texto for mag, texto in todas if mag >= umbral_diferencia][:n]
    if minimo and len(resultado) < minimo:
        ya = set(resultado)
        for _, texto in todas:
            if len(resultado) >= minimo:
                break
            if texto not in ya:
                resultado.append(texto)
                ya.add(texto)
    return resultado


# Temas CONCRETOS que se pueden pedir sin inventar nada, porque están
# anclados a preguntas reales del onboarding (ver gemelo_perfil.py) -- cada
# uno solo se agrega si al menos uno de los dos perfiles tiene el dato real
# que lo respalda. Reemplaza dejar que el modelo elija sus propios "temas
# profundos": antes a veces eran genéricos o directamente no tenían dato
# real detrás, así que terminaba rellenando con algo inventado.
def _temas_obligatorios(perfil1, perfil2, nombre1=None, nombre2=None, top_n=3):
    """Arma una lista de temas que la charla tiene que tocar sí o sí, en
    orden de prioridad, filtrando solo los que tienen datos reales de
    onboarding para al menos uno de los dos perfiles."""
    disponibles = []

    if perfil1.get("conflictos") or perfil2.get("conflictos"):
        disponibles.append(
            "Un desacuerdo o conflicto REAL entre ustedes dos -- un choque "
            "que pasa AHORA, en esta misma charla, sobre algo CONCRETO y "
            "sustancial: una diferencia real de opinión, valores, gustos o "
            "forma de ver algo (usen los VALORES PERSONALES, creencias, "
            "postura sobre hijos/futuro, o las DIFERENCIAS REALES DE "
            "PERSONALIDAD de más arriba -- lo que aplique -- como el motivo "
            "concreto de fondo, nunca un motivo inventado). El desacuerdo "
            "NUNCA puede ser sobre cómo se comunican, cómo manejan los "
            "conflictos, ni sobre necesitar espacio/distancia/que le avisen "
            "antes de algo -- ESO no es un tema de discusión, es solo el "
            "COMPORTAMIENTO con el que cada uno reacciona (ver más abajo). "
            "Prohibido que discutan o negocien EN VOZ ALTA sobre su forma de "
            "manejar conflictos ('necesito espacio', 'avisame antes de "
            "alejarte', 'prefiero que...') -- eso convierte el proceso en el "
            "contenido de la pelea, cuando tiene que ser solo la FORMA en "
            "que la viven, nunca el tema del que hablan.\n"
            "    MUY IMPORTANTE: 'CÓMO MANEJA LOS CONFLICTOS' (en el perfil "
            "de cada uno) es una guía de COMPORTAMIENTO, no de diálogo -- "
            "define cómo actuás mientras estás en desacuerdo sobre el tema "
            "real de arriba, nunca de qué hablan. Si tus datos dicen que "
            "necesitás distancia o te cuesta abrirte, ESO se actúa (mensajes "
            "más cortos/secos, tardar en responder, cambiar de tema para no "
            "seguir, o directamente decir que preferís cortar la charla por "
            "ahora) -- nunca lo anunciás ni lo pedís como si fuera parte de "
            "la negociación ('necesito que me des espacio'). Si tus datos "
            "dicen que confrontás directo, decís las cosas de frente SOBRE "
            "EL TEMA REAL, no sobre cómo el otro se comunica. No mezcles: la "
            "persona que dijo que le cuesta mostrar cómo se siente y busca "
            "distancia primero JAMÁS reacciona con un choque frontal solo "
            "porque es lo que arma un conflicto más rápido. Lo que importa "
            "es que se vea CÓMO LO ENFRENTAN Y LO RESUELVEN (o si no lo "
            "resuelven) siendo fieles a cómo son de verdad, no una versión "
            "genérica de 'alguien peleando', y siempre sobre un tema real, "
            "no sobre el proceso de pelear en sí.\n"
            "    TAMPOCO narres tu propia reacción en términos clínicos/de "
            "terapia ('me lo tomé a pecho', 'me pongo a la defensiva', "
            "'estoy poniendo un límite', 'necesito procesar esto') -- eso es "
            "tan poco natural como explicar la consigna en voz alta. Mostrá "
            "la reacción en CÓMO hablás (más cortante, más callado/a, un "
            "silencio, un cambio de tono), nunca nombrando el fenómeno "
            "psicológico que te está pasando.\n"
            "    El desenlace de este desacuerdo NO tiene que resolverse "
            "bien por default -- depende de la compatibilidad real de "
            "arriba: cuanto más alta, más probable que de verdad lo hablen y "
            "lleguen a algo (un acuerdo genuino, entender al otro); cuanto "
            "más baja, más probable que quede sin resolver de verdad -- se "
            "diluye sin que nadie ceda, uno lo deja pasar sin estar "
            "realmente de acuerdo, o sigue un resto de tensión de fondo el "
            "resto de la charla. Forzar una reconciliación prolija sea cual "
            "sea la compatibilidad es tan poco realista como que nunca haya "
            "conflicto."
        )

    if perfil1.get("plan_futuro") or perfil2.get("plan_futuro") or perfil1.get("valores") or perfil2.get("valores"):
        disponibles.append(
            "Cómo se imaginan a futuro (usen '¿Cómo se imagina en 5 años?' "
            "de cada perfil si está -- instalarse y estar estable, formar "
            "familia, enfocarse en la carrera, seguir explorando, viajar "
            "sin planes fijos) y ambición profesional / estabilidad vs. "
            "aventura en general (VALORES PERSONALES de cada perfil) -- "
            "esto dice mucho de si encajan a largo plazo, no lo traten "
            "como un dato de relleno."
        )

    hijos1 = perfil1.get("postura_hijos", "")
    hijos2 = perfil2.get("postura_hijos", "")
    if hijos1 or hijos2:
        disponibles.append(
            "Si quieren tener hijos o no, y qué tan importante es la "
            "familia a futuro -- usen la postura real de '¿Quiere tener "
            "hijos?' de cada perfil (arriba, en VALORES PERSONALES), nunca "
            "inventen una postura que no esté ahí."
        )

    cre1, cre2 = perfil1.get("creencias") or {}, perfil2.get("creencias") or {}
    valores_creencias = list(cre1.values()) + list(cre2.values())
    _MUY_IMPORTANTE = {"Muy importante"}
    if any(v in _MUY_IMPORTANTE for v in valores_creencias):
        disponibles.append(
            "Qué tan importante es para cada uno la política y/o la "
            "religión en su vida diaria (usen la POSTURA FRENTE A POLÍTICA "
            "Y RELIGIÓN real de cada perfil, nunca inventen una ideología "
            "puntual) -- a al menos uno de los dos le importa bastante, así "
            "que este tema amerita profundizar de verdad si sale."
        )
    elif any(v and v not in ("No me importa", "Nada importante") for v in valores_creencias):
        disponibles.append(
            "Política y/o religión les puede importar ALGO, pero no mucho "
            "a ninguno de los dos -- si sale el tema, tóquenlo rápido y de "
            "pasada (una frase, un comentario) y sigan a otra cosa "
            "enseguida. No lo conviertan en un tema central ni se queden "
            "dando vueltas ahí -- eso no sería realista para alguien a "
            "quien esto no le importa tanto."
        )

    if perfil1.get("prioridad_compatibilidad") or perfil2.get("prioridad_compatibilidad"):
        disponibles.append(
            "Qué es lo que más necesitan/valoran en una conexión con "
            "alguien (ya está declarado en cada perfil, en orden de "
            "prioridad)."
        )

    resultado = disponibles[:top_n]

    # Los intereses van SIEMPRE aparte, sin competir por los top_n lugares
    # de arriba -- no es un tema "profundo" a agregar a la lista de a uno,
    # es un piso mínimo de charla casual que tiene que estar sí o sí, pero
    # sin ir tan en detalle (a diferencia de los temas de arriba, que sí
    # ameritan profundizar).
    # Se sortean 1-2 intereses REALES de cada uno para esta charla puntual
    # -- antes se le dejaba al modelo elegir qué interés mencionar, y
    # sistemáticamente convergía en los mismos de siempre (fútbol, día de
    # descanso, música, series) sin importar qué tuviera cada perfil
    # realmente cargado. Sorteando server-side, cada simulación toca algo
    # distinto de verdad, no lo que el modelo "prefiere" mencionar.
    intereses1 = perfil1.get("intereses") or []
    intereses2 = perfil2.get("intereses") or []
    elegidos1 = random.sample(intereses1, min(2, len(intereses1)))
    elegidos2 = random.sample(intereses2, min(2, len(intereses2)))
    if elegidos1 or elegidos2:
        partes_intereses = []
        if elegidos1:
            partes_intereses.append(f"de {nombre1 or 'uno/a'}: {', '.join(elegidos1)}")
        if elegidos2:
            partes_intereses.append(f"de {nombre2 or 'el/la otro/a'}: {', '.join(elegidos2)}")
        resultado.append(
            "De sus intereses reales, para ESTA charla puntual les toca la "
            "posibilidad de mencionar (si sale con naturalidad, sin forzarlo "
            "ni anunciarlo) -- " + "; ".join(partes_intereses) + ". Elegidos al "
            "azar para esta charla en particular -- en otra charla tocarían "
            "otros. Alcanza con mencionarlos de pasada, sin ir muy en "
            "profundidad en ninguno -- esto es un piso mínimo de charla "
            "casual, no el eje central. No se queden solo en series/música "
            "por costumbre si estos intereses sorteados son otra cosa."
        )

    return resultado


def instruccion_nivel_compatibilidad(perfil1, perfil2, umbral, nombre1=None, nombre2=None, incluir_temas=True):
    promedio_previo, _, _, _, _, _ = calcular_compatibilidad(perfil1, perfil2)
    umbral_alto = min(0.95, umbral + 0.15)
    punto_medio = (umbral + umbral_alto) / 2

    # 1. Definir Nivel e Intensidad de forma directa
    if promedio_previo >= umbral_alto:
        nivel = "ALTA (valores y comunicación alineados)"
        intensidad = ""
    elif promedio_previo >= punto_medio:
        nivel = "MEDIA-ALTA (diferencias menores)"
        intensidad = "- FRICCIÓN EXIGIDA: LEVE. Incluir al menos un roce sutil (ej. diferencia de opinión puntual o silencio corto) sin escalar el conflicto."
    elif promedio_previo >= umbral:
        nivel = "MEDIA-BAJA (diferencias marcadas)"
        intensidad = "- FRICCIÓN EXIGIDA: MODERADA. Incluir al menos un desacuerdo claro y directo. Contener el conflicto: superado el momento, la charla debe fluir normal."
    else:
        nivel = "BAJA (incompatibilidad alta)"
        intensidad = "- FRICCIÓN EXIGIDA: FUERTE. Obligatorio incluir un desacuerdo serio, respuestas evasivas o incomodidad sostenida durante la charla."

    # 2. Diferencias de Personalidad
    friccion_txt = ""
    if not nivel.startswith("ALTA") and nombre1 and nombre2:
        diffs_1_ve_2 = _diferencias_personalidad(perfil1, perfil2, nombre2)
        diffs_2_ve_1 = _diferencias_personalidad(perfil2, perfil1, nombre1)
        if diffs_1_ve_2 or diffs_2_ve_1:
            puntos = "\n  ".join(f"* {d}" for d in (diffs_1_ve_2 + diffs_2_ve_1))
            friccion_txt = f"\n- DIFERENCIAS REALES (actuar según estos rasgos, sin suavizarlos):\n  {puntos}"

    # 3. Atracción por la Diferencia
    atraccion_txt = ""
    if nombre1 and nombre2:
        atrae_1 = _atrae_diferencia_real(perfil1, perfil2)
        atrae_2 = _atrae_diferencia_real(perfil2, perfil1)
        if atrae_1 or atrae_2:
            quien = [n for n, atrae in ((nombre1, atrae_1), (nombre2, atrae_2)) if atrae]
            atraccion_txt = f"\n- ATRACCIÓN POR OPUESTOS: {' y '.join(quien)} busca perfiles distintos al propio. Mostrar interés genuino en la diferencia (ej. 'me gusta que seas distinto/a en esto')."

    # 4. Temas Obligatorios
    temas_txt = ""
    temas = _temas_obligatorios(perfil1, perfil2, nombre1=nombre1, nombre2=nombre2, top_n=4) if incluir_temas else []
    if temas:
        puntos_temas = "\n  ".join(f"* {t}" for t in temas)
        temas_txt = f"\n- TEMAS OBLIGATORIOS (integrar orgánicamente sin anunciar):\n  {puntos_temas}"
        
    # 5. Regla de Longitud (Solo si no es ALTA)
    regla_longitud = "" if nivel.startswith("ALTA") else "\n- REGLA DE LONGITUD: Menor compatibilidad NO significa charlas más cortas ni menos temas. Mantener la duración estándar."

    # 6. Apertura emocional según nivel -- si preguntan por inseguridades,
    # ansiedades o temas personales sensibles (notas_personales del
    # perfil), cuánto se abre depende de si ya hay compatibilidad real,
    # igual que haría una persona con un desconocido vs. alguien con quien
    # ya siente click. Nunca incluye datos de contacto/ubicación exacta --
    # eso lo cubre la regla 18 del system_fijo, no depende del nivel.
    if nivel.startswith("ALTA"):
        apertura_txt = "\n- APERTURA EMOCIONAL: Si preguntan por inseguridades, ansiedades o temas personales sensibles, está bien abrirse con más profundidad -- la compatibilidad alta lo justifica."
    else:
        apertura_txt = "\n- APERTURA EMOCIONAL: Si preguntan por inseguridades o temas personales sensibles, responder en términos generales o cambiar el eje -- todavía no hay la confianza para profundizar ahí."

    # 7. Ensamblaje Final Estructurado
    return f"""[DINÁMICA DE COMPATIBILIDAD]
- NIVEL: {nivel}
- REGLA ESTRICTA: PROHIBIDO hacer "espejo" (no repetir ni parafrasear al otro simulando pensar igual).{regla_longitud}{apertura_txt}
{intensidad}{friccion_txt}{atraccion_txt}{temas_txt}"""
