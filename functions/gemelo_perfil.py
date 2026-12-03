# Convierte las respuestas crudas del onboarding (gemelo-setup.html, guardadas en
# Firestore bajo usuarios/{uid}/gemelo_setup/data) en el perfil normalizado que
# consume el motor de gemelos de prueba.py.
#
# Reglas cerradas (pills/radios/binarias) -> rasgos numéricos 0.0-1.0, por señales
# acumulativas sobre una base neutra de 0.5. Preguntas de texto libre -> notas
# narrativas (se citan tal cual en el prompt, no se intenta convertirlas a número).
# Preguntas sobre "qué te atrae de otra persona" -> preferencias_pareja, separado
# de los rasgos propios (no se usan en calcular_compatibilidad todavía).

BASE_PERSONALIDAD = (
    "introversion", "empatia", "sarcasmo", "apertura_mental",
    "sensibilidad_emocional", "necesidad_afecto", "independencia", "tolerancia_conflicto",
)
BASE_VALORES = ("familia", "ambicion", "aventura", "estabilidad")

# Cuestionario v4. Las respuestas siguen guardadas por etapa (etapa1..etapa9),
# pero la v4 movió preguntas de lugar (la rutina pasó de la etapa 1 a la 2, la
# psicología de la 6 a la 7, "Hablá como vos" de la 7 a la 8 y el resumen de la
# 8 a la 9). Como ningún nombre de campo se repite entre preguntas distintas, se
# leen aplanadas: así funcionan igual los cuestionarios viejos, los nuevos y los
# de quien respondió el nuevo encima del viejo. Si un campo aparece en dos
# etapas, gana la etapa más alta, que es donde lo guarda la v4.
VERSION_CUESTIONARIO = 4

# Campo nuevo -> campos viejos que reemplaza. Si la persona ya respondió el
# nuevo, los viejos dejan de contar para que la misma respuesta no se sume dos
# veces; si no, los viejos siguen funcionando como antes.
REEMPLAZOS = {
    "noTolera": ("molestaRelacion", "inaceptable"),
    "similitud5": ("similitud",),
    "futuro5Texto": ("futuro5anios",),
    "desconectarOpc": ("desconectar",),
    "siNoOcupTipo": ("siNoOcup",),
}


def _tiene_valor(valor):
    if isinstance(valor, list):
        return len(valor) > 0
    if isinstance(valor, dict):
        return len(valor) > 0
    return valor not in (None, "")


def respuestas_planas(respuestas_raw):
    plano = {}
    for n in range(1, 10):
        etapa = respuestas_raw.get(f"etapa{n}")
        if not isinstance(etapa, dict):
            continue
        for campo, valor in etapa.items():
            # Un vacío de una etapa más nueva no borra una respuesta real de
            # una etapa vieja: pasa cuando alguien con el cuestionario viejo
            # abre el nuevo y la etapa se guarda antes de llegar a esa pregunta.
            if _tiene_valor(valor) or campo not in plano:
                plano[campo] = valor
    for nuevo, viejos in REEMPLAZOS.items():
        if _tiene_valor(plano.get(nuevo)):
            for viejo in viejos:
                plano.pop(viejo, None)
    return plano


# Preguntas obligatorias del cuestionario v4 (52). Mismo listado que los
# data-obl de gemelo-setup.html: si se cambia uno hay que cambiar el otro.
BIG_FIVE = [
    # (campo, dominio, invertido, de la versión corta obligatoria)
    ("bfE1", "E", False, True), ("bfE2", "E", True, True), ("bfE3", "E", False, False),
    ("bfE4", "E", True, False), ("bfE5", "E", False, True), ("bfE6", "E", True, False),
    ("bfA1", "A", False, True), ("bfA2", "A", True, True), ("bfA3", "A", False, True),
    ("bfA4", "A", True, False), ("bfA5", "A", False, False), ("bfA6", "A", False, False),
    ("bfC1", "C", False, True), ("bfC2", "C", True, True), ("bfC3", "C", False, False),
    ("bfC4", "C", True, False), ("bfC5", "C", False, True), ("bfC6", "C", False, False),
    ("bfES1", "ES", True, True), ("bfES2", "ES", False, True), ("bfES3", "ES", True, True),
    ("bfES4", "ES", True, False), ("bfES5", "ES", True, False), ("bfES6", "ES", True, False),
    ("bfI1", "I", False, True), ("bfI2", "I", False, True), ("bfI3", "I", False, False),
    ("bfI4", "I", False, False), ("bfI5", "I", True, True), ("bfI6", "I", True, False),
]
APEGO = [("ap1", "ansiedad"), ("ap2", "evitacion"), ("ap3", "ansiedad"),
         ("ap4", "evitacion"), ("ap5", "ansiedad"), ("ap6", "evitacion")]
HUMOR = ("hu1", "hu2", "hu3")
# (campo, clave en perfil.valores, obligatoria)
VALORES_EXPLICITOS = [
    ("valFamilia", "familia", True), ("valEstabilidadEconomica", "estabilidad", True),
    ("valAventura", "aventura", True), ("valAmbicion", "ambicion", True),
    ("valHonestidad", "honestidad", True), ("valLealtad", "lealtad", True),
    ("valLibertad", "libertad", True), ("valCrecimiento", "crecimiento_personal", True),
    ("valCreatividad", "creatividad", False), ("valAyudar", "ayudar_a_otros", False),
    ("valDiversion", "diversion", False), ("valSalud", "salud_y_bienestar", False),
    ("valTradicion", "tradicion", False), ("valEspiritualidad", "espiritualidad", False),
    ("valAmbiente", "cuidado_del_ambiente", False),
]

OBLIGATORIAS = [
    "generoIdentidad", "orientacion", "nombre", "edad", "edadMinBusco", "edadMaxBusco",
    "convivo", "busco", "noTolera", "situacion",
    "intereses", "hablarHoras",
    "comoSoy", "persEngancha", "hijosFuturo", "hijosAjenos",
    *[c for c, _, _, corta in BIG_FIVE if corta],
    "prefCom", "reaccionConflicto", "necesitasVinc",
    "citaIdeal",
    "prioridadCompatibilidad", "politicaImportancia", "religionImportancia",
    *[c for c, _, obl in VALORES_EXPLICITOS if obl],
    "modeloRelacion",
    "tratarBien", "cuandoEstasMal",
    "estiloIniciar", "estiloInvitar", "estiloResp1", "estiloResp2",
]
# Mínimo de opciones para dar por respondida una pregunta de lista.
MINIMOS_LISTA = {"intereses": 3, "prioridadCompatibilidad": 3}
ESTETICA_CRUSH = ("colorPelo", "alturaAtrae", "contextura")


def faltantes_obligatorias(respuestas_raw):
    """Campos obligatorios sin responder. Si la persona puso la atracción
    física entre sus 3 prioridades, las preguntas de "Estética del crush"
    también pasan a ser obligatorias."""
    p = respuestas_planas(respuestas_raw)
    requeridas = list(OBLIGATORIAS)
    prioridad = _seleccion(p, "prioridadCompatibilidad")
    if "La atracción física" in prioridad[:3]:
        requeridas += list(ESTETICA_CRUSH)
    faltan = []
    for campo in requeridas:
        valor = p.get(campo)
        minimo = MINIMOS_LISTA.get(campo, 1)
        if isinstance(valor, list):
            ok = len(valor) >= minimo
        else:
            ok = _tiene_valor(valor) and str(valor).strip() != ""
        if not ok:
            faltan.append(campo)
    return faltan


PESOS_DEFAULT = {
    "conversacional": 0.26,
    "valores": 0.20,
    "intereses": 0.14,
    "fisico": 0.12,
    "psicologico": 0.12,
    "comunicacion": 0.09,
    "creencias": 0.07,
}

# Qué tan importante es cada eje de compatibilidad para ESTE usuario, según lo
# que dijo que más necesita en un vínculo (necesitasVinc), qué es lo que más
# le atrae / qué tipo de conexión busca primero en otra persona (conexionPrimero,
# atraeMas), y qué tan importante le resultan la política/religión
# (politicaImportancia/religionImportancia -- si le importan mucho a ESTA
# persona, el eje "creencias" pesa más específicamente para ella). Esto
# reemplaza el peso fijo por uno propio de cada persona; calcular_compatibilidad()
# combina el de los dos usuarios de la pareja.
REGLAS_PESOS = [
    ("etapa4", "necesitasVinc", "Poder hablar de lo que me pasa sin filtro", {"psicologico": 0.05}),
    ("etapa4", "necesitasVinc", "Disponibilidad real cuando la necesito", {"conversacional": 0.05, "comunicacion": 0.05}),
    ("etapa4", "necesitasVinc", "Estabilidad y tranquilidad en el vínculo", {"valores": 0.08}),
    ("etapa4", "necesitasVinc", "Que respeten mi independencia y tiempos", {"psicologico": 0.05}),
    ("etapa4", "necesitasVinc", "Poder resolver conflictos hablando, sin dramas", {"psicologico": 0.05, "comunicacion": 0.05}),
    ("etapa6", "conexionPrimero", "Emocional", {"psicologico": 0.08}),
    ("etapa6", "conexionPrimero", "Mental", {"psicologico": 0.05, "intereses": 0.05}),
    ("etapa6", "conexionPrimero", "Física", {"conversacional": 0.08}),
    ("etapa6", "conexionPrimero", "Divertida", {"conversacional": 0.08}),
    ("etapa6", "conexionPrimero", "Tranquila", {"valores": 0.08}),
    ("etapa6", "atraeMas", "Seguro/a", {"psicologico": 0.04}),
    ("etapa6", "atraeMas", "Sensible", {"psicologico": 0.04}),
    ("etapa6", "atraeMas", "Gracioso/a", {"conversacional": 0.06}),
    ("etapa6", "atraeMas", "Inteligente", {"psicologico": 0.04}),
    ("etapa6", "atraeMas", "Creativo/a", {"conversacional": 0.04}),
    ("etapa6", "atraeMas", "Ambicioso/a", {"valores": 0.06}),
    # Se sumaron acá al unificar con la vieja pregunta "¿Qué vibra te
    # suele atraer?" -- eran la misma pregunta en el fondo (tipo de
    # persona/vibra que atrae), separadas sin necesidad.
    ("etapa6", "atraeMas", "Tranquilo/a", {"psicologico": 0.04}),
    ("etapa6", "atraeMas", "Intenso/a", {"psicologico": 0.04}),
    ("etapa6", "atraeMas", "Misterioso/a", {"psicologico": 0.04}),
    ("etapa6", "atraeMas", "Divertido/a", {"conversacional": 0.06}),
    ("etapa6", "atraeMas", "Artístico/a", {"conversacional": 0.04}),
    ("etapa6", "politicaImportancia", "Muy importante", {"creencias": 0.10}),
    ("etapa6", "religionImportancia", "Muy importante", {"creencias": 0.10}),

    # v4: opciones nuevas de "¿Qué tipo de conexión buscás primero?".
    ("etapa6", "conexionPrimero", "Natural, que fluya sin esfuerzo", {"conversacional": 0.06}),
    ("etapa6", "conexionPrimero", "Profunda", {"psicologico": 0.06, "valores": 0.03}),

    # v4: "¿Qué tipo de personalidad te engancha más?" absorbe a atraeMas, así
    # que cada opción se asocia a un eje del puntaje.
    ("etapa3", "persEngancha", "Súper expresiva, habladora y con mucha onda", {"conversacional": 0.04}),
    ("etapa3", "persEngancha", "Tranquila, que sabe escuchar y transmite paz", {"psicologico": 0.04}),
    ("etapa3", "persEngancha", "Intensa o hiperactiva", {"psicologico": 0.04}),
    ("etapa3", "persEngancha", "Muy cerrada, de las que cuesta remarles la conversación", {"psicologico": 0.04}),
    ("etapa3", "persEngancha", "Divertida, con humor, que me hace reír", {"conversacional": 0.05}),
    ("etapa3", "persEngancha", "Curiosa, con ganas de aprender y probar cosas nuevas", {"intereses": 0.04}),
    ("etapa3", "persEngancha", "Aventurera, siempre con ganas de hacer planes", {"intereses": 0.03, "conversacional": 0.02}),
    ("etapa3", "persEngancha", "Cariñosa y demostrativa", {"psicologico": 0.04}),
    ("etapa3", "persEngancha", "Segura de sí misma, con las cosas claras", {"psicologico": 0.04}),
    ("etapa3", "persEngancha", "Creativa y artística", {"intereses": 0.04}),
    ("etapa3", "persEngancha", "Reflexiva y profunda, de charlas largas", {"psicologico": 0.03, "comunicacion": 0.02}),
    ("etapa3", "persEngancha", "Independiente, con su propia vida", {"valores": 0.04}),
    ("etapa3", "persEngancha", "Ambiciosa, con metas claras", {"valores": 0.04}),
    ("etapa3", "persEngancha", "Romántica y soñadora", {"psicologico": 0.04}),
    ("etapa3", "persEngancha", "Estructurada y concreta", {"valores": 0.04}),
]

# "¿Qué es lo que más te importa para conectar de verdad con alguien?" es la
# única pregunta que dice el peso directamente, y se responde en orden: el
# primer lugar empuja más que el último, así ordenar las 8 no las empareja.
PRIORIDAD_EJE = {
    "Los valores que compartimos": "valores",
    "Los intereses y gustos en común": "intereses",
    "La química cuando charlamos": "conversacional",
    "Nuestras personalidades": "psicologico",
    "Cómo nos comunicamos": "comunicacion",
    "Compartir creencias (política o religión)": "creencias",
    "La atracción física": "fisico",
    "Nuestros objetivos de vida": "valores",
}
PRIORIDAD_POR_PUESTO = (0.12, 0.09, 0.07, 0.05, 0.03, 0.02, 0.01, 0.01)

# (etapa, campo, respuesta_exacta, {"grupo.rasgo": delta})
REGLAS_NUMERICAS = [
    # ── Etapa 1: identidad y rutina ──
    ("etapa1", "convivo", "Solo/a", {"personalidad.independencia": 0.10, "personalidad.introversion": 0.05}),
    ("etapa1", "convivo", "Con mi familia", {"valores.familia": 0.10}),
    ("etapa1", "convivo", "Con mi(s) hermano/a(s)", {"valores.familia": 0.08}),
    ("etapa1", "convivo", "Con mi pareja abierta", {"personalidad.independencia": 0.05}),
    ("etapa1", "gustaOcup", "Sí, mucho", {"valores.ambicion": 0.15}),
    ("etapa1", "gustaOcup", "Bastante", {"valores.ambicion": 0.08}),
    ("etapa1", "gustaOcup", "No realmente", {"valores.ambicion": -0.10}),
    ("etapa1", "rutina", "Tranquila", {"valores.estabilidad": 0.10, "personalidad.apertura_mental": -0.05}),
    ("etapa1", "rutina", "Intensa", {"valores.ambicion": 0.10}),
    ("etapa1", "rutina", "Cambiante", {"valores.aventura": 0.10, "personalidad.apertura_mental": 0.10}),
    ("etapa1", "rutina", "Caótica", {"valores.aventura": 0.10, "personalidad.apertura_mental": 0.10, "valores.estabilidad": -0.10}),
    ("etapa1", "rutina", "Repetitiva", {"valores.estabilidad": 0.10, "personalidad.apertura_mental": -0.10}),

    # ── Etapa 2: estilo, redes ──
    ("etapa2", "estetica", "Alternativa", {"personalidad.apertura_mental": 0.05}),
    ("etapa2", "estetica", "Artística", {"personalidad.apertura_mental": 0.05}),
    ("etapa2", "sobreLikes", "Sí, bastante", {"personalidad.sensibilidad_emocional": 0.10, "personalidad.necesidad_afecto": 0.05}),
    ("etapa2", "sobreLikes", "Para nada", {"personalidad.sensibilidad_emocional": -0.05}),
    ("etapa2", "stalkear", "Obvio que sí", {"personalidad.necesidad_afecto": 0.10}),
    ("etapa2", "stalkear", "No, no me interesa", {"personalidad.necesidad_afecto": -0.05, "personalidad.independencia": 0.05}),
    ("etapa2", "planIdeal", "Pasar el día al aire libre, en la playa, parque o naturaleza.", {"valores.aventura": 0.10}),
    ("etapa2", "planIdeal", "Quedarme en casa y disfrutar de un plan tranquilo.", {"valores.estabilidad": 0.05, "personalidad.introversion": 0.05}),
    ("etapa2", "planIdeal", "Ir a un recital, bar o evento.", {"valores.aventura": 0.05}),
    ("etapa2", "planIdeal", "Improvisar y salir a descubrir la ciudad.", {"valores.aventura": 0.10, "personalidad.apertura_mental": 0.05}),
    ("etapa2", "planIdeal", "Recorrer una librería, museo o lugar cultural.", {"personalidad.apertura_mental": 0.05}),
    ("etapa2", "planIdeal", "Ir a una cafetería y charlar durante horas.", {"personalidad.introversion": -0.05, "personalidad.necesidad_afecto": 0.05}),
    ("etapa2", "planIdeal", "Hacer algo creativo: cocinar, pintar, sacar fotos, etc.", {"personalidad.apertura_mental": 0.05}),

    # ── Etapa 3: personalidad y mundo interior ──
    ("etapa3", "comoSoy", "Tranquilo/a", {"personalidad.introversion": 0.05, "valores.estabilidad": 0.05}),
    ("etapa3", "comoSoy", "Divertido/a", {"personalidad.sarcasmo": 0.05}),
    ("etapa3", "comoSoy", "Intenso/a", {"personalidad.sensibilidad_emocional": 0.10}),
    ("etapa3", "comoSoy", "Reservado/a", {"personalidad.introversion": 0.15, "personalidad.sarcasmo": -0.05}),
    ("etapa3", "comoSoy", "Sociable", {"personalidad.introversion": -0.15}),
    ("etapa3", "comoSoy", "Creativo/a", {"personalidad.apertura_mental": 0.10}),
    ("etapa3", "comoSoy", "Sensible", {"personalidad.empatia": 0.10, "personalidad.sensibilidad_emocional": 0.15}),
    ("etapa3", "comoSoy", "Impulsivo/a", {"personalidad.tolerancia_conflicto": -0.05, "valores.aventura": 0.05}),
    ("etapa3", "comoSoy", "Observador/a", {"personalidad.introversion": 0.05}),
    ("etapa3", "comoSoy", "Espontáneo/a", {"valores.aventura": 0.10, "personalidad.apertura_mental": 0.05}),
    ("etapa3", "genteNueva", "Tomás iniciativa", {"personalidad.introversion": -0.15}),
    ("etapa3", "genteNueva", "Esperás que se acerquen", {"personalidad.introversion": 0.15}),
    ("etapa3", "genteNueva", "Observás primero", {"personalidad.introversion": 0.08}),
    ("etapa3", "findeDesc", "Quedarme solo/a en casa para descansar", {"personalidad.introversion": 0.15}),
    ("etapa3", "findeDesc", "Salir a tomar algo con gente para distraerme", {"personalidad.introversion": -0.15}),
    ("etapa3", "diasSolo", "Re bien, disfruto mis momentos a solas", {"personalidad.introversion": 0.15, "personalidad.independencia": 0.10}),
    ("etapa3", "diasSolo", "Un poco encerrado/a, me dan ganas de ver gente", {"personalidad.introversion": -0.10}),
    ("etapa3", "viajePlan", "Prefiero planificar y tener todo organizado", {"valores.estabilidad": 0.10, "valores.aventura": -0.05}),
    ("etapa3", "viajePlan", "Prefiero fluir y decidir en el momento", {"valores.aventura": 0.15}),
    ("etapa3", "decision", "Actúo rápido y confío en mi intuición", {"valores.aventura": 0.05}),
    ("etapa3", "cambioPlanes", "Me adapto fácil, incluso me puede gustar lo inesperado", {"personalidad.apertura_mental": 0.15, "valores.estabilidad": -0.05}),
    ("etapa3", "cambioPlanes", "Me cuesta, necesito tiempo para acomodarme", {"personalidad.apertura_mental": -0.15, "valores.estabilidad": 0.10}),
    ("etapa3", "sentirFondo", "Siento todo bastante intenso, me atraviesa lo que me pasa", {"personalidad.sensibilidad_emocional": 0.20}),
    ("etapa3", "sentirFondo", "Suelo mantener cierta distancia emocional", {"personalidad.sensibilidad_emocional": -0.20}),
    ("etapa3", "impactoEmoc", "Necesito hablarlo con alguien para ordenarme", {"personalidad.necesidad_afecto": 0.10, "personalidad.sensibilidad_emocional": 0.05}),
    ("etapa3", "impactoEmoc", "Lo proceso por mi cuenta y después veo si lo comparto", {"personalidad.independencia": 0.10}),
    ("etapa3", "impactoEmoc", "Lo escribo o busco entenderlo de alguna forma", {"personalidad.apertura_mental": 0.05}),
    ("etapa3", "impactoEmoc", "Intento distraerme y que se me pase", {"personalidad.sensibilidad_emocional": -0.10, "personalidad.tolerancia_conflicto": -0.05}),

    # ── Etapa 4: comunicación y vínculos ──
    ("etapa4", "velocResp", "Siempre rápido", {"personalidad.necesidad_afecto": 0.05}),
    ("etapa4", "velocResp", "Desaparezco seguido", {"personalidad.independencia": 0.10, "personalidad.necesidad_afecto": -0.10}),
    ("etapa4", "iniciarConv", "No, arranco yo siempre", {"personalidad.introversion": -0.10}),
    ("etapa4", "iniciarConv", "Sí, prefiero que me escriban", {"personalidad.introversion": 0.10}),
    ("etapa4", "respSecas", "Sí, mucho", {"personalidad.necesidad_afecto": 0.15, "personalidad.sensibilidad_emocional": 0.05}),
    ("etapa4", "respSecas", "No me importa", {"personalidad.necesidad_afecto": -0.10}),
    ("etapa4", "demostrar", "Contacto físico", {"personalidad.necesidad_afecto": 0.05}),
    ("etapa4", "intensoGusta", "Sí, bastante", {"personalidad.sensibilidad_emocional": 0.15, "personalidad.necesidad_afecto": 0.10}),
    ("etapa4", "intensoGusta", "No, soy bastante calmo/a", {"personalidad.sensibilidad_emocional": -0.10}),
    ("etapa4", "enamoraFacil", "Sí, me pasa seguido", {"personalidad.sensibilidad_emocional": 0.10, "personalidad.necesidad_afecto": 0.10}),
    ("etapa4", "enamoraFacil", "No, me cuesta mucho", {"personalidad.sensibilidad_emocional": -0.05, "personalidad.independencia": 0.05}),
    ("etapa4", "cuandoMolesta", "Lo hablo enseguida", {"personalidad.tolerancia_conflicto": 0.15}),
    ("etapa4", "cuandoMolesta", "Me alejo", {"personalidad.tolerancia_conflicto": -0.15}),
    ("etapa4", "cuandoMolesta", "Exploto después", {"personalidad.tolerancia_conflicto": -0.10, "personalidad.sensibilidad_emocional": 0.10}),
    ("etapa4", "cuandoMolesta", "Actúo como si nada", {"personalidad.tolerancia_conflicto": -0.10}),
    ("etapa4", "pedirAlgo", "Sí, suelo decir lo que necesito sin problema", {"personalidad.tolerancia_conflicto": 0.05}),
    ("etapa4", "pedirAlgo", "Me cuesta bastante pedir ayuda o expresar lo que necesito", {"personalidad.necesidad_afecto": 0.10, "personalidad.tolerancia_conflicto": -0.05}),
    ("etapa4", "pelea", "Digo lo que pienso aunque genere discusión", {"personalidad.tolerancia_conflicto": 0.15}),
    ("etapa4", "pelea", "Intento hablarlo con calma para resolverlo", {"personalidad.tolerancia_conflicto": 0.15, "personalidad.empatia": 0.10}),
    ("etapa4", "pelea", "Me guardo cosas para evitar conflictos", {"personalidad.tolerancia_conflicto": -0.15}),
    ("etapa4", "pelea", "Necesito tomar distancia antes de hablar", {"personalidad.tolerancia_conflicto": -0.05}),
    ("etapa4", "reaccionConflicto", "Confronto directo, digo lo que pienso", {"personalidad.tolerancia_conflicto": 0.15}),
    ("etapa4", "reaccionConflicto", "Trato de resolverlo hablando con calma", {"personalidad.tolerancia_conflicto": 0.10, "personalidad.empatia": 0.08}),
    ("etapa4", "reaccionConflicto", "Necesito tomar distancia antes de encarar el tema", {"personalidad.tolerancia_conflicto": -0.05}),
    ("etapa4", "reaccionConflicto", "Prefiero evitarlo, no me gusta confrontar", {"personalidad.tolerancia_conflicto": -0.15}),
    ("etapa4", "reaccionConflicto", "Cedo para que no escale, aunque no esté de acuerdo", {"personalidad.tolerancia_conflicto": -0.10, "personalidad.empatia": 0.05}),
    ("etapa4", "molestaRelacion", "Que no cumplan lo que prometen", {"valores.estabilidad": 0.08}),
    ("etapa4", "molestaRelacion", "La falta de comunicación", {"personalidad.necesidad_afecto": 0.08, "personalidad.empatia": 0.05}),
    ("etapa4", "molestaRelacion", "Los celos o el control excesivo", {"personalidad.independencia": 0.12}),
    ("etapa4", "molestaRelacion", "La indiferencia o la frialdad", {"personalidad.necesidad_afecto": 0.12}),
    ("etapa4", "molestaRelacion", "Que no respeten mi tiempo o mi espacio", {"personalidad.independencia": 0.10}),
    ("etapa4", "coqueteo", "Me cuesta mucho demostrarlo", {"personalidad.introversion": 0.05}),
    # "necesitasVinc" unifica dos preguntas que preguntaban básicamente lo
    # mismo (qué te hace sentir acompañado/a + qué necesitás de la gente
    # importante) -- ahora es multi-select (pills.multi), así que puede
    # marcar varias a la vez en vez de forzar una sola.
    ("etapa4", "necesitasVinc", "Presencia en momentos simples", {"personalidad.necesidad_afecto": 0.06}),
    ("etapa4", "necesitasVinc", "Que me escuchen y validen", {"personalidad.empatia": 0.05, "personalidad.necesidad_afecto": 0.10}),
    ("etapa4", "necesitasVinc", "Que recuerden detalles míos", {"personalidad.necesidad_afecto": 0.08}),
    ("etapa4", "necesitasVinc", "Que me busquen sin que pida", {"personalidad.necesidad_afecto": 0.15}),
    ("etapa4", "necesitasVinc", "Poder hablar de lo que me pasa sin filtro", {"personalidad.necesidad_afecto": 0.08, "personalidad.introversion": -0.05}),
    ("etapa4", "necesitasVinc", "Disponibilidad real cuando la necesito", {"personalidad.necesidad_afecto": 0.10}),
    ("etapa4", "necesitasVinc", "Que respeten mi independencia y tiempos", {"personalidad.independencia": 0.15}),
    ("etapa4", "necesitasVinc", "Poder resolver conflictos hablando, sin dramas", {"personalidad.tolerancia_conflicto": 0.10}),
    ("etapa4", "necesitasVinc", "Estabilidad y tranquilidad en el vínculo", {"valores.estabilidad": 0.15}),
    ("etapa4", "necesitasVinc", "Tiempo de calidad sin distracciones", {"personalidad.necesidad_afecto": 0.05, "personalidad.introversion": 0.05}),

    # ── Etapa 5: chin-chin (binarias propias, no las de "qué te atrae") ──
    ("etapa5", "veloc", "Ir despacio", {"valores.estabilidad": 0.05}),
    ("etapa5", "veloc", "Ir rápido", {"valores.aventura": 0.05}),
    ("etapa5", "profConv", "Charlas profundas desde el inicio", {"personalidad.apertura_mental": 0.10, "personalidad.sensibilidad_emocional": 0.05}),
    ("etapa5", "frecContact", "Hablar todo el día", {"personalidad.necesidad_afecto": 0.10}),
    ("etapa5", "frecContact", "Hablar más espaciado", {"personalidad.independencia": 0.10}),
    ("etapa5", "citaLugar", "Quedarse en casa", {"personalidad.introversion": 0.05}),
    ("etapa5", "citaLugar", "Salir de noche", {"personalidad.introversion": -0.05, "valores.aventura": 0.05}),
    ("etapa5", "citaJuntada", "Fiesta grande", {"personalidad.introversion": -0.05}),
    ("etapa5", "citaJuntada", "Juntada chica", {"personalidad.introversion": 0.05}),
    ("etapa5", "carinoPublic", "Cariño privado", {"personalidad.introversion": 0.05}),
    ("etapa5", "carinoPublic", "Demostrar públicamente", {"personalidad.introversion": -0.05}),
    ("etapa5", "enElAmor", "El/la que se enamora rápido", {"personalidad.sensibilidad_emocional": 0.10, "personalidad.necesidad_afecto": 0.10}),
    ("etapa5", "enElAmor", "El/la que tarda en abrirse", {"personalidad.introversion": 0.10, "personalidad.independencia": 0.05}),
    ("etapa5", "enElAmor", "El/la que da demasiado", {"personalidad.necesidad_afecto": 0.15, "personalidad.empatia": 0.10}),
    ("etapa5", "enElAmor", "El/la protector/a", {"personalidad.empatia": 0.10}),
    ("etapa5", "enElAmor", "El/la intenso/a", {"personalidad.sensibilidad_emocional": 0.15}),
    ("etapa5", "enRelacion", "Independiente", {"personalidad.independencia": 0.15}),
    ("etapa5", "enRelacion", "Celoso/a", {"personalidad.necesidad_afecto": 0.10, "personalidad.tolerancia_conflicto": -0.05}),
    ("etapa5", "enRelacion", "Protector/a", {"personalidad.empatia": 0.10}),
    ("etapa5", "enRelacion", "Sensible", {"personalidad.sensibilidad_emocional": 0.10}),
    ("etapa5", "dejResponder", "Te da igual", {"personalidad.necesidad_afecto": -0.10, "personalidad.independencia": 0.05}),
    ("etapa5", "dejResponder", "Sobrepensás", {"personalidad.sensibilidad_emocional": 0.10, "personalidad.necesidad_afecto": 0.10}),
    ("etapa5", "dejResponder", "Te alejás emocionalmente", {"personalidad.tolerancia_conflicto": -0.05}),

    # ── Etapa 6: psicología ──
    ("etapa6", "perdonar", "Perdonar a otros", {"personalidad.empatia": 0.05}),
    ("etapa6", "perdonar", "Perdonarme a mí", {"personalidad.sensibilidad_emocional": 0.05}),

    # ── Etapa 3: familia y futuro ──
    ("etapa3", "hijosFuturo", "Sí", {"valores.familia": 0.15}),
    ("etapa3", "hijosFuturo", "Ya tengo", {"valores.familia": 0.15}),
    ("etapa3", "hijosFuturo", "No", {"valores.familia": -0.15}),
    ("etapa3", "hijosAjenos", "No, para nada", {"valores.familia": 0.05}),
    ("etapa3", "hijosAjenos", "Sí, prefiero que no", {"valores.familia": -0.05}),
    ("etapa3", "relacionPadres", "Muy cercana", {"valores.familia": 0.15}),
    ("etapa3", "relacionPadres", "Buena pero con distancia", {"valores.familia": 0.05}),
    ("etapa3", "relacionPadres", "Complicada", {"valores.familia": -0.10, "personalidad.independencia": 0.05}),
    ("etapa3", "relacionPadres", "Prefiero no hablar de eso", {"personalidad.introversion": 0.05}),
    ("etapa3", "familiaEnPareja", "Muy presente", {"valores.familia": 0.15}),
    ("etapa3", "familiaEnPareja", "Presente pero con límites propios", {"personalidad.independencia": 0.05}),
    ("etapa3", "familiaEnPareja", "Prefiero mantenerla aparte", {"personalidad.independencia": 0.15, "valores.familia": -0.10}),
    ("etapa3", "futuro5anios", "Instalado/a y estable", {"valores.estabilidad": 0.15}),
    ("etapa3", "futuro5anios", "Todavía explorando opciones", {"personalidad.apertura_mental": 0.10, "valores.estabilidad": -0.05}),
    ("etapa3", "futuro5anios", "Formando una familia", {"valores.familia": 0.15, "valores.estabilidad": 0.05}),
    ("etapa3", "futuro5anios", "Enfocado/a en mi carrera", {"valores.ambicion": 0.15}),
    ("etapa3", "futuro5anios", "Viajando, sin planes fijos", {"valores.aventura": 0.15}),
    ("etapa3", "estabilidadEconomica", "Muy importante", {"valores.ambicion": 0.10, "valores.estabilidad": 0.10}),
    ("etapa3", "estabilidadEconomica", "No es prioridad ahora", {"valores.ambicion": -0.05, "valores.aventura": 0.05}),

    # ── Preguntas que antes no tocaban nada (ni personalidad ni compatibilidad) ──
    # Se les asigna acá el rasgo que más describen, mismo criterio que el
    # resto del archivo -- deltas chicos porque son señales secundarias, no
    # las preguntas centrales de personalidad.
    ("etapa1", "productiv", "De noche", {"valores.aventura": 0.05, "personalidad.apertura_mental": 0.05}),
    ("etapa1", "productiv", "De mañana", {"valores.estabilidad": 0.05}),
    ("etapa2", "arreglo", "Me arreglo bastante", {"personalidad.apertura_mental": 0.05}),
    ("etapa2", "arreglo", "Cómodo/a siempre", {"personalidad.independencia": 0.05}),
    ("etapa2", "prefComida", "Cocinar", {"valores.estabilidad": 0.05}),
    ("etapa2", "prefComida", "Ir a un restaurante", {"valores.aventura": 0.03}),
    ("etapa2", "prefComida", "Pedir delivery", {"personalidad.independencia": 0.03}),
    ("etapa3", "causaAnsiedad", "Lo desconocido / no saber qué va a pasar", {"personalidad.sensibilidad_emocional": 0.08, "valores.estabilidad": 0.05}),
    ("etapa3", "causaAnsiedad", "Sentir que no tengo el control de la situación", {"personalidad.tolerancia_conflicto": -0.05}),
    ("etapa3", "causaAnsiedad", "Las expectativas, propias o de otros", {"valores.ambicion": 0.05, "personalidad.sensibilidad_emocional": 0.05}),
    ("etapa3", "causaAnsiedad", "Lo que puedan pensar de mí", {"personalidad.necesidad_afecto": 0.08}),
    ("etapa3", "causaAnsiedad", "Los tiempos ajustados o la falta de tiempo", {"valores.ambicion": 0.05, "personalidad.tolerancia_conflicto": -0.03}),
    ("etapa4", "prefCom", "Verse en persona", {"personalidad.introversion": -0.05}),
    ("etapa4", "prefCom", "Mensajes de texto", {"personalidad.introversion": 0.03}),
    ("etapa4", "inaceptable", "Que me grite o se vuelva agresivo/a", {"personalidad.tolerancia_conflicto": 0.05}),
    ("etapa4", "inaceptable", "Que minimice lo que siento", {"personalidad.sensibilidad_emocional": 0.08, "personalidad.empatia": 0.05}),
    ("etapa4", "inaceptable", "Que no escuche mi punto de vista", {"personalidad.empatia": 0.05}),
    ("etapa4", "inaceptable", "Que me mienta o me oculte cosas", {"valores.estabilidad": 0.05}),
    ("etapa4", "inaceptable", "Que me falte el respeto", {"personalidad.tolerancia_conflicto": 0.05}),
    # "fiestaReac" se fusionó con "comportaInt" en el onboarding (mismo
    # campo ahora, 6 opciones) -- las reglas de acá abajo tienen que usar
    # el texto EXACTO de las 6 opciones actuales de comportaInt, si no
    # quedan huérfanas y esa opción no suma nada (bug real que había acá:
    # 4 de las 6 opciones no matcheaban ninguna regla).
    ("etapa4", "comportaInt", "Me muestro natural y sigo la conversación", {"personalidad.introversion": -0.10}),
    ("etapa4", "comportaInt", "Me pongo más atento/a y presente, lo demuestro bastante", {"personalidad.necesidad_afecto": 0.08}),
    ("etapa4", "comportaInt", "Me pongo nervioso/a pero intento seguirle el ritmo", {"personalidad.sensibilidad_emocional": 0.05}),
    ("etapa4", "comportaInt", "Me vuelvo más tímido/a y reservado/a", {"personalidad.introversion": 0.12}),
    ("etapa4", "comportaInt", "Intento actuar normal aunque por dentro piense todo", {"personalidad.introversion": 0.05}),
    ("etapa4", "comportaInt", "Espero señales antes de abrirme más", {"personalidad.introversion": 0.05}),
    ("etapa5", "citaClima", "Lluvia y películas", {"personalidad.introversion": 0.05}),
    ("etapa5", "citaClima", "Playa y música", {"personalidad.introversion": -0.05, "valores.aventura": 0.03}),
    ("etapa5", "citaActividad", "Mirar estrellas", {"personalidad.sensibilidad_emocional": 0.05}),
    ("etapa5", "citaActividad", "Caminar sin rumbo", {"valores.aventura": 0.05}),
    ("etapa5", "carinoComm", "Audios", {"personalidad.necesidad_afecto": 0.05}),
    ("etapa5", "carinoComm", "Videollamadas", {"personalidad.necesidad_afecto": 0.08}),
    ("etapa5", "carinoResp", "Responder rápido", {"personalidad.necesidad_afecto": 0.08}),
    ("etapa5", "carinoResp", "Responder bien", {"personalidad.independencia": 0.05}),
    ("etapa5", "carinoCoqueteo", "Coqueteo directo", {"personalidad.introversion": -0.08}),
    ("etapa5", "carinoCoqueteo", "Coqueteo indirecto", {"personalidad.introversion": 0.05}),
    ("etapa5", "siGusta", "Le hablo más", {"personalidad.introversion": -0.05}),
    ("etapa5", "siGusta", "Le hablo menos (me pongo raro/a)", {"personalidad.sensibilidad_emocional": 0.08}),
    ("etapa5", "siGusta", "Stalkeo todas sus redes", {"personalidad.necesidad_afecto": 0.08}),
    ("etapa5", "siGusta", "Sobrepiensa cada mensaje", {"personalidad.sensibilidad_emocional": 0.08}),
    ("etapa5", "siGusta", "Espero señales", {"personalidad.introversion": 0.05}),
    ("etapa5", "siGusta", "Soy directo/a, lo dejo claro", {"personalidad.introversion": -0.08}),
    ("etapa5", "siGusta", "Lo muestro con indirectas", {"personalidad.introversion": 0.03}),
    ("etapa5", "siGusta", "Observo si hay reciprocidad", {"personalidad.tolerancia_conflicto": 0.03}),
    ("etapa5", "siGusta", "Me cuesta mucho demostrarlo", {"personalidad.introversion": 0.10}),

    # ── Cuestionario v4: preguntas y opciones nuevas ──
    ("etapa1", "convivo", "Con mi(s) hijo/a(s)", {"valores.familia": 0.12, "valores.estabilidad": 0.05}),
    ("etapa1", "busco", "Algo serio", {"valores.estabilidad": 0.08, "valores.familia": 0.03}),
    ("etapa1", "busco", "Algo casual", {"valores.aventura": 0.08, "personalidad.independencia": 0.05}),
    ("etapa1", "busco", "Conocer gente y ver qué pasa", {"personalidad.apertura_mental": 0.05}),
    ("etapa1", "fuma", "Seguido", {"valores.aventura": 0.03}),
    ("etapa1", "alcohol", "Nunca", {"valores.estabilidad": 0.03}),
    ("etapa1", "alcohol", "Seguido", {"valores.aventura": 0.05, "personalidad.introversion": -0.03}),
    ("etapa1", "mascotas", "Sí, perro", {"personalidad.empatia": 0.03}),
    ("etapa1", "mascotas", "Sí, gato", {"personalidad.empatia": 0.03}),
    ("etapa1", "mascotas", "Sí, otra", {"personalidad.empatia": 0.03}),
    # "¿Qué no tolerás?" absorbe molestaRelacion e inaceptable: mismas
    # señales que tenían esas opciones.
    ("etapa1", "noTolera", "La infidelidad", {"valores.estabilidad": 0.05}),
    ("etapa1", "noTolera", "Las mentiras o que me oculten cosas", {"valores.estabilidad": 0.05}),
    ("etapa1", "noTolera", "Los celos o el control excesivo", {"personalidad.independencia": 0.12}),
    ("etapa1", "noTolera", "La falta de respeto", {"personalidad.tolerancia_conflicto": 0.05}),
    ("etapa1", "noTolera", "Los gritos, insultos o la agresividad", {"personalidad.tolerancia_conflicto": 0.05}),
    ("etapa1", "noTolera", "La indiferencia o la frialdad", {"personalidad.necesidad_afecto": 0.12}),
    ("etapa1", "noTolera", "Que no cumplan lo que prometen", {"valores.estabilidad": 0.08}),
    ("etapa1", "noTolera", "La falta de comunicación", {"personalidad.necesidad_afecto": 0.08, "personalidad.empatia": 0.05}),
    ("etapa1", "noTolera", "Que no respeten mi tiempo o mi espacio", {"personalidad.independencia": 0.10}),
    ("etapa1", "noTolera", "Que minimicen lo que siento", {"personalidad.sensibilidad_emocional": 0.08, "personalidad.empatia": 0.05}),
    ("etapa1", "noTolera", "Que me menosprecien o me hagan sentir poca cosa", {"personalidad.sensibilidad_emocional": 0.05}),
    ("etapa1", "noTolera", "Que no escuchen mi punto de vista", {"personalidad.empatia": 0.05}),
    ("etapa1", "situacion", "Tengo un emprendimiento / negocio propio", {"valores.ambicion": 0.08, "personalidad.independencia": 0.05}),
    ("etapa1", "situacion", "Trabajo de manera independiente", {"personalidad.independencia": 0.08}),
    ("etapa1", "situacion", "Estudio y trabajo", {"valores.ambicion": 0.05}),
    ("etapa1", "proyectoAdicional", "Emprendimiento", {"valores.ambicion": 0.05}),
    ("etapa1", "proyectoAdicional", "Arte / música", {"personalidad.apertura_mental": 0.05}),
    ("etapa1", "proyectoAdicional", "Voluntariado", {"personalidad.empatia": 0.05}),
    ("etapa1", "proyectoAdicional", "Deporte", {"valores.aventura": 0.03}),
    ("etapa1", "siNoOcupTipo", "Algo completamente opuesto", {"personalidad.apertura_mental": 0.05, "valores.aventura": 0.03}),
    ("etapa1", "siNoOcupTipo", "Algo parecido", {"valores.ambicion": 0.05}),
    ("etapa2", "rutina", "Fluida", {"personalidad.apertura_mental": 0.05, "valores.estabilidad": 0.03}),
    ("etapa2", "planIdeal", "Salir a comer.", {"personalidad.introversion": -0.03}),
    ("etapa2", "planIdeal", "Ver una película.", {"personalidad.introversion": 0.03}),
    ("etapa2", "planIdeal", "Hacer alguna actividad física o deportiva.", {"valores.aventura": 0.05}),
    ("etapa2", "desconectarOpc", "Escuchar música", {"personalidad.sensibilidad_emocional": 0.03}),
    ("etapa2", "desconectarOpc", "Ver series o películas", {"personalidad.introversion": 0.03}),
    ("etapa2", "desconectarOpc", "Hacer ejercicio", {"valores.aventura": 0.05}),
    ("etapa2", "desconectarOpc", "Salir a caminar o tomar aire", {"personalidad.apertura_mental": 0.03}),
    ("etapa2", "desconectarOpc", "Estar con amigos/as", {"personalidad.introversion": -0.10}),
    ("etapa2", "desconectarOpc", "Estar con mi pareja o mi familia", {"valores.familia": 0.08, "personalidad.necesidad_afecto": 0.05}),
    ("etapa2", "desconectarOpc", "Dormir o descansar", {"personalidad.introversion": 0.03}),
    ("etapa2", "desconectarOpc", "Cocinar", {"valores.estabilidad": 0.03}),
    ("etapa2", "desconectarOpc", "Leer", {"personalidad.apertura_mental": 0.05, "personalidad.introversion": 0.03}),
    ("etapa2", "desconectarOpc", "Jugar videojuegos", {"personalidad.introversion": 0.05}),
    ("etapa2", "desconectarOpc", "Estar solo/a en silencio", {"personalidad.introversion": 0.12, "personalidad.independencia": 0.05}),
    ("etapa2", "desconectarOpc", "Navegar por el celular o las redes", {"personalidad.introversion": 0.03}),
    ("etapa4", "comportaInt", "Miro fijamente a la persona", {"personalidad.introversion": -0.08}),
    ("etapa5", "carinoPublic", "Ambos", {"personalidad.necesidad_afecto": 0.03}),
    ("etapa5", "enRelacion", "Reservado/a", {"personalidad.introversion": 0.08}),
    ("etapa5", "enRelacion", "Intenso/a", {"personalidad.sensibilidad_emocional": 0.08}),
    ("etapa5", "enRelacion", "Tranquilo/a", {"personalidad.sensibilidad_emocional": -0.05}),
    ("etapa5", "enRelacion", "Detallista", {"personalidad.empatia": 0.05}),
    ("etapa5", "enRelacion", "Observador/a", {"personalidad.introversion": 0.05}),
    ("etapa5", "enRelacion", "Romántico/a", {"personalidad.necesidad_afecto": 0.08}),
    ("etapa5", "pagoCita", "Dividimos la cuenta", {"personalidad.independencia": 0.03}),
    ("etapa6", "trabajoLejos", "Lo acepto", {"valores.ambicion": 0.10, "valores.familia": -0.05}),
    ("etapa6", "trabajoLejos", "Lo rechazo", {"valores.familia": 0.10}),
    ("etapa6", "trabajoLejos", "Lo hablo y decidimos juntos", {"personalidad.empatia": 0.05}),
    ("etapa6", "largoPlazo", "Casarnos", {"valores.familia": 0.05, "valores.estabilidad": 0.05}),
    ("etapa6", "largoPlazo", "Cada uno en su casa", {"personalidad.independencia": 0.10}),
    ("etapa6", "dineroPareja", "Cuentas separadas", {"personalidad.independencia": 0.05}),
    ("etapa6", "dineroPareja", "Todo compartido", {"valores.familia": 0.03}),
    ("etapa6", "vivirOtroPais", "Sí, es un objetivo", {"valores.aventura": 0.10}),
    ("etapa6", "vivirOtroPais", "No", {"valores.estabilidad": 0.05}),
    ("etapa6", "modeloRelacion", "Relación abierta", {"personalidad.independencia": 0.08}),
    ("etapa6", "modeloRelacion", "Poliamor", {"personalidad.independencia": 0.08, "personalidad.apertura_mental": 0.05}),
]

# Campos que describen preferencias sobre LA OTRA PERSONA, no rasgos propios.
# No se usan hoy en calcular_compatibilidad; quedan disponibles para un futuro
# prefiltro de matching.
CAMPOS_PREFERENCIA_PAREJA = [
    ("etapa3", "persEngancha"),
    ("etapa5", "similitud"), ("etapa5", "carinoIntens"),
    ("etapa6", "conexionPrimero"), ("etapa6", "gustaMueven"),
    ("etapa6", "atraeMas"), ("etapa6", "colorPelo"), ("etapa6", "estiloPelo"),
    ("etapa6", "alturaAtrae"), ("etapa6", "contextura"), ("etapa6", "outfitCrush"),
]

# Política y religión: no hay una correlación defendible con ningún rasgo de
# BASE_PERSONALIDAD/BASE_VALORES, así que en vez de inventar una regla numérica
# se guardan tal cual -- listas para un futuro eje de compatibilidad por
# creencias en vez de forzarlas en el modelo psicológico actual.
CAMPOS_CREENCIAS = [
    ("etapa6", "politicaImportancia"), ("etapa6", "politicaHablar"),
    ("etapa6", "religionImportancia"), ("etapa6", "religionCompartir"),
    # v4: además de cuánto les importa, dónde se ubica cada uno.
    ("etapa6", "politicaEje"), ("etapa6", "religion"), ("etapa6", "practicante"),
]

# Preguntas de texto libre -> se citan tal cual en el prompt, con una etiqueta corta.
CAMPOS_NOTAS = [
    ("etapa1", "diaPerfecto", "Un día perfecto para mí"),
    ("etapa1", "siNoOcup", "Si no hiciera lo que hago, haría"),
    ("etapa2", "tardeLibre", "En una tarde libre, sin obligaciones"),
    ("etapa2", "desconectar", "Lo que me ayuda a desconectar"),
    ("etapa2", "probarNuevo", "Algo nuevo que probaría"),
    ("etapa3", "cuestaMostrar", "Lo que me cuesta mostrar"),
    ("etapa3", "malinterp", "Lo que la gente suele malinterpretar de mí"),
    ("etapa3", "ansiedadSeg", "Qué me da ansiedad y qué me da seguridad sobre el futuro"),
    ("etapa6", "psi1", "Lo que aprendí de vínculos pasados"),
    ("etapa6", "psi3", "Cómo manejo soltar personas o idealizar relaciones"),
    ("etapa6", "psi4", "Patrones que se repiten en mi vida"),
    ("etapa6", "psi5", "Lo que más necesito escuchar y nunca me dijeron"),
    # Cuestionario v4
    ("etapa2", "hablarHoras", "Temas de los que podría hablar horas"),
    ("etapa5", "citaIdeal", "Mi primera cita ideal"),
    ("etapa6", "valorFamilia", "Un valor de mi familia que heredé y uno que no"),
    ("etapa7", "tratarBien", "Para mí tratar bien a alguien es"),
    ("etapa7", "cuandoEstasMal", "Cuando estoy mal, lo que necesito de la otra persona y lo que no"),
    ("etapa7", "teQuiere", "Sé que alguien me quiere de verdad cuando"),
    ("etapa7", "perdonPedir", "Cómo quiero que me pidan perdón y cómo pido perdón yo"),
    ("etapa7", "compromiso", "Compromiso para mí significa"),
    ("etapa7", "enamorarte", "Lo que cambia en mí cuando me enamoro"),
    ("etapa7", "saberAntes", "Lo que me gustaría que alguien supiera antes de salir conmigo"),
    ("etapa7", "amorDeTuVida", "Lo que le diría al amor de mi vida"),
    ("etapa7", "trabajandoDeVos", "Lo que estoy trabajando de mí ahora"),
    ("etapa7", "cambiarias", "Lo que cambiaría de mí si pudiera"),
    ("etapa7", "noCambiarias", "Lo que nunca cambiaría de mí"),
    ("etapa7", "sacoDeCasillas", "La última vez que algo me sacó de mis casillas con alguien cercano"),
    ("etapa7", "futuro5Texto", "Cómo me imagino en 5 años"),
]

_MAPA_PELEA = {
    "Digo lo que pienso aunque genere discusión": "prefiere confrontar directamente antes que evitar el tema",
    "Intento hablarlo con calma para resolverlo": "busca resolver hablando con calma, evita el griterío",
    "Me guardo cosas para evitar conflictos": "tiende a callarse para no generar conflicto",
    "Necesito tomar distancia antes de hablar": "necesita tiempo a solas antes de poder hablarlo",
}
_MAPA_MOLESTA = {
    "Lo hablo enseguida": "cuando algo le molesta lo dice en el momento",
    "Necesito tiempo primero": "necesita procesar antes de hablar de lo que le molesta",
    "Me alejo": "ante el malestar tiende a alejarse",
    "Exploto después": "acumula hasta que explota",
    "Actúo como si nada": "prefiere disimular que algo le molesta",
}
_MAPA_REACCION_CONFLICTO = {
    "Confronto directo, digo lo que pienso": "confronta directo y dice lo que piensa sin rodeos",
    "Trato de resolverlo hablando con calma": "prefiere resolver un conflicto hablando con calma",
    "Necesito tomar distancia antes de encarar el tema": "necesita tomar distancia antes de encarar un conflicto",
    "Prefiero evitarlo, no me gusta confrontar": "evita confrontar, no le gusta el conflicto directo",
    "Cedo para que no escale, aunque no esté de acuerdo": "tiende a ceder en un conflicto aunque no esté de acuerdo, para que no escale",
}
_MAPA_MOLESTA_RELACION = {
    "Que no cumplan lo que prometen": "le molesta mucho que no cumplan lo que prometen, valora la palabra dada",
    "La falta de comunicación": "le pesa la falta de comunicación, necesita que le cuenten las cosas",
    "Los celos o el control excesivo": "no tolera los celos ni el control excesivo, valora mucho su independencia",
    "La indiferencia o la frialdad": "le afecta la indiferencia o la frialdad, necesita sentir interés real",
    "Que no respeten mi tiempo o mi espacio": "necesita que le respeten su tiempo y su espacio propio",
}


def _clip01(x):
    return max(0.0, min(1.0, x))


def _seleccion(datos_etapa, campo):
    valor = datos_etapa.get(campo)
    if not valor:
        return []
    return valor if isinstance(valor, list) else [valor]


def _reglas_por_campo(reglas):
    # La etapa de cada regla queda como referencia de dónde está la pregunta,
    # pero se lee por campo (ver respuestas_planas).
    agrupadas = {}
    for _etapa, campo, respuesta_esperada, cambios in reglas:
        agrupadas.setdefault(campo, []).append((respuesta_esperada, cambios))
    return agrupadas


def _cambios_promediados(reglas_campo, seleccionadas):
    """Muchas preguntas que antes eran de una sola respuesta pasaron a
    multi-select (para no forzar a elegir un solo estereotipo) -- pero si
    cada opción marcada suma su delta completo, marcar 3-4 opciones en una
    sola pregunta mueve la personalidad tanto como responder 3-4 preguntas
    distintas, y varios rasgos terminan cambiando de golpe por una sola
    pregunta. Promediando entre las opciones marcadas, el efecto total de
    ESA pregunta se mantiene parecido sin importar cuántas opciones se
    hayan elegido -- elegir una sola sigue funcionando exactamente igual
    que antes (n=1, sin cambios)."""
    coincidencias = [
        cambios for respuesta_esperada, cambios in reglas_campo
        if respuesta_esperada.strip().casefold() in seleccionadas
    ]
    if not coincidencias:
        return None
    n = len(coincidencias)
    resultado = {}
    for cambios in coincidencias:
        for ruta, delta in cambios.items():
            resultado[ruta] = resultado.get(ruta, 0.0) + delta / n
    return resultado


def _aplicar_reglas(numerico, plano, reglas):
    for campo, reglas_campo in _reglas_por_campo(reglas).items():
        seleccionadas = {str(v).strip().casefold() for v in _seleccion(plano, campo)}
        cambios = _cambios_promediados(reglas_campo, seleccionadas)
        if cambios is None:
            continue
        for ruta, delta in cambios.items():
            grupo, clave = ruta.split(".")
            numerico[grupo][clave] = numerico[grupo].get(clave, 0.5) + delta


def _construir_pesos_compatibilidad(plano):
    pesos = dict(PESOS_DEFAULT)
    for campo, reglas_campo in _reglas_por_campo(REGLAS_PESOS).items():
        seleccionadas = {str(v).strip().casefold() for v in _seleccion(plano, campo)}
        cambios = _cambios_promediados(reglas_campo, seleccionadas)
        if cambios is None:
            continue
        for eje, delta in cambios.items():
            pesos[eje] += delta
    for puesto, opcion in enumerate(_seleccion(plano, "prioridadCompatibilidad")):
        eje = PRIORIDAD_EJE.get(str(opcion).strip())
        if eje and puesto < len(PRIORIDAD_POR_PUESTO):
            pesos[eje] += PRIORIDAD_POR_PUESTO[puesto]
    total = sum(pesos.values()) or 1.0
    return {eje: round(v / total, 3) for eje, v in pesos.items()}


def _construir_ubicacion(e1):
    """lat/lng vienen del botón "Usar mi ubicación" del onboarding (geolocalización
    del navegador) -- es opcional, así que si no están no se arma nada acá.
    Se usa para calcular distancia_km entre perfiles (ver
    geolocalizacion.distancia_entre_perfiles), que es lo que ordena la cola
    de parejas pendientes en main.buscar_parejas_pendientes."""
    try:
        lat = float(e1.get("lat"))
        lng = float(e1.get("lng"))
    except (TypeError, ValueError):
        return None
    return {"lat": lat, "lng": lng}


def _construir_edad_int(valor):
    valor = str(valor or "").strip()
    return int(valor) if valor.isdigit() else None


def _construir_rango_edad_busco(e1):
    """Rango de edad que la persona busca en un match -- lo usa
    compatibilidad.compatible_por_edad() para filtrar candidatos (con un
    margen de tolerancia y un piso de 18 años que nunca se cruza). Si no
    puso min y/o max, esa punta queda en None -- compatible_por_edad() lo
    trata como "sin preferencia" en esa punta, no como "rechaza todo"."""
    minimo = _construir_edad_int(e1.get("edadMinBusco"))
    maximo = _construir_edad_int(e1.get("edadMaxBusco"))
    if minimo is None and maximo is None:
        return None
    return {"min": minimo, "max": maximo}


def _con_otro(e1, campo, campo_otro):
    """Igual que el manejo de "Otro" en orientación/género: si eligió
    "Otro" en un pill, usa lo que escribió a mano en vez del string "Otro"
    literal -- si no lo completó, se queda en "Otro"."""
    valor = e1.get(campo, "")
    if valor == "Otro":
        return (e1.get(campo_otro) or "").strip() or "Otro"
    return valor


def _lugar(valor):
    """Dónde estudia / dónde trabaja: texto libre, una sola línea. No se suma
    a perfil.profesion (lo que lee el gemelo) para no empujarlo a contar el
    lugar de trabajo, que el prompt le prohíbe compartir."""
    return " ".join(str(valor or "").split())[:80]


def _construir_situacion(e1):
    """Arma un texto natural para el prompt (perfil.profesion) a partir de
    "¿cuál es tu situación actual?" + las preguntas condicionales que
    dispara (nivel de estudio si estudia, área si trabaja) + el proyecto
    adicional -- antes esto era un solo campo de texto libre (ocupacion),
    ahora son varias preguntas de opciones (ver gemelo-setup.html)."""

    situacion = e1.get("situacion", "")
    if situacion == "Trabajo en relación de dependencia":
        situacion = "Trabajo"
    nivel = _con_otro(e1, "nivelEstudio", "nivelEstudioOtro")
    area = _con_otro(e1, "areaTrabajo", "areaTrabajoOtro")
    proyecto = _con_otro(e1, "proyectoAdicional", "proyectoAdicionalOtro")
    carrera = _lugar(e1.get("carreraEstudio"))

    partes = []
    if situacion and situacion != "Prefiero no decirlo":
        partes.append(situacion)
    if nivel:
        partes.append(f"nivel: {nivel}")
    if carrera:
        partes.append(f"estudia: {carrera}")
    if area:
        partes.append(f"área: {area}")
    if proyecto and proyecto != "Ninguno":
        partes.append(f"además: {proyecto}")

    return " · ".join(partes)


def _construir_identidad(e1):
    # Si eligió "Otro" en orientación o género, usamos lo que escribió a mano
    # como el valor real en vez de guardar el string "Otro" literal -- si no
    # lo completó, se queda en "Otro".
    orientacion = e1.get("orientacion", "")
    if orientacion == "Otro":
        orientacion = (e1.get("orientacionOtro") or "").strip() or "Otro"

    genero = e1.get("generoIdentidad", "")
    if genero == "Otro":
        genero = (e1.get("generoIdentidadOtro") or "").strip() or "Otro"

    return {
        "nombre": e1.get("nombre") or e1.get("apodo") or "Usuario",
        "apodo": e1.get("apodo", ""),
        "edad": _construir_edad_int(e1.get("edad")),
        "rango_edad_busco": _construir_rango_edad_busco(e1),
        "ciudad": e1.get("ciudad", ""),
        "ubicacion": _construir_ubicacion(e1),
        "profesion": _construir_situacion(e1),
        "estudia_carrera": _lugar(e1.get("carreraEstudio")),
        "estudia_en": _lugar(e1.get("dondeEstudia")),
        "trabaja_en": _lugar(e1.get("dondeTrabaja")),
        "area_trabajo": _con_otro(e1, "areaTrabajo", "areaTrabajoOtro") if e1.get("areaTrabajo") else "",
        "convivencia": e1.get("convivo", ""),
        "signo": e1.get("signo", ""),
        "genero": genero,
        "orientacion": orientacion,
        # Obligatoria desde el cuestionario v4. Filtra en
        # compatibilidad.compatible_por_busco.
        "busco": e1.get("busco", ""),
    }


def _categorizar_intereses(e2):
    """Igual que _construir_intereses pero agrupado por categoría, para
    mostrarle al gemelo qué tipo de interés es cada uno (no solo la lista
    plana) -- ej. "River Plate" como equipo_futbol, no como un interés
    genérico más. Solo para el prompt (generar_prompt_gemelo); el matching
    real sigue usando la lista plana (perfil.intereses)."""
    categorias = {}

    musical = [e2["artista"]] if e2.get("artista") else []
    musical += _seleccion(e2, "genero")
    if musical:
        categorias["gustos_musicales"] = musical

    if e2.get("serie"):
        categorias["series"] = [e2["serie"]]

    deporte = (e2.get("deporte") or "").strip()
    if deporte and deporte.casefold() not in ("no hago", "no", "ninguno"):
        categorias["deporte"] = [deporte]

    if e2.get("equipo"):
        categorias["equipo_futbol"] = [e2["equipo"]]

    if e2.get("estetica"):
        categorias["estilo_ropa"] = [e2["estetica"]]

    elegidos = [str(i) for i in _seleccion(e2, "intereses") if str(i).strip()]
    if elegidos:
        categorias["intereses_elegidos"] = elegidos
    temas = _temas_hablar_horas(e2)
    if temas:
        categorias["podria_hablar_horas_de"] = temas

    return categorias


def _construir_intereses(e1, e2):
    # v4: el catálogo (ordenado por importancia) y los temas de los que podría
    # hablar horas. Lo de abajo son las preguntas del cuestionario viejo.
    intereses = [str(i).strip() for i in _seleccion(e2, "intereses")]
    intereses += _temas_hablar_horas(e2)
    if e2.get("artista"):
        intereses.append(e2["artista"])
    intereses += _seleccion(e2, "genero")
    if e2.get("serie"):
        intereses.append(e2["serie"])
    deporte = (e2.get("deporte") or "").strip()
    if deporte and deporte.casefold() not in ("no hago", "no", "ninguno"):
        intereses.append(deporte)
    if e2.get("equipo"):
        intereses.append(e2["equipo"])
    if e2.get("estetica"):
        intereses.append(e2["estetica"])

    vistos, limpio = set(), []
    for i in intereses:
        i = str(i).strip()
        if i and i.casefold() not in vistos:
            vistos.add(i.casefold())
            limpio.append(i)
    return limpio


def _construir_estilo_chat(e3, e4):
    coqueteo = (e4.get("coqueteo") or "").strip()
    decision = (e3.get("decision") or "").strip()
    como_soy = _seleccion(e3, "comoSoy")
    return {
        "usa_humor": "Divertido/a" in como_soy or "Espontáneo/a" in como_soy,
        "coqueto": coqueteo in ("Directo/a, lo dejo claro", "Indirecto/a, por actitudes", "Primero espero señales"),
        "analitico": decision == "La pienso un montón, analizo pros y contras",
    }


def _construir_hijos(e3):
    """De etapa3: si ya tiene hijos (hijosFuturo == "Ya tengo") y qué tan
    dispuesta está a salir con alguien que ya los tiene (hijosAjenos) --
    antes esto solo alimentaba el valor numérico "familia", ahora también
    queda como dato crudo para que compatibilidad.compatible_por_hijos()
    pueda usarlo como filtro real: si alguien dijo que le incomodaría salir
    con alguien que ya tiene hijos, no se lo empareja con alguien que sí
    tiene, y viceversa."""
    return {
        "tiene_hijos": e3.get("hijosFuturo") == "Ya tengo" or e3.get("convivo") == "Con mi(s) hijo/a(s)",
        "tolerancia_hijos": e3.get("hijosAjenos", ""),
        # Postura cruda ("Sí"/"No"/"Ya tengo") -- tiene_hijos arriba solo
        # captura el caso "Ya tengo", perdiendo la distinción querer/no
        # querer. Sin esto, generar_prompt_gemelo no tenía ningún dato
        # concreto para que la simulación hablara de si quieren hijos o no
        # -- solo el número abstracto de valores.familia, insuficiente para
        # tocar el tema sin inventar.
        "postura_hijos": e3.get("hijosFuturo", ""),
    }


def _construir_fisico_propio(e6):
    """Autodescripción física real (etapa6, sección "Sobre tu físico") --
    distinto de preferencias_pareja (qué tipo físico ATRAE), esto es sobre
    uno/a mismo/a. compatibilidad.compatibilidad_fisica lo usa para chequear
    si el físico real de cada uno coincide con lo que el otro dijo que le
    atrae -- antes esas preferencias no tenían con qué compararse."""
    return {
        "colorPelo": e6.get("colorPeloPropio", ""),
        "estiloPelo": e6.get("estiloPeloPropio", ""),
        "altura_cm": _construir_edad_int(e6.get("alturaPropia")),
        "contextura": e6.get("contexturaPropia", ""),
    }


def _construir_conflictos(e4, no_tolera=None):
    pelea = (e4.get("pelea") or "").strip()
    molesta = (e4.get("cuandoMolesta") or "").strip()
    reaccion_conflicto = (e4.get("reaccionConflicto") or "").strip()
    molesta_relacion = (e4.get("molestaRelacion") or "").strip()
    conflictos = {}
    if pelea in _MAPA_PELEA:
        conflictos["peleas"] = _MAPA_PELEA[pelea]
    if molesta in _MAPA_MOLESTA:
        conflictos["cuando_le_molesta_algo"] = _MAPA_MOLESTA[molesta]
    if reaccion_conflicto in _MAPA_REACCION_CONFLICTO:
        conflictos["reaccion_ante_conflicto"] = _MAPA_REACCION_CONFLICTO[reaccion_conflicto]
    if molesta_relacion in _MAPA_MOLESTA_RELACION:
        conflictos["que_le_molesta_en_relacion"] = _MAPA_MOLESTA_RELACION[molesta_relacion]
    if no_tolera and not molesta_relacion:
        conflictos["que_no_tolera"] = "no tolera en una relación: " + ", ".join(no_tolera).lower()
    return conflictos


def _construir_notas(plano):
    notas = []
    for _etapa, campo, etiqueta in CAMPOS_NOTAS:
        texto = str(plano.get(campo) or "").strip()
        if texto:
            notas.append(f"{etiqueta}: {texto}")
    return notas


def _construir_preferencias_pareja(plano):
    prefs = {}
    for _etapa, campo in CAMPOS_PREFERENCIA_PAREJA:
        valor = plano.get(campo)
        if valor:
            prefs[campo] = valor
    return prefs


# Traduce atraeMas/persEngancha a un objetivo NUMÉRICO por rasgo (misma
# escala 0.0-1.0 y misma clave que BASE_PERSONALIDAD), para poder comparar
# contra la personalidad real del candidato en compatibilidad_preferencias_
# unidireccional. Son valores objetivo, no deltas.
MAPA_PREFERENCIAS_PERSONALIDAD = [
    ("etapa6", "atraeMas", "Seguro/a", {"independencia": 0.75, "tolerancia_conflicto": 0.75}),
    ("etapa6", "atraeMas", "Sensible", {"sensibilidad_emocional": 0.8, "empatia": 0.8}),
    ("etapa6", "atraeMas", "Inteligente", {"apertura_mental": 0.85}),
    ("etapa6", "atraeMas", "Creativo/a", {"apertura_mental": 0.85}),
    ("etapa6", "atraeMas", "Tranquilo/a", {"introversion": 0.65, "sensibilidad_emocional": 0.3}),
    ("etapa6", "atraeMas", "Intenso/a", {"introversion": 0.2, "sensibilidad_emocional": 0.8}),
    ("etapa6", "atraeMas", "Misterioso/a", {"introversion": 0.75}),
    ("etapa6", "atraeMas", "Divertido/a", {"introversion": 0.2, "sarcasmo": 0.65}),
    ("etapa6", "atraeMas", "Artístico/a", {"apertura_mental": 0.8}),
    ("etapa3", "persEngancha", "Súper expresiva, habladora y con mucha onda", {"introversion": 0.15}),
    ("etapa3", "persEngancha", "Tranquila, que sabe escuchar y transmite paz", {"introversion": 0.55, "empatia": 0.75}),
    ("etapa3", "persEngancha", "Intensa o hiperactiva", {"introversion": 0.15, "sensibilidad_emocional": 0.7}),
    ("etapa3", "persEngancha", "Muy cerrada, de las que cuesta remarles la conversación", {"introversion": 0.85}),
    ("etapa3", "persEngancha", "Divertida, con humor, que me hace reír", {"sarcasmo": 0.7, "introversion": 0.3}),
    ("etapa3", "persEngancha", "Curiosa, con ganas de aprender y probar cosas nuevas", {"apertura_mental": 0.85}),
    ("etapa3", "persEngancha", "Aventurera, siempre con ganas de hacer planes", {"apertura_mental": 0.75, "introversion": 0.3}),
    ("etapa3", "persEngancha", "Cariñosa y demostrativa", {"necesidad_afecto": 0.75, "empatia": 0.7}),
    ("etapa3", "persEngancha", "Segura de sí misma, con las cosas claras", {"independencia": 0.7, "tolerancia_conflicto": 0.7}),
    ("etapa3", "persEngancha", "Creativa y artística", {"apertura_mental": 0.85}),
    ("etapa3", "persEngancha", "Reflexiva y profunda, de charlas largas", {"apertura_mental": 0.75, "introversion": 0.6}),
    ("etapa3", "persEngancha", "Independiente, con su propia vida", {"independencia": 0.8}),
    ("etapa3", "persEngancha", "Ambiciosa, con metas claras", {"ambicion": 0.8}),
    ("etapa3", "persEngancha", "Romántica y soñadora", {"sensibilidad_emocional": 0.7, "necesidad_afecto": 0.7}),
    ("etapa3", "persEngancha", "Estructurada y concreta", {"apertura_mental": 0.35, "independencia": 0.6}),
]

# Cada green/red flag del mini-juego (etapa5, ver FLAGS_JUEGO más abajo)
# también implica algo sobre qué rasgo se busca en una pareja -- votarlo
# GREEN empuja el objetivo hacia el valor de acá; votarlo RED empuja hacia
# el opuesto (1 - ese valor). Índice = posición en FLAGS_JUEGO.
MAPA_FLAGS_RASGOS = [
    {"necesidad_afecto": 0.75},                          # 0  Te escribe todos los días sin que se lo pidas
    {"necesidad_afecto": 0.7, "independencia": 0.2},     # 1  Se pone celoso/a si salís con amigos/as
    {"empatia": 0.8},                                    # 2  Pregunta «¿cómo te sentís?» todo el tiempo
    {"empatia": 0.25},                                   # 3  Le cuesta preguntar cómo estás si no se lo decís vos
    {"sarcasmo": 0.75},                                  # 4  Usa el chiste para todo, hasta en los momentos serios
    {"sarcasmo": 0.2},                                   # 5  Se toma todo muy en serio, casi no bromea
    {"apertura_mental": 0.8},                            # 6  Se prende con cualquier plan random de último momento
    {"apertura_mental": 0.25},                           # 7  Prefiere tener todo planeado con anticipación
    {"sensibilidad_emocional": 0.8},                     # 8  Llora o se emociona fácil con pelis o canciones
    {"sensibilidad_emocional": 0.25, "introversion": 0.6}, # 9  Es difícil saber qué le pasa por dentro
    {"introversion": 0.75},                              # 10 Prefiere un plan tranquilo en casa antes que salir de fiesta
    {"independencia": 0.25, "necesidad_afecto": 0.55},   # 11 Necesita hablar las cosas con alguien para procesarlas
    {"independencia": 0.8},                              # 12 Prefiere resolver todo solo/a antes que pedir ayuda
    {"ambicion": 0.8},                                   # 13 Prioriza el estudio o el trabajo por encima de casi todo
    {"tolerancia_conflicto": 0.8},                       # 14 Nunca baja los brazos en una discusión, aunque se dé cuenta de que no tiene razón
    {"tolerancia_conflicto": 0.2},                       # 15 Prefiere evitar el conflicto antes que discutir
]


def _construir_preferencias_pareja_personalidad(plano):
    """Objetivo de personalidad para una pareja, combinando atraeMas/
    persEngancha y los green/red flags -- si varias señales tocan el mismo
    rasgo, se promedian en vez de que la última pise a las anteriores."""
    acumulado = {}

    def _sumar(rasgos):
        for rasgo, valor in rasgos.items():
            acumulado.setdefault(rasgo, []).append(valor)

    for _etapa, campo, respuesta_esperada, rasgos in MAPA_PREFERENCIAS_PERSONALIDAD:
        seleccionadas = {str(v).strip().casefold() for v in _seleccion(plano, campo)}
        if respuesta_esperada.strip().casefold() in seleccionadas:
            _sumar(rasgos)

    flags = plano.get("flags")
    if isinstance(flags, dict):
        for indice, voto in flags.items():
            if voto not in ("green", "red"):
                continue
            try:
                rasgos_flag = MAPA_FLAGS_RASGOS[int(indice)]
            except (ValueError, IndexError, TypeError):
                continue
            _sumar({r: (v if voto == "green" else round(1 - v, 2)) for r, v in rasgos_flag.items()})

    return {rasgo: round(sum(vals) / len(vals), 2) for rasgo, vals in acumulado.items()}


def _construir_creencias(plano):
    creencias = {}
    for _etapa, campo in CAMPOS_CREENCIAS:
        valor = plano.get(campo)
        if valor:
            creencias[campo] = valor
    return creencias


# Mismo orden y mismo texto que la constante FLAGS de gemelo-setup.html --
# el juego solo guarda {índice: "green"|"red"} en Firestore, así que hace
# falta esta copia acá para poder traducir cada índice de vuelta a qué
# comportamiento representa. Si se edita una de las dos hay que editar la
# otra.
FLAGS_JUEGO = [
    "Te escribe todos los días sin que se lo pidas",
    "Se pone celoso/a si salís con amigos/as",
    "Pregunta «¿cómo te sentís?» todo el tiempo",
    "Le cuesta preguntar cómo estás si no se lo decís vos",
    "Usa el chiste para todo, hasta en los momentos serios",
    "Se toma todo muy en serio, casi no bromea",
    "Se prende con cualquier plan random de último momento",
    "Prefiere tener todo planeado con anticipación",
    "Llora o se emociona fácil con pelis o canciones",
    "Es difícil saber qué le pasa por dentro",
    "Prefiere un plan tranquilo en casa antes que salir de fiesta",
    "Necesita hablar las cosas con alguien para procesarlas",
    "Prefiere resolver todo solo/a antes que pedir ayuda",
    "Prioriza el estudio o el trabajo por encima de casi todo",
    "Nunca baja los brazos en una discusión, aunque se dé cuenta de que no tiene razón",
    "Prefiere evitar el conflicto antes que discutir",
]


def _resumir_flags(e5):
    # e5 puede ser la etapa 5 o las respuestas aplanadas: las dos tienen "flags".
    """Además del conteo (para mostrar "marcaste X green flags"), guarda el
    TEXTO de cada comportamiento marcado green/red -- antes solo se
    contaba, así que el gemelo nunca podía saber CUÁLES eran esos green/red
    flags, solo cuántos había de cada uno. Ver generar_prompt_gemelo
    (simulador.py), que ahora sí usa green_textos/red_textos."""
    flags = e5.get("flags")
    if not isinstance(flags, dict) or not flags:
        return {"green": 0, "red": 0, "total": 0, "green_textos": [], "red_textos": []}

    def _textos(votos_filtrados):
        textos = []
        for indice in votos_filtrados:
            try:
                textos.append(FLAGS_JUEGO[int(indice)])
            except (ValueError, IndexError, TypeError):
                continue
        return textos

    indices_verdes = [i for i, v in flags.items() if v == "green"]
    indices_rojos = [i for i, v in flags.items() if v == "red"]

    return {
        "green": len(indices_verdes),
        "red": len(indices_rojos),
        "total": len(flags),
        "green_textos": _textos(indices_verdes),
        "red_textos": _textos(indices_rojos),
    }


# ── Cuestionario v4: escalas de 1 a 5 ──

def _escala(valor):
    """1..5 -> 0.0..1.0, o None si no está respondida."""
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    if not 1 <= n <= 5:
        return None
    return (n - 1) / 4


def _promedio(valores):
    valores = [v for v in valores if v is not None]
    return sum(valores) / len(valores) if valores else None


def _big_five(plano):
    """Promedio por dominio (E, A, C, ES, I), con los ítems invertidos
    puntuados al revés. Solo los dominios con al menos un ítem respondido."""
    por_dominio = {}
    for campo, dominio, invertido, _corta in BIG_FIVE:
        v = _escala(plano.get(campo))
        if v is None:
            continue
        por_dominio.setdefault(dominio, []).append(1 - v if invertido else v)
    return {d: round(sum(vs) / len(vs), 2) for d, vs in por_dominio.items()}


def _apego(plano):
    dims = {}
    for campo, dim in APEGO:
        v = _escala(plano.get(campo))
        if v is not None:
            dims.setdefault(dim, []).append(v)
    return {d: round(sum(vs) / len(vs), 2) for d, vs in dims.items()}


def _mezclar(actual, objetivo, peso):
    if objetivo is None:
        return actual
    return actual * (1 - peso) + objetivo * peso


def _aplicar_escalas(personalidad, valores, plano):
    """Las escalas son la medida más directa que hay de cada rasgo, así que
    pesan más que las reglas de las preguntas de opciones, pero no las
    reemplazan: lo demás que respondió sigue moviendo el rasgo."""
    bf = _big_five(plano)
    if "E" in bf:
        personalidad["introversion"] = _mezclar(personalidad["introversion"], 1 - bf["E"], 0.6)
    if "A" in bf:
        personalidad["empatia"] = _mezclar(personalidad["empatia"], bf["A"], 0.6)
    if "I" in bf:
        personalidad["apertura_mental"] = _mezclar(personalidad["apertura_mental"], bf["I"], 0.6)
    if "ES" in bf:
        personalidad["sensibilidad_emocional"] = _mezclar(personalidad["sensibilidad_emocional"], 1 - bf["ES"], 0.6)
    if "C" in bf:
        valores["estabilidad"] = _mezclar(valores["estabilidad"], bf["C"], 0.3)

    ap = _apego(plano)
    ansiedad, evitacion = ap.get("ansiedad"), ap.get("evitacion")
    if ansiedad is not None or evitacion is not None:
        a = 0.5 if ansiedad is None else ansiedad
        e = 0.5 if evitacion is None else evitacion
        personalidad["necesidad_afecto"] = _mezclar(personalidad["necesidad_afecto"], _clip01(0.5 + 0.5 * (a - e)), 0.4)
    if evitacion is not None:
        personalidad["independencia"] = _mezclar(personalidad["independencia"], evitacion, 0.3)
    if ansiedad is not None:
        personalidad["sensibilidad_emocional"] = _mezclar(personalidad["sensibilidad_emocional"], ansiedad, 0.2)

    humor = _promedio([_escala(plano.get(c)) for c in HUMOR])
    if humor is not None:
        personalidad["sarcasmo"] = _mezclar(personalidad["sarcasmo"], humor, 0.5)

    for campo, clave, _obl in VALORES_EXPLICITOS:
        v = _escala(plano.get(campo))
        if v is None:
            continue
        if clave in valores:
            # Las 4 que ya existían se infieren de otras respuestas; la
            # pregunta directa pesa más.
            valores[clave] = _mezclar(valores[clave], v, 0.6)
        else:
            valores[clave] = v
    libertad = _escala(plano.get("valLibertad"))
    if libertad is not None:
        personalidad["independencia"] = _mezclar(personalidad["independencia"], libertad, 0.2)

    return bf, ap, humor


# ── Cuestionario v4: datos concretos ──

# Opciones viejas de "qué te molesta" / "qué es inaceptable" con su
# equivalente en "¿Qué no tolerás en una relación?".
_NO_TOLERA_DESDE_INACEPTABLE = {
    "Que me falte el respeto": "La falta de respeto",
    "Que me mienta o me oculte cosas": "Las mentiras o que me oculten cosas",
    "Que minimice lo que siento": "Que minimicen lo que siento",
    "Que me grite o se vuelva agresivo/a": "Los gritos, insultos o la agresividad",
    "Que no escuche mi punto de vista": "Que no escuchen mi punto de vista",
}


def _no_tolera(plano):
    """Lista de lo que no tolera. Con el cuestionario viejo se arma desde
    "¿Qué es lo que más te molesta?" y "¿Qué es inaceptable en una
    discusión?", que la v4 unificó en esta pregunta."""
    lista = []
    for v in _seleccion(plano, "noTolera"):
        if v == "Otra (texto libre)" or v == "Otra":
            otro = str(plano.get("noToleraOtro") or "").strip()
            if otro:
                lista.append(otro[:80])
        else:
            lista.append(v)
    if lista:
        return lista
    viejo = plano.get("molestaRelacion")
    if viejo:
        lista.append(viejo)
    for v in _seleccion(plano, "inaceptable"):
        nuevo = _NO_TOLERA_DESDE_INACEPTABLE.get(v, v)
        if nuevo not in lista:
            lista.append(nuevo)
    return lista


def _lista_con_otro(plano, campo, campo_otro):
    lista = []
    for v in _seleccion(plano, campo):
        if v in ("Otro", "Otra"):
            otro = str(plano.get(campo_otro) or "").strip()
            if otro:
                lista.append(otro[:80])
        else:
            lista.append(v)
    return lista


def _numero_eje_politico(valor):
    texto = str(valor or "").strip()
    return int(texto[0]) if texto[:1].isdigit() else None


def _estilo_vida(plano):
    """Respuestas que se comparan entre los dos en el eje de valores
    (compatibilidad.compatibilidad_estilo_vida)."""
    campos = ("fuma", "alcohol", "mascotas", "pagoCita", "trabajoLejos", "largoPlazo",
              "dineroPareja", "vivirOtroPais", "infidelidad", "familiaEnPareja")
    datos = {c: plano.get(c) for c in campos if _tiene_valor(plano.get(c))}
    mentir = _escala(plano.get("mentirValido"))
    if mentir is not None:
        datos["mentirValido"] = mentir
    return datos


# (campo, etiqueta) de las respuestas de opciones que van tal cual al gemelo,
# para que en las charlas pueda usar el dato real en vez de inventarlo.
DATOS_VIDA = [
    ("busco", "qué busca ahora"),
    ("modeloRelacion", "modelo de relación"),
    ("fuma", "fuma"),
    ("queFuma", "qué fuma"),
    ("alcohol", "alcohol"),
    ("mascotas", "mascotas"),
    ("siNoOcupTipo", "si no hubiese elegido lo que hace, haría"),
    ("rutina", "su rutina suele ser"),
    ("planIdeal", "plan para una tarde libre"),
    ("impactoEmoc", "cuando se entera de algo malo"),
    ("causaAnsiedad", "le genera ansiedad"),
    ("familiaEnPareja", "familia en la pareja"),
    ("velocResp", "responde mensajes"),
    ("demostrar", "demuestra cariño con"),
    ("pedirAlgo", "pedir lo que necesita"),
    ("comportaInt", "con alguien que le interesa"),
    ("necesitasVinc", "se siente acompañado/a con"),
    ("veloc", "al conocer a alguien prefiere"),
    ("profConv", "en una primera charla"),
    ("pagoCita", "la primera cita la pagarían"),
    ("carinoPublic", "cariño en pareja"),
    ("enRelacion", "en una relación es"),
    ("conexionPrimero", "conexión que busca primero"),
    ("persEngancha", "personalidad que le engancha"),
    ("trabajoLejos", "si le ofrecen un trabajo mejor lejos de su familia y pareja"),
    ("largoPlazo", "a largo plazo espera"),
    ("infidelidad", "considera infidelidad"),
    ("dineroPareja", "dinero en pareja"),
    ("vivirOtroPais", "vivir en otro país"),
    ("perdonar", "le cuesta más"),
]

_NIVEL_ESCALA = ((0.25, "bajo"), (0.45, "medio-bajo"), (0.65, "medio"), (0.85, "medio-alto"))


def _nivel(v):
    for tope, texto in _NIVEL_ESCALA:
        if v < tope:
            return texto
    return "alto"


def _datos_vida(plano, no_tolera, bf, ap, humor, valores_explicitos):
    datos = {}
    for campo, etiqueta in DATOS_VIDA:
        valor = plano.get(campo)
        if not _tiene_valor(valor):
            continue
        datos[etiqueta] = ", ".join(map(str, valor)) if isinstance(valor, list) else str(valor)
    desconectar = _lista_con_otro(plano, "desconectarOpc", "desconectarOtro")
    if desconectar:
        datos["para desconectar"] = ", ".join(desconectar)
    if no_tolera:
        datos["no tolera en una relación"] = ", ".join(no_tolera)
    mentir = plano.get("mentirValido")
    if _escala(mentir) is not None:
        datos["mentir para no lastimar es válido (1 nada de acuerdo, 5 totalmente)"] = str(mentir)
    similitud = plano.get("similitud5")
    if _escala(similitud) is not None:
        datos["le atraen personas parecidas a sí (1 a 5)"] = str(similitud)
    if "C" in bf:
        datos["responsabilidad y orden"] = _nivel(bf["C"])
    if "ansiedad" in ap:
        datos["miedo a no ser querido/a en pareja"] = _nivel(ap["ansiedad"])
    if "evitacion" in ap:
        datos["incomodidad con la cercanía"] = _nivel(ap["evitacion"])
    if humor is not None:
        datos["usa el humor"] = _nivel(humor)
    importantes = [k.replace("_", " ") for k, v in valores_explicitos.items() if v >= 0.99]
    if importantes:
        datos["valores muy importantes para su vida"] = ", ".join(importantes)
    return datos


def _temas_hablar_horas(plano):
    """"¿De qué podrías hablar horas?" (hasta 3 temas): se suman como
    intereses para que entren al puntaje y a los temas de las charlas."""
    texto = str(plano.get("hablarHoras") or "")
    partes = []
    for trozo in texto.replace(" y ", ",").replace(";", ",").replace("\n", ",").split(","):
        t = " ".join(trozo.split()).strip(" .")
        if 2 <= len(t) <= 40:
            partes.append(t[0].upper() + t[1:])
    return partes[:3]


def construir_perfil_gemelo(respuestas_raw):
    """Toma el doc completo de usuarios/{uid}/gemelo_setup/data y devuelve el
    perfil normalizado. Sirve igual para el cuestionario viejo (etapa1..8) y
    para el v4 (etapa1..9), porque lee las respuestas aplanadas.

    "Hablá como vos" (etapa 7 en el viejo, 8 en el v4) NO se procesa acá:
    esta función es pura (sin llamadas al modelo) para poder probarla sin
    red. El análisis de estilo lo hace main._aplicar_estilo_desde_onboarding."""
    plano = respuestas_planas(respuestas_raw)

    personalidad = {k: 0.5 for k in BASE_PERSONALIDAD}
    valores = {k: 0.5 for k in BASE_VALORES}
    numerico = {"personalidad": personalidad, "valores": valores}

    _aplicar_reglas(numerico, plano, REGLAS_NUMERICAS)
    for grupo in numerico.values():
        for clave in grupo:
            grupo[clave] = _clip01(grupo[clave])

    bf, ap, humor = _aplicar_escalas(personalidad, valores, plano)

    for grupo in numerico.values():
        for clave in grupo:
            grupo[clave] = round(_clip01(grupo[clave]), 2)

    # La ambición aparece en dos secciones del prompt (rasgo de personalidad y
    # valor personal); es el mismo impulso visto desde dos ángulos, no se
    # recalcula dos veces para no generar contradicciones.
    personalidad["ambicion"] = valores["ambicion"]

    intereses = _construir_intereses(plano, plano)
    no_tolera = _no_tolera(plano)
    valores_explicitos = {k: v for k, v in valores.items() if k not in BASE_VALORES}
    estilo_chat = _construir_estilo_chat(plano, plano)
    if humor is not None and humor >= 0.65:
        estilo_chat["usa_humor"] = True

    similitud = plano.get("similitud5")
    if _escala(similitud) is None:
        viejo = plano.get("similitud")
        similitud = {"Muy parecido/a a vos": 5, "Completamente diferente": 1}.get(viejo)
    else:
        similitud = int(float(similitud))

    catalogo = [str(i) for i in _seleccion(plano, "intereses") if str(i).strip()]

    perfil = {
        **_construir_identidad(plano),
        **_construir_hijos(plano),
        # "intereses"/"intereses_onboarding" empiezan iguales acá, pero
        # main.generar_gemelo_ahora es quien los mantiene en cada
        # regeneración: combina esto con lo acumulado aparte (elegido a mano
        # en perfil.html o aprendido de chats). "intereses_slots" es SOLO lo
        # que sale del cuestionario, y es la referencia para saber qué
        # reemplazar la próxima vez.
        "intereses": intereses,
        "intereses_onboarding": intereses,
        "intereses_slots": intereses,
        "intereses_categorias": _categorizar_intereses(plano),
        "personalidad": personalidad,
        "estilo_chat": estilo_chat,
        "valores": valores,
        "conflictos": _construir_conflictos(plano, no_tolera),
        "notas_personales": _construir_notas(plano),
        "preferencias_pareja": _construir_preferencias_pareja(plano),
        "preferencias_pareja_personalidad": _construir_preferencias_pareja_personalidad(plano),
        "fisico_propio": _construir_fisico_propio(plano),
        "creencias": _construir_creencias(plano),
        # Dato crudo que lee compatibilidad.compatibilidad_comunicacion().
        "prefCom": plano.get("prefCom", ""),
        # Orden de prioridad tal cual lo eligió la persona: fija los pesos
        # (_construir_pesos_compatibilidad) y lo usan las simulaciones.
        "prioridad_compatibilidad": _seleccion(plano, "prioridadCompatibilidad"),
        # "¿Cómo te imaginás en 5 años?": de opciones en el viejo, escrita en
        # el v4. Es dato concreto para que las charlas hablen del futuro.
        "plan_futuro": str(plano.get("futuro5Texto") or plano.get("futuro5anios") or "").strip(),
        "pesos_compatibilidad": _construir_pesos_compatibilidad(plano),
        "flags_resumen": _resumir_flags(plano),
        "bio": (respuestas_raw.get("gemelo_final") or plano.get("gedit") or "").strip(),
        # ── v4 ──
        "modelo_relacion": plano.get("modeloRelacion", ""),
        "no_tolera": no_tolera,
        "en_relacion": _seleccion(plano, "enRelacion"),
        "veloc_resp": plano.get("velocResp", ""),
        "prefiere_parecidos": similitud,
        "estilo_vida": _estilo_vida(plano),
        "datos_vida": _datos_vida(plano, no_tolera, bf, ap, humor, valores_explicitos),
        "big_five": bf,
        "apego": ap,
        "cita_ideal": str(plano.get("citaIdeal") or "").strip(),
        "cuestionario_version": VERSION_CUESTIONARIO if respuestas_raw.get("form_version") == VERSION_CUESTIONARIO else 3,
    }
    if catalogo:
        # Los 3 primeros del catálogo, en el orden que eligió la persona, son
        # los que más le importan (mismo campo que ordena perfil.html).
        perfil["intereses_prioritarios"] = catalogo[:3]
    return perfil
