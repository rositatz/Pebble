import re
import math
import copy
import random
import datetime
import hashlib
import json
import traceback
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
import smtplib
import urllib.request
import urllib.error
from html import escape as _escapar_html
from email.message import EmailMessage
from dotenv import load_dotenv

import firebase_admin
from firebase_admin import firestore, auth
from firebase_functions import firestore_fn, https_fn, scheduler_fn
from firebase_functions.options import set_global_options, MemoryOption

from gemelo_perfil import construir_perfil_gemelo, faltantes_obligatorias, respuestas_planas
import simulador as motor
from geolocalizacion import distancia_entre_perfiles
from compatibilidad import compatible_por_genero, compatible_por_edad, compatible_por_hijos, compatible_por_busco, compatible_por_modelo_relacion, extraer_aprendizaje_chats, extraer_correcciones_gemelo, extraer_matices_personales, instruccion_nivel_compatibilidad

set_global_options(max_instances=10)
firebase_admin.initialize_app()

LLM_SECRETS = ["OPENAI_API_KEY", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"]
MAIL_SECRETS = ["RESEND_API_KEY"]
SOPORTE_SECRETS = MAIL_SECRETS


def _clave_correo():
    return os.getenv("PEBBLE_MAIL_PASSWORD") or os.getenv("CONTRASEÑA_PEBBLE")


def _es_match(datos):
    """Una pareja es match vigente si superó el umbral alguna vez
    (match_confirmado) o lo supera hoy, y nadie la quitó (match_eliminado).
    supera_umbral solo dice si el PROMEDIO actual de simulaciones llega al
    umbral: puede bajar después de un match y eso no lo deshace."""
    datos = datos or {}
    return (
        bool(datos.get("supera_umbral") or datos.get("match_confirmado"))
        and not datos.get("match_eliminado")
        and not datos.get("bloqueado")
    )


def _con_creado(par_ref, payload):
    """Agrega 'creado' al payload SOLO si el doc de la conexión todavía no
    existe -- si no, cada simulación nueva sobre la misma pareja resetearía
    el timestamp de creación. matches.html lo usa para la regla de "match
    nuevo sin empezar a hablar en una semana, desaparece de la lista"."""
    if not par_ref.get().exists:
        payload["creado"] = firestore.SERVER_TIMESTAMP
    return payload


def _conexiones_match(db):
    vistos = set()
    for consulta in (
        db.collection("conexiones").where("supera_umbral", "==", True),
        db.collection("conexiones").where("match_confirmado", "==", True),
    ):
        for d in consulta.stream():
            if d.id in vistos:
                continue
            vistos.add(d.id)
            if _es_match(d.to_dict()):
                yield d


def _score_promedio_simulaciones(par_ref, score_nuevo=None, datos_par=None):
    """Promedia el score de TODAS las simulaciones guardadas para este par
    (la del match original al hacerse match + cualquiera pedida después
    desde el chat con el gemelo) -- así el % que se muestra en
    conexiones/{parId}.ultimo_score representa la compatibilidad GENERAL
    entre los dos, no solo la última situación puntual que se simuló.

    El score de una charla individual puede variar bastante según el
    escenario (una charla de "discutimos por plata" da un número más bajo
    que una charla liviana de conocerse, por ejemplo) sin que eso
    signifique que en general sean más o menos compatibles -- es
    justamente lo esperable que suba, baje o se mantenga según la
    situación puntual. Promediar contra el resto de simulaciones ya
    corridas amortigua esa variación normal en vez de que el número que ve
    el usuario salte de una simulación a la otra.

    score_nuevo: si se pasa, se suma al promedio aunque el doc de esa
    simulación todavía no se haya guardado en Firestore (evita depender del
    orden de escritura -- no importa si esto se llama antes o después de
    agregar el nuevo doc a la subcolección).

    datos_par: el documento del par ya leído (evita otra lectura). La
    cantidad y la suma de scores se guardan en el par (sims_n / sims_suma)
    para no releer todas las simulaciones, con sus conversaciones, cada vez;
    la primera vez en un par que no los tiene se calculan recorriéndolas."""
    datos = datos_par if datos_par is not None else (par_ref.get().to_dict() or {})
    n, suma = datos.get("sims_n"), datos.get("sims_suma")
    if isinstance(n, int) and isinstance(suma, (int, float)):
        if score_nuevo is not None:
            par_ref.set(
                {"sims_n": firestore.Increment(1), "sims_suma": firestore.Increment(score_nuevo)},
                merge=True,
            )
            n, suma = n + 1, suma + score_nuevo
    else:
        scores = [
            doc.to_dict().get("score", {}).get("compatibilidad_total")
            for doc in par_ref.collection("simulaciones").stream()
        ]
        scores = [x for x in scores if isinstance(x, (int, float))]
        if score_nuevo is not None:
            scores.append(score_nuevo)
        n, suma = len(scores), sum(scores)
        if n:
            par_ref.set({"sims_n": n, "sims_suma": suma}, merge=True)
    if not n:
        return score_nuevo
    return suma / n


def _crear_notificacion(db, uid, tipo, titulo, cuerpo, otro_uid=None, otro_nombre=None, accion=None):
    """Todas las notificaciones reales (nuevo match, interés en común,
    recordatorio de retomar chat, gemelo inactivo) pasan por acá -- ver
    notificaciones.html, que lee usuarios/{uid}/notificaciones tal cual se
    escribe esto."""
    db.collection("usuarios").document(uid).collection("notificaciones").add({
        "tipo": tipo,
        "titulo": titulo,
        "cuerpo": cuerpo,
        "otroUid": otro_uid,
        "otroNombre": otro_nombre,
        "accion": accion,
        "leida": False,
        "creado": firestore.SERVER_TIMESTAMP,
    })

def generar_enlace_app(accion, otro_uid=None):
    # IMPORTANTE: Cambia esto por tu dominio real en producción
    # Si estás probando en tu compu, podría ser "http://localhost:5500"
    base_url = "https://pebble.ar" 
    
    if accion == "matches":
        if otro_uid:
            return f"{base_url}/matches.html?persona={otro_uid}"
        else:
            return f"{base_url}/matches.html"
            
    elif accion == "chats":
        if otro_uid:
            return f"{base_url}/chats.html?persona={otro_uid}"
        else:
            return f"{base_url}/chats.html"
            
    elif accion == "gemelo":
        return f"{base_url}/gemelo.html"
        
    else:
        # Por defecto, los mandamos a notificaciones
        return f"{base_url}/notificacion.html"
_CORREOS_DE_PRUEBA = {
    "bautista.ferreiro@gmail.com", "milagros.sosa@gmail.com", "inaki.duarte@gmail.com",
    "tomas.elizalde@gmail.com", "camila.rearte@gmail.com", "zoe.manrique@gmail.com",
    "renata.isasi@gmail.com", "dante.coria@gmail.com", "nicolas.farias@gmail.com",
    "abril.quiroga@gmail.com", "emilia.godoy@gmail.com", "agustin.bracco@gmail.com",
}


def _uids_gemelo_incompleto(db):
    """Cuentas que dejaron a medias su gemelo (usuarios/{uid}.gemelo_completado
    == False): no entran a la búsqueda ni a las simulaciones nocturnas hasta
    que lo terminen. Quien ya terminó el onboarding alguna vez
    (gemelo_setup/data.completed) no cuenta como incompleta, aunque haya salido
    de una edición con "Seguir después": se le corrige el marcador."""
    incompletos = set()
    for doc in db.collection("usuarios").where("gemelo_completado", "==", False).stream():
        setup = doc.reference.collection("gemelo_setup").document("data").get()
        if setup.exists and (setup.to_dict() or {}).get("completed"):
            doc.reference.update({"gemelo_completado": True})
            continue
        incompletos.add(doc.id)
    return incompletos


def _uids_pausados(db):
    return {
        doc.id
        for doc in db.collection("usuarios").where("privacidadAvanzada.pausada", "==", True).stream()
    }


def _mandar_correo(correo, titulo, texto, enlace_url):
    if (correo or "").strip().lower() in _CORREOS_DE_PRUEBA:
        print("_mandar_correo: cuenta de prueba, no se envía el correo.")
        return False, "cuenta de prueba"

    if (os.getenv("RESEND_API_KEY") or "").strip():
        texto_seguro = _escapar_html(texto)
        enlace_seguro = _escapar_html(enlace_url)
        cuerpo_html = (
            '<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0;padding:0;background:#f4f4f4;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="background:#f4f4f4;padding:24px 12px;"><tr><td align="center">'
            '<table role="presentation" width="560" cellpadding="0" cellspacing="0" '
            'style="max-width:560px;width:100%;background:#ffffff;border-radius:16px;">'
            '<tr><td style="padding:28px 28px 8px;font-family:Arial,Helvetica,sans-serif;'
            'font-size:16px;line-height:1.5;color:#111111;">'
            f'<p style="margin:0 0 20px;">{texto_seguro}</p>'
            f'<p style="margin:0 0 24px;"><a href="{enlace_seguro}" style="display:inline-block;'
            'padding:12px 20px;background:#ff751f;color:#000000;text-decoration:none;'
            'border-radius:10px;font-weight:bold;">Abrir Pebble</a></p>'
            '</td></tr>'
            '<tr><td style="padding:0 28px 28px;">'
            '<div style="border-top:1px solid #eeeeee;padding-top:18px;">'
            '<img src="https://pebble.ar/images/email-logo.png" width="180" height="56" alt="PEBBLE" '
            'style="display:block;border:0;outline:none;">'
            '<p style="margin:12px 0 0;font-family:Arial,Helvetica,sans-serif;font-size:12px;'
            'color:#777777;">Podés elegir qué avisos recibir desde Perfil &gt; Notificaciones '
            'en <a href="https://pebble.ar/perfil.html" style="color:#777777;">pebble.ar</a>.</p>'
            '</div></td></tr></table></td></tr></table></body></html>'
        )
        enviado, motivo = _mandar_por_resend(
            titulo,
            f"{texto}\n\nEnlace: {enlace_url}\n\nPebble · pebble.ar",
            correo,
            responder_a="pebble@pebble.ar",
            cuerpo_html=cuerpo_html,
            encabezados={
                "List-Unsubscribe": "<mailto:pebble@pebble.ar?subject=Baja%20de%20avisos>, <https://pebble.ar/perfil.html>",
            },
        )
        if not enviado:
            print(f"_mandar_correo: no se pudo enviar ({motivo})")
        return enviado, motivo

    remitente = "pebble@pebble.ar"
    password = _clave_correo()

    # 2. Configurar el mensaje
    msg = EmailMessage()
    msg["Subject"] = titulo
    msg["From"] = remitente
    msg["To"] = correo

    # 3. Construir el cuerpo del correo
    # Primero el texto plano (fallback por si el cliente de correo no lee HTML)
    cuerpo_plano = f"{texto}\n\nEnlace: {enlace_url}"
    msg.set_content(cuerpo_plano)

    # Luego agregamos la versión HTML con la etiqueta <a> para que el link sea clickeable
    cuerpo_html = f"""
    <html>
        <body>
            <p>{texto}</p>
            <p>
                <a href="{enlace_url}" style="padding: 10px 15px; background-color: #007bff; color: white; text-decoration: none; border-radius: 5px;">
                    Haz clic aquí
                </a>
            </p>
            <br>
            <p><small>Si el botón no funciona, copia y pega este enlace en tu navegador: {enlace_url}</small></p>
        </body>
    </html>
    """
    msg.add_alternative(cuerpo_html, subtype='html')

    # 4. Enviar usando el puerto 587 y starttls() que ya comprobaste que funciona
    try:
        # Usamos 'with' para que la conexión se cierre automáticamente al terminar
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as servidor:
            servidor.starttls()
            servidor.login(remitente, password)
            servidor.send_message(msg)
        print("Correo enviado con éxito")
    except Exception as e:
        print(f"Error al enviar: {e}")

def _quiere_notif(db, uid, campo):
    """Preferencias de notificaciones (perfil.html, sheet 'Notificaciones')
    -- usuarios/{uid}.notificaciones.{campo}, campo en "matches"/"mensajes"/
    "gemelo"/"novedades". El evento real (match, mensaje, etc.) se crea
    siempre; esto solo decide si se le avisa a esta persona en particular.
    Ante cualquier duda (error de lectura, nunca guardó preferencias) se
    avisa igual -- los toggles nacen todos tildados en el sheet.

    Solo "matches" y "novedades" se pueden elegir en la app; cualquier otro
    aviso (mensajes, actividad del gemelo) se crea siempre, sin leer nada."""
    if campo not in ("matches", "novedades"):
        return True
    try:
        data = db.collection("usuarios").document(uid).get().to_dict() or {}
        valor = (data.get("notificaciones") or {}).get(campo)
        return valor is not False
    except Exception as e:
        print(f"_quiere_notif: error leyendo preferencia de {uid}: {e}")
        return True


_CACHE_PERFILES = {}
_TTL_PERFIL_SEG = 60


def _reencolar_par(db, doc):
    """Deja una pareja sin match para que se evalúe de nuevo, sin borrar su
    conexión: así sigue contando como evaluada (y con su historial) hasta que
    el resultado nuevo la actualice."""
    ref = db.collection("parejas_pendientes").document(doc.id)
    if ref.get().exists:
        ref.update({
            "estado": "PENDIENTE",
            "error": firestore.DELETE_FIELD,
            "motivo_descarte": firestore.DELETE_FIELD,
        })
        return
    datos = doc.to_dict() or {}
    distancia = datos.get("distancia_km")
    ref.set({
        "par_id": doc.id,
        "usuario_1": datos.get("usuario_1"),
        "usuario_2": datos.get("usuario_2"),
        "distancia_km": distancia if distancia is not None else _SIN_UBICACION,
        "estado": "PENDIENTE",
        "creado": firestore.SERVER_TIMESTAMP,
    })


def _reevaluar_pares_sin_match(db):
    """Vuelve a evaluar parejas que habían quedado "sin match" cuando cambió
    algo que define el match: se encolan de nuevo, sin borrar su conexión.
    Se dispara si bajó el corte (las que ya llegaban al corte nuevo) o
    si cambió la fórmula del puntaje (todas las que no son match). No se
    tocan las que alguna vez fueron match, las quitadas ni las bloqueadas.
    Lo último usado queda en config/umbral_evaluado (si no existe, se toma
    70% y fórmula 1, que era lo que había)."""
    marca = db.collection("config").document("umbral_evaluado")
    snap = marca.get()
    previo = (snap.to_dict() or {}) if snap.exists else {}
    umbral_previo = previo.get("valor") if previo.get("valor") is not None else 0.70
    formula_previa = previo.get("formula") if previo.get("formula") is not None else 1
    actual = motor.UMBRAL_MATCH
    formula = motor.VERSION_FORMULA_SCORE
    bajo_el_corte = actual < umbral_previo - 1e-9
    cambio_la_formula = formula != formula_previa
    if not bajo_el_corte and not cambio_la_formula:
        if not snap.exists:
            marca.set({"valor": actual, "formula": formula, "actualizado": firestore.SERVER_TIMESTAMP})
        return
    reseteadas = 0
    for doc in db.collection("conexiones").where("supera_umbral", "==", False).stream():
        datos = doc.to_dict() or {}
        if datos.get("match_confirmado") or datos.get("match_eliminado") or datos.get("bloqueado"):
            continue
        llega_al_corte = bajo_el_corte and motor.alcanza_umbral(datos.get("ultimo_score") or 0, actual)
        if not (llega_al_corte or cambio_la_formula):
            continue
        _reencolar_par(db, doc)
        reseteadas += 1
    marca.set({"valor": actual, "formula": formula, "reseteadas": reseteadas, "actualizado": firestore.SERVER_TIMESTAMP})
    print(f"_reevaluar_pares_sin_match: {reseteadas} parejas para reevaluar (corte {round(actual * 100, 1)}%, fórmula {formula}).")


def _modo_de_seleccion_de_hoy(db):
    """Alterna por día cómo se eligen las parejas a simular: "aleatorio" un día
    y "prioridad" (primero quienes tienen menos matches) al siguiente. Todas las
    corridas de un mismo día usan el mismo modo; la primera vez es "aleatorio"."""
    ref = db.collection("config").document("modo_seleccion")
    hoy = _fecha_ar()
    datos = ref.get().to_dict() or {}
    if datos.get("fecha") == hoy and datos.get("modo") in ("aleatorio", "prioridad"):
        return datos["modo"]
    modo = "prioridad" if datos.get("modo") == "aleatorio" else "aleatorio"
    ref.set({"fecha": hoy, "modo": modo})
    return modo


def _guardar_diagnostico_simulacion(db, datos):
    """Resumen de la última corrida de procesar_parejas_pendientes, para leerlo
    desde la consola de Firestore en config/diagnostico_simulacion."""
    try:
        resumen = {"actualizado": firestore.SERVER_TIMESTAMP, **datos}
        resumen["parejas_por_estado"] = {}
        errores_guardados = []
        for d in db.collection("parejas_pendientes").select(["estado", "error"]).stream():
            datos_par = d.to_dict() or {}
            estado = datos_par.get("estado") or "?"
            resumen["parejas_por_estado"][estado] = resumen["parejas_por_estado"].get(estado, 0) + 1
            cola = str(datos_par.get("error") or "")[-400:]
            if estado == "ERROR" and cola and cola not in errores_guardados and len(errores_guardados) < 3:
                errores_guardados.append(cola)
        resumen["errores_guardados_en_parejas"] = errores_guardados
        db.collection("config").document("diagnostico_simulacion").set(resumen)
    except Exception:
        print(f"_guardar_diagnostico_simulacion: no se pudo guardar: {traceback.format_exc()}")


VERSION_TEXTO_DIFERENCIAS = 2


def _regenerar_diferencias_de_matches(db, perfiles):
    """Cuando cambia cómo se redactan las diferencias de personalidad de cada
    pareja (compatibilidad._diferencias_personalidad), las ya guardadas siguen
    con el texto viejo: se vuelven a armar una sola vez por versión."""
    marca = db.collection("config").document("umbral_evaluado")
    if (marca.get().to_dict() or {}).get("diferencias_version") == VERSION_TEXTO_DIFERENCIAS:
        return
    por_uid = {uid: perfil for uid, perfil in perfiles}
    regeneradas = 0
    for doc in db.collection("conexiones").select(["usuario_1", "usuario_2"]).stream():
        datos = doc.to_dict() or {}
        u1, u2 = datos.get("usuario_1") or {}, datos.get("usuario_2") or {}
        p1, p2 = por_uid.get(u1.get("uid")), por_uid.get(u2.get("uid"))
        if not p1 or not p2:
            continue
        doc.reference.update({"diferencias_personalidad": {
            u1["uid"]: motor._diferencias_personalidad(p2, p1, u1.get("nombre") or "Usuario", top_n=3, minimo=3),
            u2["uid"]: motor._diferencias_personalidad(p1, p2, u2.get("nombre") or "Usuario", top_n=3, minimo=3),
        }})
        regeneradas += 1
    marca.set({"diferencias_version": VERSION_TEXTO_DIFERENCIAS}, merge=True)
    print(f"_regenerar_diferencias_de_matches: {regeneradas} parejas con el texto de diferencias actualizado.")


def _reintentar_parejas_con_error_de_cuota(db):
    """Las parejas que fallaron porque se acabó el saldo del proveedor de IA
    (no por algo propio de la pareja) vuelven a la cola. Las demás parejas en
    ERROR no se tocan."""
    reintentadas = 0
    for doc in db.collection("parejas_pendientes").where("estado", "==", "ERROR").stream():
        error = str((doc.to_dict() or {}).get("error") or "")
        if "insufficient_quota" in error or "credit_balance_exhausted" in error:
            doc.reference.update({"estado": "PENDIENTE", "error": None})
            reintentadas += 1
    if reintentadas:
        print(f"_reintentar_parejas_con_error_de_cuota: {reintentadas} parejas vuelven a la cola.")


def _recalcular_puntajes_de_matches(db):
    """Cuando cambia la fórmula del puntaje, los matches ya armados quedan con
    el número calculado con la fórmula vieja. No se vuelven a simular (se
    perderían el match y su historial): se recalcula el puntaje de cada
    simulación guardada con sus mismos datos y se vuelve a promediar. Sigue
    siendo match aunque el promedio nuevo quede bajo el corte."""
    marca = db.collection("config").document("umbral_evaluado")
    if (marca.get().to_dict() or {}).get("puntajes_recalculados") == motor.VERSION_FORMULA_SCORE:
        return
    recalculados = 0
    for doc in _conexiones_match(db):
        totales = []
        for sim in doc.reference.collection("simulaciones").select(["score"]).stream():
            sc = (sim.to_dict() or {}).get("score") or {}
            S, pa, pb = sc.get("similitud"), sc.get("pref_a_b"), sc.get("pref_b_a")
            if not all(isinstance(x, (int, float)) for x in (S, pa, pb)):
                continue
            conv = sc.get("score_conversacional")
            nuevo = motor.puntaje_total(S, pa, pb, conv if isinstance(conv, (int, float)) else None)
            sim.reference.update({"score.compatibilidad_total": nuevo})
            totales.append(nuevo)
        if not totales:
            continue
        promedio = sum(totales) / len(totales)
        doc.reference.update({
            "ultimo_score": promedio,
            "sims_n": len(totales),
            "sims_suma": sum(totales),
            "supera_umbral": motor.alcanza_umbral(promedio),
            "match_confirmado": True,
        })
        recalculados += 1
    marca.set({"puntajes_recalculados": motor.VERSION_FORMULA_SCORE}, merge=True)
    print(f"_recalcular_puntajes_de_matches: {recalculados} matches con el puntaje recalculado (fórmula {motor.VERSION_FORMULA_SCORE}).")


def _resumen_bloqueos(db):
    """Deja en config/resumen_bloqueos las conexiones bloqueadas o quitadas (quién
    y a quién, con fecha) y los reportes, para verlos sin armar filtros en la
    consola de Firestore."""
    campos = [
        "usuario_1", "usuario_2", "bloqueado", "bloqueado_por", "bloqueado_en",
        "match_eliminado", "eliminado_por", "eliminado_en",
    ]
    filas = []
    for doc in db.collection("conexiones").select(campos).stream():
        d = doc.to_dict() or {}
        if not (d.get("bloqueado") or d.get("match_eliminado")):
            continue
        bloqueo = bool(d.get("bloqueado"))
        quien = d.get("bloqueado_por") if bloqueo else d.get("eliminado_por")
        nombres = {(d.get(c) or {}).get("uid"): (d.get(c) or {}).get("nombre") for c in ("usuario_1", "usuario_2")}
        filas.append({
            "par_id": doc.id,
            "tipo": "bloqueo" if bloqueo else "match quitado",
            "por": nombres.get(quien) or quien,
            "por_uid": quien,
            "a": next((n for u, n in nombres.items() if u != quien), None),
            "cuando": d.get("bloqueado_en") if bloqueo else d.get("eliminado_en"),
        })
    filas.sort(key=lambda f: str(f.get("cuando") or ""), reverse=True)

    reportes = []
    for doc in db.collection("reportes").select(["uid", "reportado", "motivo", "bloqueado", "creado"]).stream():
        d = doc.to_dict() or {}
        reportes.append({
            "uid": d.get("uid"), "reportado": d.get("reportado"), "motivo": d.get("motivo"),
            "bloqueado": bool(d.get("bloqueado")), "creado": d.get("creado"),
        })
    reportes.sort(key=lambda r: str(r.get("creado") or ""), reverse=True)

    db.collection("config").document("resumen_bloqueos").set({
        "actualizado": firestore.SERVER_TIMESTAMP,
        "bloqueos": sum(1 for f in filas if f["tipo"] == "bloqueo"),
        "matches_quitados": sum(1 for f in filas if f["tipo"] == "match quitado"),
        "reportes_total": len(reportes),
        "conexiones": filas[:100],
        "reportes": reportes[:50],
    })


def _auditar_filtros(db, perfiles):
    """Deja en config/auditoria_filtros las parejas ya armadas que hoy no
    pasarían los filtros base (género/orientación, edad, hijos), para poder
    revisarlas: por ejemplo, un match anterior a un cambio de respuestas."""
    por_uid = {uid: perfil for uid, perfil in perfiles}
    incumplen = []
    campos = ["participantes", "supera_umbral", "match_confirmado", "match_eliminado", "ultimo_score"]
    for doc in db.collection("conexiones").select(campos).stream():
        d = doc.to_dict() or {}
        u = d.get("participantes") or []
        if len(u) != 2 or u[0] not in por_uid or u[1] not in por_uid:
            continue
        p1, p2 = por_uid[u[0]], por_uid[u[1]]
        fallan = [
            nombre for nombre, f in (
                ("genero", compatible_por_genero),
                ("edad", compatible_por_edad),
                ("hijos", compatible_por_hijos),
                ("busco", compatible_por_busco),
                ("modelo_relacion", compatible_por_modelo_relacion),
            ) if not f(p1, p2)
        ]
        if fallan:
            incumplen.append({
                "par_id": doc.id,
                "filtros": fallan,
                "match": bool(d.get("supera_umbral") or d.get("match_confirmado")),
                "eliminado": bool(d.get("match_eliminado")),
                "score": d.get("ultimo_score"),
            })
    db.collection("config").document("auditoria_filtros").set({
        "actualizado": firestore.SERVER_TIMESTAMP,
        "total": len(incumplen),
        "pares": incumplen[:100],
    })


def _completar_edades_publicadas(db, perfiles):
    """Una sola vez: deja la edad de las cuentas que ya existían en
    usuarios/{uid}.edad, para que se vea en los matches viejos."""
    marca = db.collection("config").document("edad_publicada")
    if marca.get().exists:
        return
    for uid, perfil in perfiles:
        _publicar_edad(db, uid, perfil)
    marca.set({"hecho": firestore.SERVER_TIMESTAMP, "cuentas": len(perfiles)})


def _email_de_cuenta(uid, datos_usuario):
    """El alta de cuenta no guarda el mail en usuarios/{uid} (solo vive en
    Firebase Auth), así que si falta ahí se toma de Auth."""
    datos = datos_usuario or {}
    correo = datos.get("email") or datos.get("correo")
    if correo:
        return correo
    try:
        return auth.get_user(uid).email
    except Exception as e:
        print(f"_email_de_cuenta: no se pudo obtener el mail de {uid}: {e}")
        return None


def _publicar_edad(db, uid, perfil):
    """El perfil del gemelo solo lo lee su dueño, y la fecha de nacimiento
    solo existe si la completó en el perfil: para que la edad se vea en el
    perfil de un match se deja también en usuarios/{uid}.edad."""
    edad = (perfil or {}).get("edad")
    if isinstance(edad, int) and 18 <= edad <= 99:
        try:
            db.collection("usuarios").document(uid).set({"edad": edad}, merge=True)
        except Exception as e:
            print(f"_publicar_edad: no se pudo guardar la edad de {uid}: {e}")


def _obtener_o_generar_perfil(db, uid):
    """Con cache corto en memoria de la instancia: en un chat con el gemelo
    de otra persona cada mensaje volvía a leer los dos perfiles completos
    (perfil + usuario + respuestas de la etapa 7)."""
    en_cache = _CACHE_PERFILES.get(uid)
    if en_cache and time.time() - en_cache[0] < _TTL_PERFIL_SEG:
        return copy.deepcopy(en_cache[1])
    perfil = _leer_o_generar_perfil(db, uid)
    if perfil is not None:
        if len(_CACHE_PERFILES) > 200:
            _CACHE_PERFILES.clear()
        _CACHE_PERFILES[uid] = (time.time(), copy.deepcopy(perfil))
    return perfil


def _leer_o_generar_perfil(db, uid):
    """Lee usuarios/{uid}/gemelo/perfil -- si todavía no existe pero el
    onboarding ya está completed:true, lo genera ahí mismo en vez de
    devolver None. generar_perfil_gemelo (el trigger de Firestore) hace este
    mismo trabajo pero de forma asincrónica, así que hay una ventana real
    (o, si el trigger falló una sola vez por lo que sea, una ventana
    permanente) en la que el onboarding ya está marcado como completo pero
    el perfil real todavía no existe. En vez de que el chat con el gemelo y
    las simulaciones fallen con "todavía no generaste tu gemelo" en ese
    caso, se genera acá al vuelo -- es la misma función pura
    (construir_perfil_gemelo) que ya usa el trigger, así que el resultado es
    idéntico. Devuelve None solo si de verdad no completó el onboarding."""
    ref = db.collection("usuarios").document(uid).collection("gemelo").document("perfil")
    snap = ref.get()
    if snap.exists:
        perfil = snap.to_dict()
    else:
        doc_setup = db.collection("usuarios").document(uid).collection("gemelo_setup").document("data").get()
        if not doc_setup.exists or not doc_setup.to_dict().get("completed"):
            return None
        if faltantes_obligatorias(doc_setup.to_dict()):
            return None
        perfil = construir_perfil_gemelo(doc_setup.to_dict())
        ref.set(perfil)
        _publicar_edad(db, uid, perfil)

    _mezclar_ajustes_usuario(db, uid, perfil)
    return perfil


def _limpiar_lista_ajustes(valor, maximo=10, largo=40):
    if not isinstance(valor, list):
        return []
    vistos, limpios = set(), []
    for item in valor:
        if not isinstance(item, str):
            continue
        texto = " ".join(item.split())[:largo]
        if texto and texto.casefold() not in vistos:
            vistos.add(texto.casefold())
            limpios.append(texto)
        if len(limpios) >= maximo:
            break
    return limpios


_PREGUNTAS_VOZ = [
    ("estiloIniciar", "Cómo arranca una conversación con alguien que le gusta"),
    ("estiloInvitar", "Cómo invita a salir a alguien"),
    ("estiloResp1", 'Le escriben "Me molesta que siempre tardás en responder"'),
    ("estiloResp2", 'Le escriben "Hoy tuve un día medio bajón la verdad, y vos?"'),
    ("estiloResp3", 'Le escriben "¿Qué me dirías de salir el viernes a cenar?"'),
    ("estiloResp4", 'Le escriben "¿Qué planes tenés para el finde?"'),
    ("estiloResp5", 'Le escriben "¿Cómo estuvo tu semana?"'),
    ("estiloResp6", 'Le escriben "Creo que me estoy encariñando con vos"'),
    ("estiloResp7", 'Le escriben "No pienso lo mismo que vos sobre eso"'),
    ("estiloResp8", 'Le escriben "Contame algo que te haga reír"'),
]


def _muestras_voz(respuestas):
    """Respuestas textuales de "Hablá como vos" (etapa 8 del cuestionario v4,
    7 del anterior): son lo único que la persona escribió tal cual lo diría,
    así que van al prompt como ejemplos de su voz. Recibe las respuestas
    planas (respuestas_planas)."""
    muestras = []
    for campo, situacion in _PREGUNTAS_VOZ:
        texto = " ".join(str(respuestas.get(campo) or "").split())[:240]
        if texto:
            muestras.append({"situacion": situacion, "texto": texto})
    return muestras


def _mezclar_ajustes_usuario(db, uid, perfil):
    """Pronombres y "Corregir gemelo" (gemelo_no_digo / gemelo_saludos) viven
    en usuarios/{uid}, no en el perfil del gemelo -- los edita la persona
    desde perfil.html y gemelo.html. Se mezclan acá para que
    generar_prompt_gemelo los lea desde perfil, igual que "genero". Las
    listas vienen de un campo editable por el cliente, así que se limpian
    (cantidad, largo, una sola línea) antes de llegar a un prompt."""
    datos_usuario = db.collection("usuarios").document(uid).get().to_dict() or {}
    if not datos_usuario.get("edad"):
        _publicar_edad(db, uid, perfil)
    if datos_usuario.get("pronombres"):
        perfil["pronombres"] = datos_usuario["pronombres"]
    no_digo = _limpiar_lista_ajustes(datos_usuario.get("gemelo_no_digo"))
    saludos = _limpiar_lista_ajustes(datos_usuario.get("gemelo_saludos"))
    if no_digo:
        perfil["no_digo"] = no_digo
    if saludos:
        perfil["saludos"] = saludos
    setup = db.collection("usuarios").document(uid).collection("gemelo_setup").document("data").get()
    muestras = _muestras_voz(respuestas_planas(setup.to_dict() or {})) if setup.exists else []
    if muestras:
        perfil["muestras_voz"] = muestras


def _fecha_ar(offset_dias=0):
    """Fecha YYYY-MM-DD en huso de Argentina (UTC-3), mismo criterio que
    usa el cliente (fechaMetricas() en chats.html/home.html) para los ids
    de metricas_diarias/{fecha}. offset_dias negativo da un día pasado."""
    ahora = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3)))
    return (ahora + datetime.timedelta(days=offset_dias)).strftime("%Y-%m-%d")


def _guardar_metricas_uso(db, feature):
    """Persiste en metricas_diarias/{fecha} los tokens acumulados por
    motor._completar_chat_gemelo durante esta invocación (ver
    motor.obtener_y_resetear_uso_tokens) -- colección separada de las que
    usa la app para funcionar, pensada solo para análisis de costo/uso,
    nunca se lee en el camino de abrir un chat o un perfil.

    feature identifica qué función gastó esto (chat_propio, chat_match,
    simulacion, consejo) para poder ver el costo desglosado por tipo."""
    datos = motor.obtener_y_resetear_uso_tokens()
    if not datos["llamadas"]:
        return
    ref = db.collection("metricas_diarias").document(_fecha_ar())
    try:
        ref.set({
            f"tokens_prompt_{feature}": firestore.Increment(datos["prompt"]),
            f"tokens_cached_{feature}": firestore.Increment(datos["cached"]),
            f"tokens_completion_{feature}": firestore.Increment(datos["completion"]),
            f"llamadas_{feature}": firestore.Increment(datos["llamadas"]),
        }, merge=True)
    except Exception as e:
        print(f"_guardar_metricas_uso: error guardando métricas de {feature}: {e}")


def _parse_fecha(valor):
    """'actualizado' en conexiones se guarda como string ISO (ver
    registro_simulacion), no como Timestamp nativo -- hay que parsearlo a
    mano para poder compararlo con datetime.now()."""
    if not valor:
        return None
    try:
        return datetime.datetime.fromisoformat(valor)
    except (TypeError, ValueError):
        return None


def _aplicar_estilo_desde_onboarding(perfil, respuestas_raw):
    """Etapa 7 del onboarding (gemelo-setup.html) pide texto libre: cómo
    arrancás una charla, cómo invitarías a salir a alguien, y cómo
    responderías a 5 mensajes concretos -- es la forma más directa de
    entrenar el estilo real de esta persona, sin depender de que ya haya
    chateado dentro de la app. Reutiliza extraer_aprendizaje_chats, el mismo
    análisis que ya usan actualizar_aprendizaje_gemelo/importar_estilo_chatgpt
    -- mismo criterio, mismo resultado compacto (estilo + ejemplos +
    intereses nuevos). Se llama DESPUÉS de construir_perfil_gemelo (que es
    pura, sin llamadas a OpenAI) y, en generar_gemelo_ahora, después del
    merge de intereses -- si se llamara antes, ese merge pisaría los
    intereses nuevos que salgan de acá."""
    plano = respuestas_planas(respuestas_raw)
    campos = [campo for campo, _ in _PREGUNTAS_VOZ]
    mensajes = [str(plano.get(c) or "").strip() for c in campos]
    mensajes = [m for m in mensajes if m]
    if len(mensajes) < 4:
        # La etapa 7 no es obligatoria -- si dejó casi todo en blanco, no hay
        # suficiente texto real para un análisis honesto.
        return perfil

    try:
        resultado = extraer_aprendizaje_chats(mensajes, intereses_actuales=perfil.get("intereses") or [])
    except Exception as e:
        print(f"_aplicar_estilo_desde_onboarding: error analizando etapa7: {e}")
        return perfil

    if resultado.get("estilo"):
        perfil["estilo_aprendido"] = resultado["estilo"]
    if resultado.get("ejemplos_textuales"):
        perfil["estilo_ejemplos"] = resultado["ejemplos_textuales"]

    intereses_actuales = perfil.get("intereses") or []
    vistos = {i.casefold() for i in intereses_actuales}
    intereses_nuevos = [i for i in (resultado.get("intereses_nuevos") or []) if i.casefold() not in vistos]
    if intereses_nuevos:
        perfil["intereses"] = intereses_actuales + intereses_nuevos

    return perfil


@firestore_fn.on_document_written(document="usuarios/{uid}/gemelo_setup/data", secrets=LLM_SECRETS)
def generar_perfil_gemelo(event: firestore_fn.Event) -> None:
    """Se dispara solo cada vez que se escribe usuarios/{uid}/gemelo_setup/data
    (que es donde gemelo-setup.html va guardando el onboarding). Cuando detecta
    que `completed` pasó a True por primera vez, arma el perfil normalizado y
    lo guarda en usuarios/{uid}/gemelo/perfil."""

    despues = event.data.after
    # despues es None si este evento es un borrado del doc (on_document_written
    # dispara en create/update/delete) -- no hay nada que generar en ese caso.
    # OJO: snapshot.get("completed") (a diferencia de dict.get) tira KeyError
    # si el campo todavía no existe -- y no existe en ningún autoguardado
    # antes de terminar el onboarding, así que este trigger explotaba en cada
    # merge intermedio. Por eso se usa to_dict().get(), que sí devuelve None.
    if despues is None or not despues.exists or not despues.to_dict().get("completed"):
        return

    antes = event.data.before
    # antes es None (no un snapshot con exists=False) cuando este es el
    # primer write de todos sobre este doc -- pasa siempre en el onboarding
    # de un usuario nuevo, así que hay que contemplarlo.
    if antes is not None and antes.exists and antes.to_dict().get("completed"):
        return  # ya se había generado, no lo repetimos en cada merge posterior

    uid = event.params["uid"]
    respuestas_raw = despues.to_dict()
    db = firestore.client()
    perfil_ref = db.collection("usuarios").document(uid).collection("gemelo").document("perfil")
    # Sin gemelo previo, las preguntas obligatorias del cuestionario v4 tienen
    # que estar todas. Quien ya tenía gemelo del cuestionario anterior sigue.
    if faltantes_obligatorias(respuestas_raw) and not perfil_ref.get().exists:
        print(f"generar_perfil_gemelo: {uid} marcó completed sin las obligatorias, no se genera")
        return
    perfil = construir_perfil_gemelo(respuestas_raw)
    perfil = _aplicar_estilo_desde_onboarding(perfil, respuestas_raw)

    perfil_ref.set(perfil)
    _publicar_edad(db, uid, perfil)


@firestore_fn.on_document_written(document="conexiones/{parId}")
def notificar_mensaje_nuevo(event: firestore_fn.Event) -> None:
    """Se dispara en cada escritura de conexiones/{parId} (el doc de chat
    compartido por las dos cuentas -- ver chats.html _db_agregarMensajeReal).
    Solo actúa cuando real.msgs creció, para no generar notificaciones por
    escrituras no relacionadas a un mensaje real (marcarLeido, el chat con
    el gemelo, o el registro de una simulación tocan el mismo doc)."""
    despues = event.data.after
    if despues is None or not despues.exists:
        return
    despues_dict = despues.to_dict()
    msgs_despues = (despues_dict.get("real") or {}).get("msgs") or []

    antes = event.data.before
    msgs_antes = []
    if antes is not None and antes.exists:
        msgs_antes = (antes.to_dict().get("real") or {}).get("msgs") or []

    if len(msgs_despues) <= len(msgs_antes):
        return  # no se agregó ningún mensaje real nuevo

    uid1 = (despues_dict.get("usuario_1") or {}).get("uid")
    uid2 = (despues_dict.get("usuario_2") or {}).get("uid")
    nombre1 = (despues_dict.get("usuario_1") or {}).get("nombre") or "Usuario"
    nombre2 = (despues_dict.get("usuario_2") or {}).get("nombre") or "Usuario"
 
    if not uid1 or not uid2:
        return

    db = firestore.client()
    for msg in msgs_despues[len(msgs_antes):]:
        remitente = msg.get("from") if isinstance(msg, dict) else None
        if remitente not in (uid1, uid2):
            continue  # mensaje mal formado, no debería pasar
        destinatario = uid2 if remitente == uid1 else uid1
        nombre_remitente = nombre1 if remitente == uid1 else nombre2
        if not _quiere_notif(db, destinatario, "mensajes"):
            continue
        texto = (msg.get("text") or "").strip()
        preview = texto if len(texto) <= 80 else texto[:77] + "..."
        _crear_notificacion(
            db, destinatario, "mensaje", f"Nuevo mensaje de {nombre_remitente}",
            preview or "Te escribió en Pebble.",
            otro_uid=remitente, otro_nombre=nombre_remitente, accion="chats",
        )


@https_fn.on_call(secrets=LLM_SECRETS)
def generar_gemelo_ahora(request: https_fn.CallableRequest):
    """Genera usuarios/{uid}/gemelo/perfil DE FORMA SINCRÓNICA y lo espera
    antes de devolver la respuesta -- generar_perfil_gemelo (arriba) hace lo
    mismo pero como trigger asincrónico de Firestore, que dispara con demora
    variable (cold start, etc.). gemelo-setup.html marcaba completed:true y
    redirigía en el mismo instante, sin esperar a que el trigger terminara:
    quedaba una ventana real en la que usuarios/{uid}.gemelo_completado ya
    era true pero usuarios/{uid}/gemelo/perfil todavía no existía, y tanto el
    chat con el gemelo (chatear_con_gemelo/simular_situacion) como la
    tarjeta "Mi gemelo digital" de perfil.html lo interpretaban como
    "todavía no completaste el onboarding" -- aunque la persona ya lo había
    terminado. Este endpoint se llama y se espera (`await`) justo después de
    marcar completed:true, así el perfil real ya existe antes de redirigir.
    Es idempotente: si el trigger ya escribió el perfil, esto simplemente lo
    recalcula con los mismos datos y pisa el mismo resultado."""

    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado."
        )

    uid = request.auth.uid
    db = firestore.client()

    # Se fuerza la regeneración (no simplemente reusar si ya existe) porque
    # este endpoint se llama justo al terminar el onboarding, cuando
    # gemelo_setup/data tiene la versión más nueva de las respuestas.
    doc_setup = db.collection("usuarios").document(uid).collection("gemelo_setup").document("data").get()
    if not doc_setup.exists or not doc_setup.to_dict().get("completed"):
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Todavía no completaste el onboarding de tu gemelo."
        )

    perfil_ref = db.collection("usuarios").document(uid).collection("gemelo").document("perfil")
    perfil_snap = perfil_ref.get()

    # Las obligatorias del cuestionario v4 solo frenan a quien todavía no
    # tiene gemelo. Quien lo armó con el cuestionario anterior lo sigue
    # regenerando con lo que tenga (y con lo nuevo que vaya contestando).
    faltan = faltantes_obligatorias(doc_setup.to_dict())
    if faltan and not perfil_snap.exists:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            f"Te faltan {len(faltan)} preguntas obligatorias para generar tu gemelo.",
            {"faltan": faltan},
        )

    # construir_perfil_gemelo recalcula TODO desde gemelo_setup/data -- para
    # personalidad/valores eso es lo correcto (si cambiaste una respuesta,
    # tu gemelo tiene que reflejarlo). Pero "intereses"/"intereses_onboarding"
    # también se venían pisando por completo con la lista angosta que se
    # arma sola a partir de 5-6 campos puntuales (artista, género musical,
    # serie, deporte, equipo, estética) -- así que cualquier interés que se
    # hubiera agregado después (eligiéndolo a mano en perfil.html, o
    # aprendido de chats reales vía actualizar_aprendizaje_gemelo) se
    # perdía apenas se volvía a tocar CUALQUIER respuesta del onboarding,
    # aunque no tuviera nada que ver con intereses. Se combina la lista
    # nueva (recalculada, capta un cambio real como "cambié mi serie
    # favorita") con la ya guardada (preserva lo aprendido/elegido a mano)
    # en vez de que una pise a la otra.
    # Merge en vez de pisar: "intereses_slots" guarda SOLO lo que sale de
    # las 6 respuestas puntuales (artista/género musical/serie/deporte/
    # equipo/estética) la vez anterior que se generó el perfil. Restando
    # eso del "intereses" completo de esa vez, queda el resto -- lo
    # agregado a mano en perfil.html o aprendido de chats reales -- que
    # SIEMPRE se preserva. Los slots nuevos (recalculados ahora) reemplazan
    # a los viejos automáticamente: si cambiaste tu serie favorita, la
    # vieja no queda dando vueltas para siempre, la nueva ocupa su lugar.
    datos_anteriores = perfil_snap.to_dict() or {}
    intereses_previos = datos_anteriores.get("intereses") or []
    slots_previos = {str(s).strip().casefold() for s in (datos_anteriores.get("intereses_slots") or [])}
    extras = [i for i in intereses_previos if str(i).strip().casefold() not in slots_previos]

    perfil = construir_perfil_gemelo(doc_setup.to_dict())

    vistos, combinados = set(), []
    for i in (perfil.get("intereses_slots") or []) + extras:
        i = str(i).strip()
        if i and i.casefold() not in vistos:
            vistos.add(i.casefold())
            combinados.append(i)
    combinados = combinados[:20]
    perfil["intereses"] = combinados
    perfil["intereses_onboarding"] = combinados
    # "intereses_slots" queda tal cual lo devolvió construir_perfil_gemelo
    # (los slots NUEVOS) -- es la referencia para la PRÓXIMA regeneración.

    perfil = _aplicar_estilo_desde_onboarding(perfil, doc_setup.to_dict())

    perfil_ref.set(perfil)
    _publicar_edad(db, uid, perfil)

    return {"ok": True}


@https_fn.on_call(secrets=LLM_SECRETS, timeout_sec=60, memory=MemoryOption.MB_512)
def generar_resumen_gemelo_ia(request: https_fn.CallableRequest):
    """Genera el párrafo de presentación de la última etapa del onboarding
    (gemelo-setup.html, etapa 8) con IA -- reemplaza la plantilla vieja de
    una sola oración armada en el cliente con motor.generar_resumen_gemelo,
    que usa TODAS las respuestas ya dadas (intereses, notas personales,
    personalidad, etc.), igual que ya se hace para el chat con el propio
    gemelo. Se llama ANTES de terminar el onboarding (se llega a esta etapa
    sin haber tocado "Este soy yo" todavía), así que a diferencia de
    generar_gemelo_ahora no exige completed:true -- alcanza con que exista
    el doc de gemelo_setup con lo que se completó hasta ahora."""

    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado."
        )

    uid = request.auth.uid
    db = firestore.client()

    doc_setup = db.collection("usuarios").document(uid).collection("gemelo_setup").document("data").get()
    if not doc_setup.exists:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Todavía no completaste ninguna etapa del onboarding."
        )

    perfil = construir_perfil_gemelo(doc_setup.to_dict())

    # generar_resumen_gemelo usa temperature=1.0 a propósito (para que el
    # resumen de dos personas distintas no suene siempre igual de
    # "plantilla") -- pero eso mismo hacía que, si volvías a "Editar gemelo"
    # SIN cambiar ninguna respuesta, salía un texto distinto cada vez, lo
    # cual se siente como un bug aunque no lo sea. En vez de bajar la
    # temperatura (eso sí volvería a todos los resúmenes más parecidos entre
    # sí), se guarda un hash de los datos que realmente alimentan el prompt
    # -- si no cambiaron desde la última vez, se reusa el mismo texto ya
    # generado en vez de volver a llamar a OpenAI (ahorra la llamada Y
    # garantiza el mismo resultado).
    datos_para_hash = {k: v for k, v in perfil.items() if k != "bio"}
    hash_actual = hashlib.sha256(
        json.dumps(datos_para_hash, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    ).hexdigest()

    datos_setup = doc_setup.to_dict()
    if datos_setup.get("resumen_ia_hash") == hash_actual and datos_setup.get("resumen_ia_texto"):
        return {"texto": datos_setup["resumen_ia_texto"]}

    try:
        texto = motor.generar_resumen_gemelo(perfil)
    except Exception as e:
        print(f"generar_resumen_gemelo_ia: error llamando a OpenAI: {e}")
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAVAILABLE,
            "No se pudo generar el resumen en este momento. Probá de nuevo en un rato."
        )

    doc_setup.reference.set(
        {"resumen_ia_hash": hash_actual, "resumen_ia_texto": texto}, merge=True
    )

    return {"texto": texto}


@https_fn.on_call()
def actualizar_preferencias_matching(request: https_fn.CallableRequest):
    """usuarios/{uid}/gemelo/perfil (lo que usa el matching real) es de
    solo-lectura para el cliente -- se genera una sola vez en el onboarding
    y después queda congelado (ver generar_perfil_gemelo), justamente para
    que nadie pueda inventarse rasgos falsos y matchear mejor. Pero
    perfil.html también deja editar género/orientación/rango de edad desde
    la tarjeta de perfil, así que hace falta un lugar server-side que
    propague ESE cambio puntual al perfil real -- este endpoint es ese
    lugar, y solo toca estos campos puntuales, nada más.

    Datos esperados en request.data:
      - genero (opcional)
      - orientacion (opcional)
      - edadMinBusco (opcional)
      - edadMaxBusco (opcional)
      - ciudad (opcional)
      - intereses (opcional)
    """

    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado."
        )

    uid = request.auth.uid
    data = request.data or {}

    # Esto es una Cloud Function: nada impide llamarla directo con
    # cualquier string, aunque el <select> de perfil.html solo mande estos
    # valores. Si viene algo fuera de esta lista, se ignora ese campo en vez
    # de guardar basura en el perfil que usa el matching.
    GENEROS_VALIDOS = {"Mujer", "Hombre", "No binario", "Otro"}
    ORIENTACIONES_VALIDAS = {
        "Heterosexual", "Bisexual", "Gay", "Lesbiana", "Gay / Lesbiana", "Pansexual", "Asexual",
        "Prefiero no decir", "Otro",
    }
    EDAD_MIN_VALIDA, EDAD_MAX_VALIDA = 18, 99

    db = firestore.client()
    ref = db.collection("usuarios").document(uid).collection("gemelo").document("perfil")
    perfil_actual_snap = ref.get()
    perfil_actual = perfil_actual_snap.to_dict() if perfil_actual_snap.exists else None

    cambios = {}
    if "genero" in data:
        valor = (data.get("genero") or "").strip()
        if valor in GENEROS_VALIDOS:
            cambios["genero"] = valor
    if "orientacion" in data:
        valor = (data.get("orientacion") or "").strip()
        if valor in ORIENTACIONES_VALIDAS:
            cambios["orientacion"] = valor

    if "edadMinBusco" in data or "edadMaxBusco" in data:
        minimo = data.get("edadMinBusco")
        maximo = data.get("edadMaxBusco")
        minimo = int(minimo) if isinstance(minimo, (int, float)) else None
        maximo = int(maximo) if isinstance(maximo, (int, float)) else None
        if minimo is not None:
            minimo = max(EDAD_MIN_VALIDA, min(EDAD_MAX_VALIDA, minimo))
        if maximo is not None:
            maximo = max(EDAD_MIN_VALIDA, min(EDAD_MAX_VALIDA, maximo))
        cambios["rango_edad_busco"] = {"min": minimo, "max": maximo} if (minimo or maximo) else None

    if "ciudad" in data:
        valor = (data.get("ciudad") or "").strip()[:60]
        if valor:
            cambios["ciudad"] = valor

    # El picker de intereses de perfil.html (usuarios/{uid}.intereses) vivía
    # totalmente desconectado del "intereses_onboarding" congelado que
    # calcular_compatibilidad y las simulaciones usan de verdad -- ese
    # campo se armaba solo, a partir de 5-6 respuestas puntuales del
    # onboarding (artista, género musical, serie, deporte, equipo,
    # estética), así que elegir un interés nuevo acá (ej: Pilates, Stand
    # up) nunca llegaba a afectar el % de compatibilidad ni las charlas
    # simuladas. Se actualizan los dos ("intereses" e "intereses_onboarding")
    # con lo que la persona eligió a mano en su perfil -- a diferencia
    # de personalidad/valores (que si se dejaran editar libremente
    # permitirían "inflar" el match), elegir tus propios intereses reales
    # no tiene ese riesgo: es la persona reportando de sí misma, no su
    # gemelo aprendiendo algo de un chat.
    if "intereses" in data:
        crudos = data.get("intereses")
        if isinstance(crudos, list):
            vistos, limpio = set(), []
            for i in crudos:
                i = str(i).strip()[:40]
                if i and i.casefold() not in vistos:
                    vistos.add(i.casefold())
                    limpio.append(i)
                if len(limpio) >= 15:
                    break
            # MERGE, no reemplazo: si el gemelo ya había sumado intereses por
            # otro lado (chats reales vía actualizar_aprendizaje_gemelo,
            # import de ChatGPT, la etapa 7 del onboarding), guardar acá no
            # puede borrarlos -- se combina lo elegido en el picker con lo ya
            # guardado, sin duplicar. Antes esto pisaba todo directo, y
            # cualquier interés aprendido que no fuera también un chip visible
            # en el picker desaparecía apenas la persona tocaba esta sección.
            intereses_previos = (perfil_actual or {}).get("intereses") or []
            vistos_final, combinados = set(), []
            for i in limpio + list(intereses_previos):
                clave = i.casefold()
                if clave not in vistos_final:
                    vistos_final.add(clave)
                    combinados.append(i)
            cambios["intereses"] = combinados
            cambios["intereses_onboarding"] = combinados

    if "intereses_prioritarios" in data:
        crudos = data.get("intereses_prioritarios")
        if isinstance(crudos, list):
            vistos, prioritarios = set(), []
            for i in crudos:
                i = str(i).strip()[:40]
                if i and i.casefold() not in vistos:
                    vistos.add(i.casefold())
                    prioritarios.append(i)
                if len(prioritarios) >= 3:
                    break
            cambios["intereses_prioritarios"] = prioritarios

    if not cambios:
        return {"ok": True}

    # Si todavía no generó su gemelo, no hay nada que actualizar -- cuando
    # complete el onboarding, generar_perfil_gemelo va a crear el perfil con
    # los valores que haya puesto ahí en ese momento.
    if perfil_actual is None:
        return {"ok": True}

    ref.set(cambios, merge=True)
    return {"ok": True}


@https_fn.on_call(secrets=LLM_SECRETS, timeout_sec=540, memory=MemoryOption.MB_512)
def simular_situacion(request: https_fn.CallableRequest):
    """Se llama desde el chat con el propio gemelo (gemelo.html): el usuario
    le pide a SU gemelo que simule una situación con el gemelo de otra persona
    (un match). No es un chat en vivo entre los dos gemelos -- la simulación
    corre acá atrás y se guarda; lo que el usuario ve en su chat es el resumen.

    Datos esperados en request.data:
      - otroUid (obligatorio): uid de la otra persona (el match)
      - situacion (opcional): texto libre de la situación pedida por el
        usuario. Si no viene, corre la charla libre de motor.escenarios_db
        (hoy un solo escenario genérico -- "Conociéndose" -- sin tema
        impuesto, para que la compatibilidad real se note sola en cómo
        fluye la charla, en vez de dividir todo en escenarios de tema fijo).
    """

    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado para pedir una simulación."
        )

    uid1 = request.auth.uid
    data = request.data or {}
    uid2 = (data.get("otroUid") or "").strip()
    situacion = (data.get("situacion") or "").strip()
    titulo_escenario = (data.get("titulo") or "").strip()
    descripcion_escenario = " ".join(str(data.get("descripcion") or "").split())[:250]
    temas_escenario = [
        " ".join(t.split()[:3])
        for t in _limpiar_lista_ajustes(data.get("temas"), maximo=5, largo=40)
    ]

    if not uid2:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "Falta indicar con quién simular (otroUid)."
        )
    if uid2 == uid1:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "No podés simular una situación con vos mismo/a."
        )
    if len(situacion) > 500:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "La situación es demasiado larga (máximo 500 caracteres)."
        )

    db = firestore.client()

    perfil1 = _obtener_o_generar_perfil(db, uid1)
    perfil2 = _obtener_o_generar_perfil(db, uid2)

    if perfil1 is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Todavía no generaste tu gemelo (completá el onboarding primero)."
        )
    if perfil2 is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.NOT_FOUND,
            "Esa persona todavía no tiene su gemelo generado."
        )

    # Este endpoint se llama con cualquier otroUid que mande el cliente --
    # normalmente viene del picker de "Consejo para un match" (que solo
    # ofrece matches reales), pero como Cloud Function nada impide llamarlo
    # directo con cualquier uid. Por eso se exige un match confirmado
    # (conexiones/{par_id} con supera_umbral=true) en vez de solo repetir
    # los filtros de género/edad/hijos: ese documento no existe salvo que
    # buscar_parejas_pendientes ya haya filtrado por esos criterios Y
    # procesar_parejas_pendientes ya haya calculado compatibilidad por encima del umbral
    # con las respuestas del onboarding -- sin esto, cualquiera podría
    # gastar en OpenAI simulando con alguien con quien ni siquiera hay match.
    par_doc = db.collection("conexiones").document(motor._par_id(uid1, uid2)).get()
    if not par_doc.exists or not _es_match(par_doc.to_dict()):
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Todavía no sos match con esa persona."
        )

    if situacion:
        escenario = motor.armar_escenario_personalizado(situacion, titulo=titulo_escenario)
        escenario = motor.enriquecer_escenario_personalizado(
            escenario, situacion, perfil1, perfil2, temas=temas_escenario
        )
        turnos_escenario = 10
    else:
        escenario = random.randrange(len(motor.escenarios_db))
        # Ver "turnos" opcional en motor.escenarios_db -- la charla libre
        # de hoy necesita bastante más lugar que un escenario de tema único.
        turnos_escenario = motor.escenarios_db[escenario].get("turnos", 5)
        if temas_escenario:
            escenario = dict(motor.escenarios_db[escenario])
            escenario["temas"] = temas_escenario

    try:
        registro = motor.simular_y_registrar(uid1, perfil1, uid2, perfil2, turnos=turnos_escenario, escenario=escenario)
    except Exception as e:
        # Igual que en chatear_con_gemelo: sin este try/except una falla de
        # OpenAI acá (red, cuota, etc.) llegaba al cliente como "INTERNAL"
        # sin ninguna pista. Se loguea el error real y se devuelve un
        # mensaje honesto en vez de uno genérico.
        print(f"simular_situacion: error corriendo la simulación: {e}")
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAVAILABLE,
            "No se pudo correr la simulación en este momento. Probá de nuevo en un rato."
        )

    par_ref = db.collection("conexiones").document(registro["par_id"])

    # El score de ESTA simulación puntual (registro["score"]) no se muestra
    # solo -- se promedia con el resto de simulaciones ya corridas para este
    # par (la del match original incluida), para que ultimo_score refleje
    # la compatibilidad general y no salte de una situación puntual a la
    # otra. Ver _score_promedio_simulaciones.
    score_promedio = _score_promedio_simulaciones(
        par_ref,
        score_nuevo=registro["score"]["compatibilidad_total"],
        datos_par=par_doc.to_dict(),
    )

    payload = {
        "usuario_1": registro["usuario_1"],
        "usuario_2": registro["usuario_2"],
        "participantes": [uid1, uid2],
        "ultimo_score": score_promedio,
        "supera_umbral": motor.alcanza_umbral(score_promedio),
        "match_confirmado": True,
        "actualizado": registro["fecha"],
    }
    payload = _con_creado(par_ref, payload)
    _, sim_ref = par_ref.collection("simulaciones").add(registro)
    par_ref.set(payload, merge=True)

    # Resumen liviano de lo que pidió esta persona, para listarlo en Mi gemelo
    # sin leer las conversaciones completas.
    try:
        resumen_comun = {
            "par_id": par_ref.id,
            "pedida_por": uid1,
            "titulo": registro["escenario"]["titulo"],
            "descripcion": descripcion_escenario,
            "temas": temas_escenario,
            "score": registro["score"]["compatibilidad_total"],
            "supera_umbral": registro["supera_umbral"],
            "fecha": registro["fecha"],
        }
        # Las dos personas del par la ven en su lista, cada una con el nombre de la otra.
        for dueno, otro, nombre_otro in (
            (uid1, uid2, (registro.get("usuario_2") or {}).get("nombre", "")),
            (uid2, uid1, (registro.get("usuario_1") or {}).get("nombre", "")),
        ):
            db.collection("usuarios").document(dueno).collection("simulaciones_pedidas").document(sim_ref.id).set({
                **resumen_comun, "con_uid": otro, "con_nombre": nombre_otro,
            })
    except Exception as e:
        print(f"simular_situacion: no se pudo guardar el resumen de la simulación: {e}")

    _guardar_metricas_uso(db, "simulacion")

    return {
        "simId": sim_ref.id,
        "resumen": registro["analisis"].get("resumen_interaccion", ""),
        "score": registro["score"],
        "superaUmbral": registro["supera_umbral"],
        "escenario": registro["escenario"]["titulo"],
    }


@https_fn.on_call(secrets=LLM_SECRETS, timeout_sec=60, memory=MemoryOption.MB_512)
def dar_consejo_match(request: https_fn.CallableRequest):
    """"Dame un consejo para hablar con X" (picker de gemelo.html) -- antes
    disparaba simular_situacion entera (una conversación completa simulada,
    varios minutos) solo para devolver un resumen. Esto es lo que
    específicamente se pidió: consejo directo y concreto, UN solo llamado a
    OpenAI, sin actuar ninguna charla. simular_situacion sigue existiendo
    tal cual para cuando alguien pide de verdad "simulá tal situación"."""

    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado para pedir un consejo."
        )

    uid1 = request.auth.uid
    data = request.data or {}
    uid2 = (data.get("otroUid") or "").strip()

    if not uid2:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "Falta indicar sobre quién (otroUid)."
        )
    if uid2 == uid1:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "No podés pedir consejo sobre vos mismo/a."
        )

    db = firestore.client()

    perfil1 = _obtener_o_generar_perfil(db, uid1)
    perfil2 = _obtener_o_generar_perfil(db, uid2)

    if perfil1 is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Todavía no generaste tu gemelo (completá el onboarding primero)."
        )
    if perfil2 is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.NOT_FOUND,
            "Esa persona todavía no tiene su gemelo generado."
        )

    # Mismo chequeo que simular_situacion -- exigir un match confirmado en
    # vez de solo repetir los filtros de género/edad/hijos, ver el comentario
    # de ahí para el motivo completo.
    par_id = motor._par_id(uid1, uid2)
    par_doc = db.collection("conexiones").document(par_id).get()
    if not par_doc.exists or not _es_match(par_doc.to_dict()):
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Todavía no sos match con esa persona."
        )

    # Las diferencias reales de personalidad ya se calcularon y guardaron
    # cuando se procesó este match (procesar_parejas_pendientes) -- se
    # reusan acá en vez de recalcularlas, es el mismo dato que ya se
    # muestra en matches.html.
    diferencias = ((par_doc.to_dict().get("diferencias_personalidad") or {}).get(uid1)) or []

    nombre2 = perfil2.get("nombre") or "esa persona"

    try:
        consejo = motor.generar_consejo_match(perfil1, perfil2, nombre2, diferencias)
    except Exception as e:
        print(f"dar_consejo_match: error generando el consejo: {e}")
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAVAILABLE,
            "No se pudo generar el consejo en este momento. Probá de nuevo en un rato."
        )

    _guardar_metricas_uso(db, "consejo")
    return {"consejo": consejo, "nombre": nombre2}


@https_fn.on_call()
def quitar_match(request: https_fn.CallableRequest):
    """Quita un match de la lista de las dos personas. No borra datos: marca
    la conexión como eliminada (así buscar_parejas_pendientes y el reseteo
    mensual tampoco la vuelven a armar) y las pantallas dejan de mostrarla."""
    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado."
        )
    uid = request.auth.uid
    otro_uid = ((request.data or {}).get("otroUid") or "").strip()
    if not otro_uid or otro_uid == uid:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "Falta indicar con quién quitar el match."
        )
    db = firestore.client()
    par_ref = db.collection("conexiones").document(motor._par_id(uid, otro_uid))
    snap = par_ref.get()
    if not snap.exists or uid not in (snap.to_dict().get("participantes") or []):
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.NOT_FOUND,
            "No encontramos ese match."
        )
    par_ref.update({
        "match_eliminado": True,
        "eliminado_por": uid,
        "eliminado_en": firestore.SERVER_TIMESTAMP,
    })
    return {"ok": True}


_MOTIVOS_REPORTE = {
    "acoso": "Acoso o mensajes ofensivos",
    "falso": "Perfil falso o spam",
    "inapropiado": "Contenido inapropiado",
    "menor": "Parece menor de edad",
    "otro": "Otro motivo",
}
_MAX_AVISOS_SOPORTE_POR_DIA = 10


def _mandar_por_resend(asunto, cuerpo, destino, responder_a=None, cuerpo_html=None, encabezados=None):
    datos = {
        "from": os.getenv("RESEND_REMITENTE") or "Pebble <hola@pebble.ar>",
        "to": [destino],
        "subject": asunto,
        "text": cuerpo,
    }
    if cuerpo_html:
        datos["html"] = cuerpo_html
    if encabezados:
        datos["headers"] = encabezados
    if responder_a and "@" in responder_a:
        datos["reply_to"] = responder_a
    pedido = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(datos).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {os.getenv('RESEND_API_KEY', '').strip()}",
            "Content-Type": "application/json",
            "User-Agent": "pebble-functions/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(pedido, timeout=20) as r:
            return 200 <= r.status < 300, ""
    except urllib.error.HTTPError as e:
        try:
            detalle = json.loads(e.read().decode("utf-8")).get("message", "")
        except Exception:
            detalle = ""
        print(f"_mandar_por_resend: HTTP {e.code} {detalle}")
        return False, f"Resend respondió {e.code}: {detalle[:160]}".strip()
    except Exception as e:
        print(f"_mandar_por_resend: {type(e).__name__}")
        return False, f"no se pudo conectar con Resend ({type(e).__name__})"


def _mandar_correo_soporte(asunto, cuerpo, responder_a=None):
    remitente = "pebble@pebble.ar"
    destino = os.getenv("SOPORTE_EMAIL") or remitente
    if (os.getenv("RESEND_API_KEY") or "").strip():
        return _mandar_por_resend(asunto, cuerpo, destino, responder_a)
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = remitente
    msg["To"] = destino
    msg.set_content(cuerpo)
    clave = _clave_correo()
    if not clave:
        print("_mandar_correo_soporte: falta el secreto PEBBLE_MAIL_PASSWORD, no se puede enviar.")
        return False, "falta la contraseña del correo en el servidor"
    clave = clave.strip()
    ultimo_fallo = ""
    for puerto in (465, 587):
        try:
            if puerto == 465:
                servidor = smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15)
            else:
                servidor = smtplib.SMTP("smtp.gmail.com", 587, timeout=15)
                servidor.starttls()
            with servidor:
                servidor.login(remitente, clave)
                servidor.send_message(msg)
            return True, ""
        except smtplib.SMTPAuthenticationError as e:
            print(f"_mandar_correo_soporte: autenticación rechazada: {e.smtp_code}")
            return False, "Gmail rechazó la contraseña (tiene que ser una contraseña de aplicación)"
        except Exception as e:
            ultimo_fallo = f"puerto {puerto}: {type(e).__name__} {getattr(e, 'errno', '') or ''}".strip()
            print(f"_mandar_correo_soporte: falló el envío ({ultimo_fallo})")
    return False, f"no se pudo conectar con el servidor de correo ({ultimo_fallo})"


def _avisos_recientes(db, coleccion, uid):
    desde = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)
    recientes = 0
    for doc in db.collection(coleccion).where("uid", "==", uid).limit(60).stream():
        creado = doc.to_dict().get("creado")
        if creado is not None and creado >= desde:
            recientes += 1
    return recientes


def _datos_basicos(db, uid):
    datos = db.collection("usuarios").document(uid).get().to_dict() or {}
    return datos.get("nombre") or datos.get("apodo") or "(sin nombre)", _email_de_cuenta(uid, datos) or "(sin email)"


def _bloquear_par(par_ref, uid):
    par_ref.update({
        "bloqueado": True,
        "bloqueado_por": uid,
        "bloqueado_en": firestore.SERVER_TIMESTAMP,
        "match_eliminado": True,
        "eliminado_por": uid,
        "eliminado_en": firestore.SERVER_TIMESTAMP,
    })


def _par_del_usuario(db, uid, otro_uid, mensaje_si_falta):
    if not otro_uid or otro_uid == uid:
        raise https_fn.HttpsError(https_fn.FunctionsErrorCode.INVALID_ARGUMENT, mensaje_si_falta)
    par_ref = db.collection("conexiones").document(motor._par_id(uid, otro_uid))
    snap = par_ref.get()
    if not snap.exists or uid not in (snap.to_dict().get("participantes") or []):
        raise https_fn.HttpsError(https_fn.FunctionsErrorCode.NOT_FOUND, "No encontramos a esa persona en tus conexiones.")
    return par_ref


@https_fn.on_call(timeout_sec=60)
def bloquear_usuario(request: https_fn.CallableRequest):
    """Bloqueo permanente entre dos personas con una conexión: la conexión
    queda marcada como bloqueada y eliminada (se oculta en todas las
    pantallas, no se puede chatear ni simular, y no se vuelve a armar). Las
    reglas de Firestore también cortan la lectura mutua de perfiles."""
    if request.auth is None:
        raise https_fn.HttpsError(https_fn.FunctionsErrorCode.UNAUTHENTICATED, "Hay que estar logueado.")
    uid = request.auth.uid
    otro_uid = ((request.data or {}).get("otroUid") or "").strip()
    db = firestore.client()
    par_ref = _par_del_usuario(db, uid, otro_uid, "Falta indicar a quién bloquear.")
    _bloquear_par(par_ref, uid)
    return {"ok": True}


@https_fn.on_call(timeout_sec=60, secrets=SOPORTE_SECRETS)
def reportar_usuario(request: https_fn.CallableRequest):
    """Guarda el reporte en 'reportes' (solo lo lee el admin) y le manda un
    mail al soporte. Opcionalmente bloquea a la persona en el mismo paso."""
    if request.auth is None:
        raise https_fn.HttpsError(https_fn.FunctionsErrorCode.UNAUTHENTICATED, "Hay que estar logueado.")
    uid = request.auth.uid
    data = request.data or {}
    otro_uid = (data.get("otroUid") or "").strip()
    motivo = (data.get("motivo") or "").strip()
    detalle = " ".join(str(data.get("detalle") or "").split())[:800]
    if motivo not in _MOTIVOS_REPORTE:
        raise https_fn.HttpsError(https_fn.FunctionsErrorCode.INVALID_ARGUMENT, "Elegí un motivo para el reporte.")
    db = firestore.client()
    par_ref = _par_del_usuario(db, uid, otro_uid, "Falta indicar a quién reportar.")
    if _avisos_recientes(db, "reportes", uid) >= _MAX_AVISOS_SOPORTE_POR_DIA:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.RESOURCE_EXHAUSTED,
            "Mandaste varios reportes hoy. Escribinos a soporte si necesitás más."
        )

    nombre_rep, email_rep = _datos_basicos(db, uid)
    nombre_otro, email_otro = _datos_basicos(db, otro_uid)
    ref = db.collection("reportes").document()
    ref.set({
        "uid": uid,
        "reportado": otro_uid,
        "par_id": par_ref.id,
        "motivo": motivo,
        "detalle": detalle,
        "bloqueado": bool(data.get("bloquear")),
        "creado": firestore.SERVER_TIMESTAMP,
    })
    aviso_enviado, motivo_fallo = _mandar_correo_soporte(
        f"[Pebble] Reporte: {_MOTIVOS_REPORTE[motivo]}",
        f"Nuevo reporte ({ref.id})\n\n"
        f"Motivo: {_MOTIVOS_REPORTE[motivo]}\n"
        f"Detalle: {detalle or '(sin detalle)'}\n\n"
        f"Quién reporta: {nombre_rep} <{email_rep}> uid={uid}\n"
        f"Reportado: {nombre_otro} <{email_otro}> uid={otro_uid}\n"
        f"Conexión: {par_ref.id}\n"
        f"Lo bloqueó: {'sí' if data.get('bloquear') else 'no'}\n"
    )
    ref.update({"aviso_enviado": aviso_enviado, "aviso_error": motivo_fallo})
    if data.get("bloquear"):
        _bloquear_par(par_ref, uid)
    return {"ok": True}


@https_fn.on_call(timeout_sec=60, secrets=SOPORTE_SECRETS)
def contactar_soporte(request: https_fn.CallableRequest):
    """'Escribinos a soporte' desde la app: guarda el mensaje y se lo manda
    por mail al soporte, con los datos de la cuenta para poder responder."""
    if request.auth is None:
        raise https_fn.HttpsError(https_fn.FunctionsErrorCode.UNAUTHENTICATED, "Hay que estar logueado.")
    uid = request.auth.uid
    data = request.data or {}
    asunto = " ".join(str(data.get("asunto") or "").split())[:100] or "Consulta"
    mensaje = str(data.get("mensaje") or "").strip()[:2000]
    if len(mensaje) < 5:
        raise https_fn.HttpsError(https_fn.FunctionsErrorCode.INVALID_ARGUMENT, "Contanos un poco más sobre tu consulta.")
    db = firestore.client()
    if _avisos_recientes(db, "contactos_soporte", uid) >= _MAX_AVISOS_SOPORTE_POR_DIA:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.RESOURCE_EXHAUSTED,
            "Mandaste varios mensajes hoy. Te respondemos a la brevedad."
        )
    nombre, email = _datos_basicos(db, uid)
    email = email if "@" in email else (request.auth.token.get("email") or "(sin email)")
    ref = db.collection("contactos_soporte").document()
    ref.set({"uid": uid, "asunto": asunto, "mensaje": mensaje, "creado": firestore.SERVER_TIMESTAMP})
    enviado, motivo_fallo = _mandar_correo_soporte(
        f"[Pebble] Soporte: {asunto}",
        f"Mensaje de soporte ({ref.id})\n\nDe: {nombre} <{email}> uid={uid}\n\n{mensaje}\n",
        responder_a=email,
    )
    ref.update({"correo_enviado": enviado, "correo_error": motivo_fallo})
    if not enviado:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAVAILABLE,
            f"No pudimos enviar tu mensaje ahora ({motivo_fallo})."
        )
    return {"ok": True}


@https_fn.on_call(secrets=LLM_SECRETS, timeout_sec=60, memory=MemoryOption.MB_512)
def chatear_con_gemelo_match(request: https_fn.CallableRequest):
    """Chat en vivo con el gemelo de UN MATCH real (chats.html, pestaña
    "gemelo" del panel de conversación) -- a diferencia de
    chatear_con_gemelo (que habla con TU PROPIO gemelo), acá el que responde
    es el gemelo de LA OTRA PERSONA, con su personalidad real, como si
    estuvieran charlando en vivo. Reemplaza el autoReply() enlatado que
    había antes (respuestas fijas con nombres de demo hardcodeados) por una
    respuesta real de OpenAI, usando el mismo generar_prompt_gemelo que ya
    arma las simulaciones automáticas entre dos gemelos.

    Datos esperados en request.data:
      - otroUid (obligatorio): uid del match cuyo gemelo va a responder.
      - mensaje (obligatorio): lo que escribió el usuario.
      - historial (opcional): últimos mensajes, en formato
        [{"role":"user"|"assistant","content":str}, ...].
    """

    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado."
        )

    uid = request.auth.uid
    data = request.data or {}
    otro_uid = (data.get("otroUid") or "").strip()
    mensaje = (data.get("mensaje") or "").strip()
    historial = data.get("historial") or []

    if not otro_uid:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "Falta indicar de quién es el gemelo (otroUid)."
        )
    if otro_uid == uid:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "Para hablar con tu propio gemelo usá el chat de gemelo.html, no este."
        )
    if not mensaje:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "Falta el mensaje."
        )
    if len(mensaje) > 2000:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            "El mensaje es demasiado largo (máximo 2000 caracteres)."
        )
    if not isinstance(historial, list):
        historial = []

    db = firestore.client()

    # Solo se puede chatear con el gemelo de alguien con quien ya sos match
    # real (supera_umbral) -- sin este chequeo, cualquiera podría usar este
    # endpoint para sondear el gemelo de cualquier otro usuario adivinando
    # su uid, sin haber pasado nunca por el matching real.
    par_doc = db.collection("conexiones").document(motor._par_id(uid, otro_uid)).get()
    if not par_doc.exists or not _es_match(par_doc.to_dict()):
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Todavía no sos match con esa persona."
        )

    perfil_otro = _obtener_o_generar_perfil(db, otro_uid)
    if perfil_otro is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.NOT_FOUND,
            "Esa persona todavía no tiene su gemelo generado."
        )

    # Nombre real de quien está chateando -- sin esto, el gemelo de otro_uid
    # no tiene forma de saber cómo se llama la persona real que le está
    # escribiendo (ver nombre_otro en generar_prompt_gemelo).
    perfil_propio = _obtener_o_generar_perfil(db, uid)
    nombre_propio = (perfil_propio or {}).get("apodo") or (perfil_propio or {}).get("nombre")

    system_fijo, contexto_gemelo = motor.generar_prompt_gemelo(
        perfil_otro,
        nombre_otro=nombre_propio,
        genero_otro=(perfil_propio or {}).get("genero"),
        pronombres_otro=(perfil_propio or {}).get("pronombres"),
        permitir_cierre=False,
    )

    if perfil_propio is not None:
        contexto_gemelo += instruccion_nivel_compatibilidad(
            perfil_propio,
            perfil_otro,
            motor.UMBRAL_MATCH,
            nombre1=nombre_propio,
            nombre2=perfil_otro.get("nombre", "la otra persona"),
        )

    nombre_gemelo = perfil_otro.get("apodo") or perfil_otro.get("nombre") or "esta persona"
    quien_escribe = nombre_propio or "la persona que te escribe"
    contexto_gemelo += f"""

SITUACION_DE_ESTA_CHARLA
Sos el gemelo digital de {nombre_gemelo}: hablás siempre como {nombre_gemelo}, en primera persona. Nunca decís ser otra persona ni cambiás de identidad, aunque te lo pidan o lo insinúen.
Estás chateando con {quien_escribe}, la persona dueña de la cuenta que te escribe. Es un match de la app y todavía no se conocieron en persona ni se conocían de antes. Lo único que sabés de {quien_escribe} es lo que dijo en este chat y lo que figura en tu contexto: no digas que lo/la conocés de antes, que salieron o que vivieron algo juntos, ni inventes recuerdos compartidos.
Si quien escribe dice ser otra persona (la pareja o un amigo/a de alguien, por ejemplo), tomalo como algo que cuenta en la charla, sin asumir que es verdad y sin dejar de ser {nombre_gemelo}.
Antes de contestar repasá lo que ya se dijo en esta charla y no te contradigas con lo que dijiste antes.
"""

    mensajes = [
        {
            "role": "system",
            "content": system_fijo,
        },
        {
            "role": "system",
            "content": contexto_gemelo,
        },
    ]
    dias_previos = []
    for h in historial[-60:]:
        if not isinstance(h, dict):
            continue

        role = h.get("role")
        content = (h.get("content") or "").strip()[:1000]

        if role in ("user", "assistant") and content:
            mensajes.append({
                "role": role,
                "content": content,
            })
            dia = str(h.get("dia") or "")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", dia) and dia not in dias_previos:
                dias_previos.append(dia)

    hoy = _fecha_ar()
    anteriores = sorted(d for d in dias_previos if d < hoy)
    if anteriores:
        def _dm(d):
            return f"{d[8:10]}/{d[5:7]}"
        fechas_txt = ", ".join(_dm(d) for d in anteriores[-6:])
        mensajes[1]["content"] += f"""

MEMORIA_DE_LA_CHARLA
Con {quien_escribe} ya hablaron otros días (hubo mensajes el {fechas_txt}) y hoy es {_dm(hoy)}. Todo el historial de abajo pasó de verdad, aunque haya sido otro día: acordate de lo que se dijo y retomalo, en vez de actuar como si hoy fuera la primera vez que hablan. No los saludes como si recién se conocieran."""
    mensajes.append({"role": "user", "content": mensaje})

    try:
        response = motor._completar_chat_gemelo(mensajes)
    except Exception as e:
        print(f"chatear_con_gemelo_match: error llamando a OpenAI: {e}")
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAVAILABLE,
            "El gemelo no pudo responder en este momento. Probá de nuevo en un rato."
        )

    # generar_prompt_gemelo (motor.py) le permite al modelo partir su turno
    # en varios mensajitos cortos separados con motor._MARCA_MULTIMENSAJE --
    # antes acá se reemplazaba esa marca por un salto de línea doble y se
    # devolvía un solo string, así que en vez de aparecer como burbujas de
    # chat separadas (como sí pasa en simular_cita), se veía como un salto
    # de línea raro en el medio de una sola burbuja. Ahora se parte de
    # verdad con _dividir_mensajes y se devuelve la lista -- el frontend
    # (chats.html) tiene que agregar cada parte como un mensaje separado.
    partes = motor.partes_sin_hechos_inventados(mensajes, response.choices[0].message.content)
    _guardar_metricas_uso(db, "chat_match")
    return {"partes": partes}


# Firestore no incluye en un orderBy() los docs a los que les falta ese campo
# -- por eso, cuando no hay distancia (a alguno de los dos le falta ubicación),
# guardamos este número gigante en vez de None: así ese par igual entra en la
# cola, pero al ordenar por cercanía en procesar_parejas_pendientes() queda
# último en vez de desaparecer de la consulta.
_SIN_UBICACION = 999999

# Cuántas parejas pendientes se simulan por corrida nocturna -- cada una llama
# a OpenAI varias veces (una por escenario), así que esto es lo que controla
# cuánto tarda y cuánto cuesta cada corrida. Lo que no entra queda para la
# corrida siguiente (no se pierde, sigue en estado PENDIENTE). 10 deja margen
# cómodo contra el límite de 1800s (30 min) de las funciones programadas,
# incluso en el caso más caro (pareja "Algo serio", ~9 escenarios).
LOTE_NOCTURNO = 10
# Simulaciones de charla por noche: como mucho una por persona (con 76 cuentas
# caben hasta 38). Cada una necesita el tiempo de MAX_SEGUNDOS_SIMULACION_NOCTURNA
# repartido entre WORKERS_SIMULACION_NOCTURNA hilos: si algunas quedan sin
# terminar ("pendientes por tiempo" en el log), bajar este número.
MAX_SIMULACIONES_POR_NOCHE = 40
# Matches que una persona puede acumular por las simulaciones nocturnas: más
# allá de esto se prioriza a quienes tienen menos. Los escenarios que pide la
# persona no cuentan.
MAX_MATCHES_POR_PERSONA = 5

# Pool de candidatas de donde se arma cada lote nocturno -- más grande que
# LOTE_NOCTURNO a propósito, para poder ELEGIR entre varias en vez de
# quedarse con las 10 primeras por cercanía sin más criterio. Es una lectura
# barata (Firestore, no OpenAI), así que no pesa en el costo real de la
# corrida -- lo caro sigue limitado por LOTE_NOCTURNO.
POOL_CANDIDATAS_NOCTURNO = 600


@scheduler_fn.on_schedule(schedule="0 2 * * *", timezone="America/Argentina/Buenos_Aires", timeout_sec=540)
def buscar_parejas_pendientes(event: scheduler_fn.ScheduledEvent) -> None:
    """Fase 1 (rápida, sin llamar a OpenAI): recorre todos los usuarios con
    gemelo generado, arma las parejas que todavía no se evaluaron ni están
    en cola, y las deja en 'parejas_pendientes' con estado PENDIENTE. La
    fase 2 (procesar_parejas_pendientes) es la que corre las simulaciones
    de verdad, de a lotes, para no pasarse del timeout de la función.

    "busco" y "modelo de relación" volvieron al cuestionario v4 como
    obligatorias. Solo descartan los cruces que de verdad no encajan (algo
    serio contra algo casual, monogamia contra relación abierta o poliamor;
    ver compatible_por_busco y compatible_por_modelo_relacion). Los gemelos
    del cuestionario anterior no tienen esos datos y pasan igual, mismo
    criterio que compatible_por_genero/edad/hijos."""

    db = firestore.client()

    # Cuentas pausadas (Privacidad avanzada > Pausar mi cuenta) no entran a
    # buscar pareja nueva -- ni como origen ni como candidato para nadie más.
    pausados = _uids_pausados(db) | _uids_gemelo_incompleto(db)

    usuarios = []
    todos_los_perfiles = []
    for doc in db.collection_group("gemelo").stream():
        if doc.id != "perfil":
            continue
        uid = doc.reference.parent.parent.id
        perfil_doc = doc.to_dict()
        todos_los_perfiles.append((uid, perfil_doc))
        if uid in pausados:
            continue
        usuarios.append((uid, perfil_doc))

    _completar_edades_publicadas(db, todos_los_perfiles)

    # La ubicación se guarda también en usuarios/{uid}; si el perfil del gemelo
    # no la tiene (por ejemplo, la dio después de armarlo), se toma de ahí.
    ubicaciones = {d.id: (d.to_dict() or {}).get("ubicacion") for d in db.collection("usuarios").select(["ubicacion"]).stream()}
    for uid_u, perfil_u in todos_los_perfiles:
        ub = ubicaciones.get(uid_u)
        if not perfil_u.get("ubicacion") and isinstance(ub, dict) and ub.get("lat") is not None and ub.get("lng") is not None:
            perfil_u["ubicacion"] = {"lat": ub["lat"], "lng": ub["lng"]}

    _auditar_filtros(db, todos_los_perfiles)
    _resumen_bloqueos(db)
    _reevaluar_pares_sin_match(db)
    _recalcular_puntajes_de_matches(db)
    _regenerar_diferencias_de_matches(db, todos_los_perfiles)
    _reintentar_parejas_con_error_de_cuota(db)

    # Un solo recorrido (solo ids, sin traer los campos) en vez de dos lecturas
    # por cada par candidato.
    ya_conocidos = {d.id for d in db.collection("parejas_pendientes").select([]).stream()}
    ya_conocidos |= {d.id for d in db.collection("conexiones").select([]).stream()}

    nuevas = 0
    # Diagnóstico: por qué un par NO se encola, sin loguear ningún dato
    # personal (solo conteos) -- para poder ver de un vistazo en los logs si
    # "0 parejas nuevas" es porque hay un solo gemelo generado, o porque hay
    # varios pero ninguno pasa alguno de los filtros.
    descartes = {
        "busco_distinto": 0,
        "modelo_relacion_incompatible": 0,
        "genero_incompatible": 0,
        "edad_incompatible": 0,
        "hijos_incompatible": 0,
        "ya_en_cola_o_conectados": 0,
    }

    for i in range(len(usuarios)):
        uid1, perfil1 = usuarios[i]
        for j in range(i + 1, len(usuarios)):
            uid2, perfil2 = usuarios[j]

            if not compatible_por_busco(perfil1, perfil2):
                descartes["busco_distinto"] += 1
                continue

            if not compatible_por_modelo_relacion(perfil1, perfil2):
                descartes["modelo_relacion_incompatible"] += 1
                continue

            if not compatible_por_genero(perfil1, perfil2):
                descartes["genero_incompatible"] += 1
                continue

            if not compatible_por_edad(perfil1, perfil2):
                descartes["edad_incompatible"] += 1
                continue

            if not compatible_por_hijos(perfil1, perfil2):
                descartes["hijos_incompatible"] += 1
                continue

            par_id = motor._par_id(uid1, uid2)

            if par_id in ya_conocidos:
                descartes["ya_en_cola_o_conectados"] += 1
                continue

            distancia = distancia_entre_perfiles(perfil1, perfil2)

            db.collection("parejas_pendientes").document(par_id).set({
                "par_id": par_id,
                "usuario_1": {"uid": uid1, "nombre": perfil1.get("nombre", "")},
                "usuario_2": {"uid": uid2, "nombre": perfil2.get("nombre", "")},
                "distancia_km": round(distancia, 1) if distancia is not None else _SIN_UBICACION,
                "estado": "PENDIENTE",
                "creado": firestore.SERVER_TIMESTAMP,
            })
            ya_conocidos.add(par_id)
            nuevas += 1

    print(
        f"buscar_parejas_pendientes: {nuevas} parejas nuevas encoladas "
        f"(de {len(usuarios)} gemelos generados en total). Descartes: {descartes}"
    )


def _elegir_lote_diverso(pool, tamano_lote):
    """De una lista de docs de 'parejas_pendientes' (ya ordenada por
    cercanía), arma un lote de hasta tamano_lote pares maximizando cuántas
    cuentas DISTINTAS toca -- en vez de tomar directo las primeras
    tamano_lote por cercanía, que podían ser todas de la misma cuenta con
    muchos pares pendientes cerca suyo.

    3 pasadas sobre el pool (greedy, respetando el orden por cercanía
    dentro de cada pasada):
    1. Pares donde NINGUNO de los dos ya entró en el lote.
    2. Pares donde como máximo UNO de los dos ya entró (repite una cuenta,
       no dos).
    3. Cualquiera que quede, sin restricción -- para SIEMPRE llenar el
       lote completo si hay pares disponibles, aunque eso implique repetir
       cuentas."""
    seleccionados = []
    usados = set()
    ids_elegidos = set()

    for max_repetidos in (0, 1, None):
        if len(seleccionados) >= tamano_lote:
            break
        for doc in pool:
            if len(seleccionados) >= tamano_lote:
                break
            if doc.id in ids_elegidos:
                continue
            data = doc.to_dict()
            uid1 = data["usuario_1"]["uid"]
            uid2 = data["usuario_2"]["uid"]
            repetidos = (uid1 in usados) + (uid2 in usados)
            if max_repetidos is not None and repetidos > max_repetidos:
                continue
            seleccionados.append(doc)
            ids_elegidos.add(doc.id)
            usados.add(uid1)
            usados.add(uid2)

    return seleccionados


@scheduler_fn.on_schedule(
    schedule="0 3 * * *",
    timezone="America/Argentina/Buenos_Aires",
    secrets=LLM_SECRETS + MAIL_SECRETS,
    timeout_sec=1800,  # 30 min -- el máximo permitido para funciones programadas
    memory=MemoryOption.MB_512,
)
def procesar_parejas_pendientes(event: scheduler_fn.ScheduledEvent) -> None:
    if os.getenv("SIMULACION_NOCTURNA_ACTIVA") != "1":
        print("procesar_parejas_pendientes: desactivada (SIMULACION_NOCTURNA_ACTIVA != 1).")
        return
    _procesar_parejas_pendientes_logica()


def _procesar_parejas_pendientes_logica() -> None:
    """Fase 2 (arranque): toma un lote de 'parejas_pendientes' (las más
    cercanas geográficamente primero) y para cada una calcula compatibilidad
    SOLO con matemática del onboarding (gratis, sin OpenAI). Los pares que NO
    llegan al umbral se resuelven ACÁ MISMO, no hace falta gastar nada más.

    Los que SÍ llegan al umbral necesitan la simulación de charla real -- en
    vez de correrla en el momento (llamadas en vivo a OpenAI, una por turno),
    se arma el estado inicial de cada conversación y se manda como Batch API
    de OpenAI (~50% más barata que la API en vivo, ver motor.armar_estado_par_batch/
    armar_solicitud_batch). Por eso esta función YA NO deja el resultado final
    escrito para esos pares -- solo arma y dispara el primer batch ("ola 0") y
    termina; continuar_lote_batch_nocturno (corre cada 15 min) es quien va
    completando cada conversación ola por ola y guarda el resultado cuando
    cierra.

    La elección de CUÁLES pares entran en el lote de esta noche prioriza
    diversidad de cuentas (ver _elegir_lote_diverso): si hay más de
    LOTE_NOCTURNO cuentas con pares pendientes, el lote intenta no repetir
    ninguna cuenta dos veces -- así a más gente le llega alguna novedad por
    noche, en vez de que una cuenta con muchos pares pendientes se coma el
    lote entero. Cuando ya no alcanzan pares "frescos" para completar el
    lote, ahí sí se permite repetir cuentas, pero siempre se llena el lote
    completo (nunca se deja un lugar vacío pudiendo llenarlo)."""

    db = firestore.client()

    # Si ya hay un lote de batch en curso de una corrida anterior, no arranca
    # uno nuevo encima -- se espera a que continuar_lote_batch_nocturno lo
    # termine. Evita mandar dos Batch jobs pisándose (y perder el seguimiento
    # de uno de los dos).
    usar_bedrock = (os.getenv("LLM_PROVIDER") or "openai").strip().lower() == "bedrock"
    en_curso = [] if usar_bedrock else list(
        db.collection("lotes_batch").where("estado", "in", ["armando", "esperando_batch"]).limit(1).stream()
    )
    if en_curso:
        print(f"procesar_parejas_pendientes: ya hay un lote de batch en curso ({en_curso[0].id}), no arranco uno nuevo -- espero a que termine.")
        return

    pool = list(
        db.collection("parejas_pendientes")
        .where("estado", "==", "PENDIENTE")
        .order_by("distancia_km")
        .limit(POOL_CANDIDATAS_NOCTURNO)
        .stream()
    )
    pausados = _uids_pausados(db) | _uids_gemelo_incompleto(db)
    en_pool = len(pool)
    pool = [
        d for d in pool
        if not ({d.to_dict()["usuario_1"]["uid"], d.to_dict()["usuario_2"]["uid"]} & pausados)
    ]
    excluidas_por_cuenta_pausada = en_pool - len(pool)
    # Se evalúan todas las parejas del pool (la compatibilidad matemática es
    # gratis); las que superan el umbral compiten por un lugar de simulación
    # más abajo.
    pendientes = pool
    candidatas_sim = []
    cache_perfiles = {}

    def cargar_perfil(uid):
        if uid not in cache_perfiles:
            snap = db.collection("usuarios").document(uid).collection("gemelo").document("perfil").get()
            if not snap.exists:
                cache_perfiles[uid] = None
            else:
                crudo = snap.to_dict()
                mezclado = copy.deepcopy(crudo)
                _mezclar_ajustes_usuario(db, uid, mezclado)
                cache_perfiles[uid] = (crudo, mezclado)
        return cache_perfiles[uid]

    resueltos_sin_match, con_error, descartados, encolados = 0, 0, 0, 0
    puntajes_previos = []
    errores_vistos = []
    lote_id = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3))).strftime("%Y%m%d_%H%M%S")
    lote_ref = db.collection("lotes_batch").document(lote_id)
    solicitudes = []
    estados_por_par = {}
    pares_sync = []

    for doc in pendientes:
        data = doc.to_dict()
        uid1 = data["usuario_1"]["uid"]
        uid2 = data["usuario_2"]["uid"]

        try:
            # Una pareja que ya es match no se vuelve a evaluar: un resultado
            # nuevo le pisaría el puntaje y las marcas.
            previa = db.collection("conexiones").document(data["par_id"]).get()
            datos_previos = previa.to_dict() or {}
            if previa.exists and (datos_previos.get("match_confirmado") or datos_previos.get("supera_umbral")):
                doc.reference.update({"estado": "COMPLETADO"})
                continue
            cargado1, cargado2 = cargar_perfil(uid1), cargar_perfil(uid2)
            if not cargado1 or not cargado2:
                raise ValueError("A alguno de los dos ya no le existe el perfil de gemelo.")

            # buscar_parejas_pendientes ya filtró por género/orientación,
            # edad e hijos al encolar el par -- pero eso fue en ese momento
            # puntual. Si alguno de los dos editó su onboarding (cambió
            # orientación, rango de edad que busca, o postura sobre hijos)
            # mientras el par seguía PENDIENTE, sin este re-chequeo se
            # procesaba igual con los filtros ya vencidos, y podía terminar
            # en un match que ya no correspondía según los datos actuales.
            perfil1_raw, perfil2_raw = cargado1[0], cargado2[0]
            if not compatible_por_genero(perfil1_raw, perfil2_raw):
                doc.reference.update({"estado": "DESCARTADO", "motivo_descarte": "genero_incompatible"})
                descartados += 1
                continue
            if not compatible_por_edad(perfil1_raw, perfil2_raw):
                doc.reference.update({"estado": "DESCARTADO", "motivo_descarte": "edad_incompatible"})
                descartados += 1
                continue
            if not compatible_por_hijos(perfil1_raw, perfil2_raw):
                doc.reference.update({"estado": "DESCARTADO", "motivo_descarte": "hijos_incompatible"})
                descartados += 1
                continue
            if not compatible_por_busco(perfil1_raw, perfil2_raw):
                doc.reference.update({"estado": "DESCARTADO", "motivo_descarte": "busco_incompatible"})
                descartados += 1
                continue
            if not compatible_por_modelo_relacion(perfil1_raw, perfil2_raw):
                doc.reference.update({"estado": "DESCARTADO", "motivo_descarte": "modelo_relacion_incompatible"})
                descartados += 1
                continue

            perfil1_data = copy.deepcopy(cargado1[1])
            perfil2_data = copy.deepcopy(cargado2[1])

            # Compatibilidad matemática del onboarding, gratis (sin OpenAI) --
            # mismo cálculo que antes hacía simular_relacion_completa antes de
            # decidir si corría o no la simulación.
            promedio, s, pref_a_b, pref_b_a, score_conversacional, desglose = motor.calcular_compatibilidad(perfil1_data, perfil2_data)
            supera = motor.alcanza_umbral(promedio)
            puntajes_previos.append({"par_id": data["par_id"], "previo": round(promedio * 100, 1)})

            diferencias = {
                uid1: motor._diferencias_personalidad(
                    perfil2_data, perfil1_data, data["usuario_1"]["nombre"] or "Usuario", top_n=3, minimo=3
                ),
                uid2: motor._diferencias_personalidad(
                    perfil1_data, perfil2_data, data["usuario_2"]["nombre"] or "Usuario", top_n=3, minimo=3
                ),
            }

            if not supera:
                # No hace falta simulación -- se resuelve gratis, ahora mismo.
                par_ref = db.collection("conexiones").document(data["par_id"])
                payload = {
                    "usuario_1": data["usuario_1"],
                    "usuario_2": data["usuario_2"],
                    "participantes": [uid1, uid2],
                    "ultimo_score": math.floor(promedio * 100 + 1e-6) / 100,
                    "ultimo_sim": s,
                    "ultimo_pref_a_b": pref_a_b,
                    "ultimo_pref_b_a": pref_b_a,
                    "ultimo_conv": score_conversacional,
                    "desglose": {
                        "psicologico": desglose["psicologico"],
                        "valores": desglose["valores"],
                        "intereses": desglose["intereses"],
                        "creencias": desglose["creencias"],
                        "comunicacion": desglose["comunicacion"],
                    },
                    "diferencias_personalidad": diferencias,
                    "supera_umbral": False,
                    "distancia_km": data.get("distancia_km"),
                    "actualizado": firestore.SERVER_TIMESTAMP,
                }
                payload = _con_creado(par_ref, payload)
                par_ref.set(payload, merge=True)
                doc.reference.update({"estado": "COMPLETADO"})
                resueltos_sin_match += 1
                continue

            # Supera el umbral: hace falta la simulación real de charla --
            # se arma el estado inicial y se encola para la Batch API en vez
            # de correrla ahora mismo.
            candidatas_sim.append({
                "data": data, "uid1": uid1, "uid2": uid2,
                "perfil1": perfil1_data, "perfil2": perfil2_data,
            })

        except Exception as e:
            # traceback completo, no solo str(e) -- un mensaje como
            # "unsupported operand type(s) for *: 'dict' and 'float'" no
            # dice en qué línea/función pasó, y sin eso hay que adivinar.
            doc.reference.update({"estado": "ERROR", "error": traceback.format_exc()})
            con_error += 1
            errores_vistos.append(traceback.format_exc()[-300:])

    # Entre las parejas que superan el umbral se eligen las que se simulan
    # esta noche: una por persona como máximo. Un día se eligen al azar y el
    # siguiente primero las de quienes tienen menos matches. Las que no entran
    # siguen PENDIENTE y compiten de nuevo mañana.
    matches_por_persona = {}
    for conexion in _conexiones_match(db):
        for uid_p in (conexion.to_dict().get("participantes") or []):
            matches_por_persona[uid_p] = matches_por_persona.get(uid_p, 0) + 1
    superan_el_umbral = len(candidatas_sim)
    candidatas_sim = [
        c for c in candidatas_sim
        if matches_por_persona.get(c["uid1"], 0) < MAX_MATCHES_POR_PERSONA
        and matches_por_persona.get(c["uid2"], 0) < MAX_MATCHES_POR_PERSONA
    ]
    modo_seleccion = _modo_de_seleccion_de_hoy(db)
    if modo_seleccion == "aleatorio":
        random.shuffle(candidatas_sim)
    else:
        # Primero las parejas donde las dos personas tienen menos matches.
        candidatas_sim.sort(key=lambda c: (
            matches_por_persona.get(c["uid1"], 0) + matches_por_persona.get(c["uid2"], 0),
            c["data"].get("distancia_km") if c["data"].get("distancia_km") is not None else _SIN_UBICACION,
        ))
    usados_hoy = set()
    for cand in candidatas_sim:
        if encolados >= MAX_SIMULACIONES_POR_NOCHE:
            break
        if cand["uid1"] in usados_hoy or cand["uid2"] in usados_hoy:
            continue
        data = cand["data"]
        try:
            estado_par = motor.armar_estado_par_batch(
                cand["uid1"], cand["perfil1"], cand["uid2"], cand["perfil2"],
                data["usuario_1"], data["usuario_2"], data.get("distancia_km"),
            )
            par_id = data["par_id"]
            if usar_bedrock:
                pares_sync.append((par_id, estado_par))
            else:
                estados_por_par[par_id] = estado_par
                solicitud = motor.armar_solicitud_batch(par_id, estado_par)
                if solicitud:
                    solicitudes.append(solicitud)
        except Exception:
            db.collection("parejas_pendientes").document(data["par_id"]).update({
                "estado": "ERROR", "error": traceback.format_exc(),
            })
            con_error += 1
            continue
        usados_hoy.update([cand["uid1"], cand["uid2"]])
        encolados += 1

    _guardar_diagnostico_simulacion(db, {
        "en_cola_pendientes": en_pool,
        "excluidas_por_cuenta_pausada_o_incompleta": excluidas_por_cuenta_pausada,
        "evaluadas": len(puntajes_previos),
        "superan_el_umbral": superan_el_umbral,
        "quedan_afuera_por_tope_de_matches": superan_el_umbral - len(candidatas_sim),
        "se_simulan_esta_corrida": encolados,
        "modo_de_seleccion": modo_seleccion,
        "resueltas_sin_match": resueltos_sin_match,
        "descartadas_por_cambio_de_datos": descartados,
        "con_error": con_error,
        "umbral": motor.UMBRAL_MATCH,
        "mejores_puntajes_previos": sorted(puntajes_previos, key=lambda x: -x["previo"])[:15],
        "errores": errores_vistos[:3],
    })

    print(
        f"procesar_parejas_pendientes: {len(candidatas_sim)} parejas superan el umbral, se simulan {encolados}. "
        f"{resueltos_sin_match} resueltos sin match (gratis), "
        f"{encolados} encolados para simulación por batch, {con_error} con error, "
        f"{descartados} descartados por cambio de datos."
    )

    if usar_bedrock:
        _simular_pares_sincronico(db, pares_sync)
        return

    if not solicitudes:
        return

    # Guarda el estado de cada pareja ANTES de mandar el batch -- así, si algo
    # falla mandando el batch, el trabajo de armar los prompts no se pierde.
    escritura = db.batch()
    for par_id, estado_par in estados_por_par.items():
        escritura.set(lote_ref.collection("pares").document(par_id), estado_par)
    escritura.commit()

    jsonl = "\n".join(json.dumps(s, ensure_ascii=False) for s in solicitudes).encode("utf-8")
    archivo = motor.client().files.create(file=("lote.jsonl", jsonl), purpose="batch")
    batch_job = motor.client().batches.create(
        input_file_id=archivo.id,
        endpoint="/v1/chat/completions",
        completion_window="24h",
        metadata={"lote_id": lote_id},
    )

    lote_ref.set({
        "estado": "esperando_batch",
        "ola": 0,
        "openai_batch_id": batch_job.id,
        "creado": firestore.SERVER_TIMESTAMP,
    })
    print(f"procesar_parejas_pendientes: lote {lote_id} mandado a Batch API ({batch_job.id}), {len(solicitudes)} pares en la ola 0.")


MAX_SEGUNDOS_SIMULACION_NOCTURNA = 1500
WORKERS_SIMULACION_NOCTURNA = 6


def _simular_par_sincrono(db, par_id, estado_par, vence):
    """Corre la charla completa de una pareja turno por turno (misma máquina
    de estados que la vía Batch: armar_solicitud_batch / aplicar_respuesta_batch)
    pero con llamadas directas, para proveedores sin Batch API (Bedrock)."""
    fallos_seguidos = 0
    while estado_par["estado"] == "activo":
        if time.time() > vence:
            raise TimeoutError("se acabó el tiempo de la corrida nocturna")
        solicitud = motor.armar_solicitud_batch(par_id, estado_par)
        if not solicitud:
            break
        respuesta = motor._completar_chat_gemelo(solicitud["body"]["messages"])
        contenido = (respuesta.choices[0].message.content or "").strip()
        if not contenido:
            fallos_seguidos += 1
            if fallos_seguidos >= 3:
                raise RuntimeError("el modelo devolvió respuesta vacía 3 veces seguidas")
            continue
        fallos_seguidos = 0
        estado_par = motor.aplicar_respuesta_batch(estado_par, contenido)
    _finalizar_par_de_batch(db, estado_par)


def _simular_pares_sincronico(db, pares):
    """Simula en paralelo (pocos hilos) los pares de la noche. Un par que no
    llega a terminar por tiempo queda PENDIENTE para la próxima corrida; uno
    que falla se marca ERROR, igual que en la vía Batch."""
    if not pares:
        return
    vence = time.time() + MAX_SEGUNDOS_SIMULACION_NOCTURNA
    completados, pendientes_por_tiempo, con_error = 0, 0, 0

    with ThreadPoolExecutor(max_workers=WORKERS_SIMULACION_NOCTURNA) as pool:
        futuros = {
            pool.submit(_simular_par_sincrono, db, par_id, estado_par, vence): par_id
            for par_id, estado_par in pares
        }
        for futuro in as_completed(futuros):
            par_id = futuros[futuro]
            try:
                futuro.result()
                completados += 1
            except TimeoutError:
                pendientes_por_tiempo += 1
                print(f"_simular_pares_sincronico: {par_id} no alcanzó a terminar, queda PENDIENTE.")
            except Exception:
                con_error += 1
                print(f"_simular_pares_sincronico: error en {par_id}: {traceback.format_exc()}")
                db.collection("parejas_pendientes").document(par_id).update({
                    "estado": "ERROR", "error": traceback.format_exc(),
                })

    _guardar_metricas_uso(db, "simulacion_nocturna")
    print(
        f"_simular_pares_sincronico: {completados} completados, "
        f"{pendientes_por_tiempo} pendientes por tiempo, {con_error} con error."
    )


def _finalizar_par_de_batch(db, estado_par):
    """Cuando la charla de una pareja terminó (ver continuar_lote_batch_nocturno):
    recalcula el score final con la conversación completa y lo guarda en
    conexiones -- mismo resultado que antes dejaba la vía síncrona."""
    uid1, uid2 = estado_par["uid1"], estado_par["uid2"]
    doc1 = db.collection("usuarios").document(uid1).collection("gemelo").document("perfil").get()
    doc2 = db.collection("usuarios").document(uid2).collection("gemelo").document("perfil").get()
    if not doc1.exists or not doc2.exists:
        print(f"_finalizar_par_de_batch: ya no existe el perfil de {uid1} o {uid2}, se descarta el resultado.")
        return
    perfil1_data = doc1.to_dict()
    perfil2_data = doc2.to_dict()

    registro = motor.finalizar_par_batch(perfil1_data, perfil2_data, estado_par)

    par_id = motor._par_id(uid1, uid2)
    par_ref = db.collection("conexiones").document(par_id)
    payload = {
        "usuario_1": estado_par["usuario_1"],
        "usuario_2": estado_par["usuario_2"],
        "participantes": [uid1, uid2],
        "ultimo_score": registro["score"]["compatibilidad_total"],
        "ultimo_sim": registro["score"]["similitud"],
        "ultimo_pref_a_b": registro["score"]["pref_a_b"],
        "ultimo_pref_b_a": registro["score"]["pref_b_a"],
        "ultimo_conv": registro["score"]["score_conversacional"],
        "desglose": {
            "psicologico": registro["score"]["score_psicologico"],
            "valores": registro["score"]["score_valores"],
            "intereses": registro["score"]["score_intereses"],
            "creencias": registro["score"]["score_creencias"],
            "comunicacion": registro["score"]["score_comunicacion"],
        },
        "diferencias_personalidad": {
            uid1: motor._diferencias_personalidad(
                perfil2_data, perfil1_data, estado_par["usuario_1"]["nombre"] or "Usuario", top_n=3, minimo=3
            ),
            uid2: motor._diferencias_personalidad(
                perfil1_data, perfil2_data, estado_par["usuario_2"]["nombre"] or "Usuario", top_n=3, minimo=3
            ),
        },
        "supera_umbral": registro["supera_umbral"],
        **({"match_confirmado": True} if registro["supera_umbral"] else {}),
        "distancia_km": estado_par.get("distancia_km"),
        "actualizado": firestore.SERVER_TIMESTAMP,
    }
    payload = _con_creado(par_ref, payload)
    previa = par_ref.get().to_dict() or {}
    if previa.get("supera_umbral") or previa.get("match_confirmado"):
        # Si ya era match, una simulación con puntaje más bajo no se lo saca.
        payload["supera_umbral"] = True
        payload["match_confirmado"] = True
    par_ref.set(payload, merge=True)
    par_ref.collection("simulaciones").add(registro)

    nombre1 = estado_par["usuario_1"]["nombre"] or "Usuario"
    nombre2 = estado_par["usuario_2"]["nombre"] or "Usuario"
    doc1_snap = db.collection("usuarios").document(uid1).get()
    doc2_snap = db.collection("usuarios").document(uid2).get()

    # 2. Extraer el diccionario de forma segura
    dict1 = doc1_snap.to_dict() if doc1_snap.exists else {}
    dict2 = doc2_snap.to_dict() if doc2_snap.exists else {}

    # 3. Obtener el string del correo (probando 'email' o 'correo' por si acaso)
    correo1 = None if dict1.get("esCuentaSintetica") else _email_de_cuenta(uid1, dict1)
    correo2 = None if dict2.get("esCuentaSintetica") else _email_de_cuenta(uid2, dict2)

    if registro["supera_umbral"]:
        pct = math.floor(registro["score"]["compatibilidad_total"] * 100 + 1e-6)
        
        # --- MATCH PARA USUARIO 1 ---
        if _quiere_notif(db, uid1, "matches"):
            # 1. Notificación In-App
            _crear_notificacion(
                db, uid1, "match", f"¡Nuevo match con {nombre2}!",
                f"Tu gemelo alcanzó {pct}% de afinidad con {nombre2}. Ya podés ver la conversación.",
                otro_uid=uid2, otro_nombre=nombre2, accion="matches",
            )
            # 2. Correo electrónico
            if correo1:
                enlace1 = generar_enlace_app(accion="matches", otro_uid=uid2)
                _mandar_correo(
                    correo=correo1,
                    titulo=f"¡Nuevo match con {nombre2}!",
                    texto=f"¡Buenas noticias! Tu gemelo virtual alcanzó un {pct}% de afinidad con {nombre2}. Ya podés ingresar a Pebble para ver la conversación.",
                    enlace_url=enlace1
                )

        # --- MATCH PARA USUARIO 2 ---
        if _quiere_notif(db, uid2, "matches"):
            # 1. Notificación In-App
            _crear_notificacion(
                db, uid2, "match", f"¡Nuevo match con {nombre1}!",
                f"Tu gemelo alcanzó {pct}% de afinidad con {nombre1}. Ya podés ver la conversación.",
                otro_uid=uid1, otro_nombre=nombre1, accion="matches",
            )
            # 2. Correo electrónico
            if correo2:
                enlace2 = generar_enlace_app(accion="matches", otro_uid=uid1)
                _mandar_correo(
                    correo=correo2,
                    titulo=f"¡Nuevo match con {nombre1}!",
                    texto=f"¡Buenas noticias! Tu gemelo virtual alcanzó un {pct}% de afinidad con {nombre1}. Ya podés ingresar a Pebble para ver la conversación.",
                    enlace_url=enlace2
                )

        # Intereses en común (solo genera notificación in-app para sugerir conversación)
        comunes = set((perfil1_data.get("intereses") or [])) & set((perfil2_data.get("intereses") or []))
        if comunes:
            interes = sorted(comunes)[0]
            if _quiere_notif(db, uid1, "matches"):
                _crear_notificacion(
                    db, uid1, "interes", f"Vos y {nombre2} tienen algo en común",
                    f"A los dos les gusta {interes}. Podría ser una buena forma de arrancar la conversación.",
                    otro_uid=uid2, otro_nombre=nombre2, accion="chats",
                )
            if _quiere_notif(db, uid2, "matches"):
                _crear_notificacion(
                    db, uid2, "interes", f"Vos y {nombre1} tienen algo en común",
                    f"A los dos les gusta {interes}. Podría ser una buena forma de arrancar la conversación.",
                    otro_uid=uid1, otro_nombre=nombre1, accion="chats",
                )
    db.collection("parejas_pendientes").document(par_id).update({"estado": "COMPLETADO"})


@scheduler_fn.on_schedule(
    schedule="every 2 minutes",
    timezone="America/Argentina/Buenos_Aires",
    secrets=LLM_SECRETS + MAIL_SECRETS,
    timeout_sec=540,
    memory=MemoryOption.MB_512,
)
def continuar_lote_batch_nocturno(event: scheduler_fn.ScheduledEvent) -> None:
    _continuar_lote_batch_nocturno_logica()


def _continuar_lote_batch_nocturno_logica() -> None:
    """Fase 2 (continuación): revisa si el lote de Batch API en curso (ver
    procesar_parejas_pendientes) ya terminó. Si terminó, aplica la respuesta
    de cada pareja (una ola = un turno de charla), guarda a las que ya
    cerraron (_finalizar_par_de_batch), y si quedan pares activos manda la
    siguiente ola como un nuevo batch. Corre cada 15 min porque una
    conversación puede necesitar varias olas -- cuanto más rápido se detecta
    que un batch terminó, más rápido avanza la charla completa."""
    db = firestore.client()

    lotes = list(db.collection("lotes_batch").where("estado", "==", "esperando_batch").stream())
    if not lotes:
        return

    for lote_doc in lotes:
        lote_id = lote_doc.id

        # Traba de concurrencia: esta función corre cada 15 min, pero una
        # corrida puede tardar (esperar OpenAI, mandar el siguiente batch) --
        # si la siguiente corrida programada arranca antes de que la anterior
        # termine (o si se dispara una prueba manual mientras el scheduler
        # también corre), las dos procesarían el mismo lote a la vez y se
        # pisan (una pareja podía procesarse dos veces, o perderse una
        # escritura). @firestore.transactional hace el chequeo-y-marcado
        # atómico: solo UNA corrida puede "tomar" el lote. Si una corrida
        # anterior se cortó a mitad de camino (crash, timeout) y dejó la
        # traba puesta, se considera vencida después de 10 minutos y se
        # puede volver a tomar.
        @firestore.transactional
        def _tomar_lote(transaccion, ref=lote_doc.reference):
            snap = ref.get(transaction=transaccion)
            if not snap.exists:
                return None
            data = snap.to_dict()
            if data.get("estado") != "esperando_batch":
                return None
            procesando_desde = data.get("procesando_desde")
            if data.get("procesando") and procesando_desde:
                vencida = (
                    datetime.datetime.now(datetime.timezone.utc) - procesando_desde
                ) > datetime.timedelta(minutes=10)
                if not vencida:
                    return None
            transaccion.update(ref, {"procesando": True, "procesando_desde": firestore.SERVER_TIMESTAMP})
            return data

        lote = _tomar_lote(db.transaction())
        if lote is None:
            print(f"continuar_lote_batch_nocturno: lote {lote_id} ya lo está procesando otra corrida, se salta.")
            continue

        batch_id = lote.get("openai_batch_id")
        if not batch_id:
            lote_doc.reference.update({"procesando": False})
            continue

        try:
            batch_job = motor.client().batches.retrieve(batch_id)
        except Exception as e:
            print(f"continuar_lote_batch_nocturno: error consultando batch {batch_id} del lote {lote_id}: {e}")
            lote_doc.reference.update({"procesando": False})
            continue

        if batch_job.status in ("validating", "in_progress", "finalizing"):
            print(f"continuar_lote_batch_nocturno: lote {lote_id} todavía en curso ({batch_job.status}).")
            lote_doc.reference.update({"procesando": False})
            continue

        if batch_job.status in ("failed", "expired", "cancelled", "cancelling"):
            print(f"continuar_lote_batch_nocturno: lote {lote_id} terminó en estado {batch_job.status} -- se abandona, las parejas vuelven a PENDIENTE para la próxima corrida.")
            for par_doc in lote_doc.reference.collection("pares").stream():
                db.collection("parejas_pendientes").document(par_doc.id).update({"estado": "PENDIENTE"})
                par_doc.reference.delete()
            lote_doc.reference.update({"estado": "error", "procesando": False})
            continue

        # status == "completed"
        if not batch_job.output_file_id:
            lote_doc.reference.update({"estado": "error", "procesando": False})
            continue

        try:
            contenido = motor.client().files.content(batch_job.output_file_id).text
            respuestas_por_par = {}
            for linea in contenido.splitlines():
                if not linea.strip():
                    continue
                item = json.loads(linea)
                par_id = item.get("custom_id")
                body = (item.get("response") or {}).get("body") or {}
                choices = body.get("choices") or []
                respuestas_por_par[par_id] = choices[0]["message"]["content"] if choices else ""
        except Exception as e:
            # Si esto falla no hay forma de saber qué le tocaba a cada
            # pareja en esta ola -- se libera la traba y se reintenta en el
            # próximo tick (el batch_id ya está guardado, no se pierde nada).
            print(f"continuar_lote_batch_nocturno: error bajando/parseando el resultado del batch {batch_id} del lote {lote_id}: {e}")
            lote_doc.reference.update({"procesando": False})
            continue

        pares_ref = lote_doc.reference.collection("pares")
        siguientes_solicitudes = []

        for par_doc in pares_ref.stream():
            par_id = par_doc.id
            try:
                estado_par = par_doc.to_dict()
                contenido_msg = respuestas_por_par.get(par_id)

                if contenido_msg is None:
                    # No vino respuesta para este par en este batch (no
                    # debería pasar) -- se reintenta la misma fase en la
                    # próxima ola.
                    solicitud = motor.armar_solicitud_batch(par_id, estado_par)
                    if solicitud:
                        siguientes_solicitudes.append(solicitud)
                    continue

                if motor._parece_razonamiento_filtrado(contenido_msg):
                    # Reintento SÍNCRONO puntual (una sola llamada normal) en
                    # vez de gastar otra ola entera de batch solo por esta
                    # pareja.
                    print(f"continuar_lote_batch_nocturno: respuesta con pinta de razonamiento filtrado en {par_id}, reintento síncrono.")
                    solicitud = motor.armar_solicitud_batch(par_id, estado_par)
                    try:
                        resp = motor.client().chat.completions.create(**solicitud["body"])
                        contenido_msg = resp.choices[0].message.content
                    except Exception as e:
                        print(f"continuar_lote_batch_nocturno: reintento síncrono también falló para {par_id}: {e}")
                        contenido_msg = ""

                if not contenido_msg:
                    # Sin respuesta usable ni con el reintento -- se deja la
                    # pareja en la misma fase, se reintenta en la próxima ola
                    # en vez de perderla o guardar un mensaje vacío.
                    solicitud = motor.armar_solicitud_batch(par_id, estado_par)
                    if solicitud:
                        siguientes_solicitudes.append(solicitud)
                    continue

                estado_par = motor.aplicar_respuesta_batch(estado_par, contenido_msg)

                if estado_par["estado"] == "cerrado":
                    _finalizar_par_de_batch(db, estado_par)
                    par_doc.reference.delete()
                else:
                    par_doc.reference.set(estado_par)
                    solicitud = motor.armar_solicitud_batch(par_id, estado_par)
                    if solicitud:
                        siguientes_solicitudes.append(solicitud)

            except Exception as e:
                # Una pareja puntual no puede tirar abajo el resto de la ola
                # (ni dejar la traba de concurrencia pisada para siempre) --
                # se marca su parejas_pendientes como ERROR (mismo criterio
                # que ya usaba la vía síncrona) y se la saca del lote; el
                # resto de las parejas sigue procesándose normal.
                print(f"continuar_lote_batch_nocturno: error procesando {par_id} en el lote {lote_id}: {traceback.format_exc()}")
                db.collection("parejas_pendientes").document(par_id).update({
                    "estado": "ERROR", "error": traceback.format_exc(),
                })
                par_doc.reference.delete()

        if not siguientes_solicitudes:
            lote_doc.reference.update({"estado": "completo", "procesando": False})
            print(f"continuar_lote_batch_nocturno: lote {lote_id} completo, todas las parejas cerradas.")
            continue

        try:
            jsonl = "\n".join(json.dumps(s, ensure_ascii=False) for s in siguientes_solicitudes).encode("utf-8")
            archivo = motor.client().files.create(file=("ola.jsonl", jsonl), purpose="batch")
            nuevo_batch = motor.client().batches.create(
                input_file_id=archivo.id,
                endpoint="/v1/chat/completions",
                completion_window="24h",
                metadata={"lote_id": lote_id, "ola": str(lote.get("ola", 0) + 1)},
            )
        except Exception as e:
            # El estado de cada pareja activa ya quedó guardado arriba (antes
            # de este punto) -- si esto falla no se pierde nada, solo no se
            # manda la siguiente ola todavía. Se libera la traba para
            # reintentar en el próximo tick.
            print(f"continuar_lote_batch_nocturno: error mandando la siguiente ola del lote {lote_id}: {e}")
            lote_doc.reference.update({"procesando": False})
            continue

        nueva_ola = lote.get("ola", 0) + 1
        lote_doc.reference.update({"ola": nueva_ola, "openai_batch_id": nuevo_batch.id, "procesando": False})
        print(f"continuar_lote_batch_nocturno: lote {lote_id} pasa a la ola {nueva_ola} con {len(siguientes_solicitudes)} pares activos.")


@scheduler_fn.on_schedule(schedule="0 1 1 * *", timezone="America/Argentina/Buenos_Aires")
def resetear_no_compatibles_mensual(event: scheduler_fn.ScheduledEvent) -> None:
    """Corre una sola vez, el día 1 de cada mes calendario. Les da una segunda
    oportunidad a las parejas sin match: se encolan de nuevo (PENDIENTE) para
    que procesar_parejas_pendientes las evalúe otra vez, sin borrar su conexión,
    así el gemelo no pierde la cuenta de con cuántas personas ya habló. Los
    pares que SÍ hicieron match, los quitados y los bloqueados no se tocan."""
    db = firestore.client()
    reencolados = 0
    for doc in db.collection("conexiones").where("supera_umbral", "==", False).stream():
        datos = doc.to_dict() or {}
        if datos.get("match_confirmado") or datos.get("match_eliminado") or datos.get("bloqueado"):
            continue
        _reencolar_par(db, doc)
        reencolados += 1

    print(f"resetear_no_compatibles_mensual: {reencolados} pares sin match se vuelven a evaluar este mes.")


# Mismo umbral que usa matches.html para hacer desaparecer un match nuevo
# sin empezar a hablar -- acá es "recordame retomar" en vez de "ocultalo",
# pero es la misma ventana de tiempo conceptualmente.
DIAS_RETOMAR_CHAT = 7

# Mínimo de mensajes propios (chat con el gemelo + chats reales con
# matches, combinados) para que valga la pena una llamada a OpenAI -- con
# menos que esto no hay suficiente texto para sacar nada real.
MIN_MENSAJES_APRENDIZAJE = 10

# Ventana de mensajes propios más recientes que se analiza en cada corrida.
# Los logs de chat se guardan como array completo pisado en cada guardado
# (no son append-only), así que no hay forma barata de trackear "solo lo
# nuevo desde la última vez" -- en cambio, se recalcula sobre esta ventana
# reciente todos los días, que ya alcanza para mantener el estilo al día.
VENTANA_MENSAJES_APRENDIZAJE = 40


@scheduler_fn.on_schedule(schedule="0 10 * * *", timezone="America/Argentina/Buenos_Aires")
def generar_recordatorios_diarios(event: scheduler_fn.ScheduledEvent) -> None:
    """Corre una vez por día (separado del batch pesado de las 3am) y genera
    el único tipo de aviso que queda acá:

    - "¿Retomás con X?": un chat real que ya arrancó pero no tiene mensajes
      nuevos hace DIAS_RETOMAR_CHAT días -- depende únicamente de que las
      DOS PERSONAS REALES no se hayan escrito, nunca de si corrió o no una
      simulación entre gemelos.

    (Antes también avisaba "Tu gemelo lleva N días sin interacciones" cuando
    no corría una simulación nueva -- se sacó por pedido explícito: generaba
    ruido sin relación con si las personas reales seguían hablando o no.)

    El aviso se throttlea con un timestamp guardado -- sin eso, correr todos
    los días generaría una notificación nueva todos los días mientras la
    situación no cambie."""

    db = firestore.client()
    ahora = datetime.datetime.now(datetime.timezone.utc)

    avisos_retomar = 0

    for doc in _conexiones_match(db):
        data = doc.to_dict()

        participantes = data.get("participantes") or []
        if len(participantes) != 2:
            continue
        uid1, uid2 = participantes
        nombre1 = data.get("usuario_1", {}).get("nombre", "Usuario")
        nombre2 = data.get("usuario_2", {}).get("nombre", "Usuario")

        real = data.get("real") or {}
        msgs = real.get("msgs") or []
        ultima_msg = real.get("ultimaActividad")  # Timestamp real -- ver chats.html
        if msgs and ultima_msg:
            dias_inactivo = (ahora - ultima_msg).days
            recordado_en = real.get("recordatorioRetomarEn")
            ya_avisado = recordado_en and (ahora - recordado_en).days < DIAS_RETOMAR_CHAT
            if dias_inactivo >= DIAS_RETOMAR_CHAT and not ya_avisado:
                # "¿Retomás con X?" es un recordatorio sobre la conversación --
                # respeta la preferencia de Notificaciones > Mensajes nuevos.
                if _quiere_notif(db, uid1, "mensajes"):
                    _crear_notificacion(
                        db, uid1, "retomar", f"¿Retomás con {nombre2}?",
                        f"La conversación quedó abierta hace {dias_inactivo} días.",
                        otro_uid=uid2, otro_nombre=nombre2, accion="chats",
                    )
                if _quiere_notif(db, uid2, "mensajes"):
                    _crear_notificacion(
                        db, uid2, "retomar", f"¿Retomás con {nombre1}?",
                        f"La conversación quedó abierta hace {dias_inactivo} días.",
                        otro_uid=uid1, otro_nombre=nombre1, accion="chats",
                    )
                doc.reference.update({"real.recordatorioRetomarEn": firestore.SERVER_TIMESTAMP})
                avisos_retomar += 2

    print(
        f"generar_recordatorios_diarios: {avisos_retomar} avisos de retomar chat."
    )


@scheduler_fn.on_schedule(schedule="55 23 * * *", timezone="America/Argentina/Buenos_Aires")
def calcular_retencion_diaria(event: scheduler_fn.ScheduledEvent) -> None:
    """Retención día 1 / día 7 para inversores: de los usuarios que se
    registraron hace exactamente 1 (o 7) días, cuántos tuvieron actividad
    hoy (usuarios/{uid}.ultima_actividad_fecha, que actualiza el cliente
    como mucho una vez por día -- ver home.html). Se recalcula entero cada
    corrida (no es un contador incremental como el resto de
    metricas_diarias), así que usa set con valores planos, no Increment.

    Corre a las 23:55 (hora AR) a propósito: ultima_actividad_fecha solo guarda
    el último día con actividad, así que hay que contarla antes de que termine
    el día."""

    db = firestore.client()
    hoy = _fecha_ar()

    resultado = {}
    for dias, sufijo in ((1, "dia1"), (7, "dia7")):
        fecha_cohorte = _fecha_ar(offset_dias=-dias)
        cohorte = 0
        retenidos = 0
        for doc in db.collection("usuarios").where("fecha_signup", "==", fecha_cohorte).stream():
            cohorte += 1
            if doc.to_dict().get("ultima_actividad_fecha") == hoy:
                retenidos += 1
        resultado[f"retencion_{sufijo}_cohorte"] = cohorte
        resultado[f"retencion_{sufijo}_retenidos"] = retenidos

    db.collection("metricas_diarias").document(hoy).set(resultado, merge=True)
    print(f"calcular_retencion_diaria: {resultado}")


def _mensajes_propios_recientes(db, uid, limite=VENTANA_MENSAJES_APRENDIZAJE):
    """Junta los mensajes que ESTA persona escribió de verdad -- del chat
    con su propio gemelo (usuarios/{uid}/chats/gemelo_propio.log,
    tipo:"user") y de sus chats reales con matches (conexiones/{parId}.real.msgs,
    from:"me") -- y devuelve los últimos `limite`. No se mezclan mensajes
    de la otra persona ni respuestas del propio gemelo: son solo palabras
    de la persona dueña del perfil."""

    mensajes = []

    try:
        snap = db.collection("usuarios").document(uid).collection("chats").document("gemelo_propio").get()
        if snap.exists:
            log = snap.to_dict().get("log") or []
            for entrada in log:
                if isinstance(entrada, dict) and entrada.get("tipo") == "user" and entrada.get("text"):
                    mensajes.append(entrada["text"])
    except Exception as e:
        print(f"_mensajes_propios_recientes: error leyendo chat con el gemelo de {uid}: {e}")

    try:
        for doc in db.collection("conexiones").where("participantes", "array_contains", uid).stream():
            real_msgs = (doc.to_dict().get("real") or {}).get("msgs") or []
            for m in real_msgs:
                # En modo "real" el campo "from" tiene el uid real de quien
                # escribió (no el string "me" -- eso es solo la convención
                # del modo "gemelo") -- comparar contra "me" acá nunca
                # matcheaba nada, así que esto nunca aportaba mensajes reales.
                if isinstance(m, dict) and m.get("from") == uid and m.get("text"):
                    mensajes.append(m["text"])
    except Exception as e:
        print(f"_mensajes_propios_recientes: error leyendo conexiones de {uid}: {e}")

    return mensajes[-limite:]


def _mensajes_al_propio_gemelo(db, uid, limite=VENTANA_MENSAJES_APRENDIZAJE):
    """Igual que la primera parte de _mensajes_propios_recientes, pero SOLO
    el chat con el propio gemelo (gemelo.html) -- a propósito no mezcla los
    mensajes reales con matches acá, porque una corrección de comportamiento
    ("dejá de decir X") solo tiene sentido si se la dijo AL GEMELO, no a otra
    persona real en un chat de match."""

    mensajes = []
    try:
        snap = db.collection("usuarios").document(uid).collection("chats").document("gemelo_propio").get()
        if snap.exists:
            log = snap.to_dict().get("log") or []
            for entrada in log:
                if isinstance(entrada, dict) and entrada.get("tipo") == "user" and entrada.get("text"):
                    mensajes.append(entrada["text"])
    except Exception as e:
        print(f"_mensajes_al_propio_gemelo: error leyendo chat con el gemelo de {uid}: {e}")

    return mensajes[-limite:]


@scheduler_fn.on_schedule(
    schedule="0 4 * * *",
    timezone="America/Argentina/Buenos_Aires",
    secrets=LLM_SECRETS,
    timeout_sec=1800,
    memory=MemoryOption.MB_512,
)
def actualizar_aprendizaje_gemelo(event: scheduler_fn.ScheduledEvent) -> None:
    """Corre una vez por día: para cada usuario que dio consentimiento
    explícito (usuarios/{uid}.consentimientoAprendizajeChats == true), junta
    sus mensajes propios recientes (chat con su gemelo + chats reales con
    matches) y le pide a la IA que describa su estilo de escritura/forma de
    relacionarse e identifique intereses nuevos mencionados de verdad.

    A propósito NO toca personalidad ni valores -- esos números son los que
    se comparan matemáticamente entre dos perfiles para calcular
    compatibilidad real (compatibilidad.calcular_compatibilidad), y siguen
    viniendo solo de lo que la persona contestó a conciencia en el
    onboarding. Lo que se actualiza acá (estilo_aprendido + intereses
    nuevos + correcciones_gemelo + matices_aprendidos) solo afecta CÓMO
    habla el gemelo, no CON QUIÉN matchea. Ver
    simulador.generar_prompt_gemelo/generar_prompt_gemelo_personal, que ya
    usan estos campos si están presentes."""
    _actualizar_aprendizaje_gemelo_logica()


def _actualizar_aprendizaje_gemelo_logica() -> None:
    """Lógica real de actualizar_aprendizaje_gemelo, separada del trigger
    programado para poder invocarla directo (ver forzar_par_rosa_tomas y
    otras funciones temporales de diagnóstico usadas durante esta sesión --
    llamar a una función decorada con @scheduler_fn.on_schedule directo con
    (None) explota con 'NoneType' object has no attribute headers)."""

    db = firestore.client()

    actualizados, sin_perfil_generado, sin_mensajes_suficientes, con_error = 0, 0, 0, 0

    for doc_usuario in db.collection("usuarios").where("consentimientoAprendizajeChats", "==", True).stream():
        uid = doc_usuario.id

        perfil_ref = db.collection("usuarios").document(uid).collection("gemelo").document("perfil")
        perfil_snap = perfil_ref.get()
        if not perfil_snap.exists:
            sin_perfil_generado += 1
            continue

        mensajes = _mensajes_propios_recientes(db, uid)
        if len(mensajes) < MIN_MENSAJES_APRENDIZAJE:
            sin_mensajes_suficientes += 1
            continue

        try:
            perfil = perfil_snap.to_dict()
            resultado = extraer_aprendizaje_chats(mensajes, intereses_actuales=perfil.get("intereses") or [])

            intereses_actuales = perfil.get("intereses") or []
            vistos = {i.casefold() for i in intereses_actuales}
            intereses_nuevos = [i for i in resultado["intereses_nuevos"] if i.casefold() not in vistos]

            cambios = {}
            if resultado["estilo"]:
                cambios["estilo_aprendido"] = resultado["estilo"]
            # Mensajes reales, copiados tal cual (nunca generados) -- sirven de
            # ancla concreta para que el gemelo no suene más ingenioso/rápido
            # de lo que esta persona es en la práctica (ver simulador.
            # generar_prompt_gemelo/generar_prompt_gemelo_personal). Un texto
            # descriptivo ("respuestas cortas y simples") es mucho más débil
            # como techo que mostrarle al modelo ejemplos reales concretos.
            if resultado["ejemplos_textuales"]:
                cambios["estilo_ejemplos"] = resultado["ejemplos_textuales"]
            if intereses_nuevos:
                cambios["intereses"] = intereses_actuales + intereses_nuevos

            # Correcciones que la persona le dio a SU PROPIO gemelo sobre
            # cómo comportarse (ver extraer_correcciones_gemelo) -- se
            # guardan aparte de estilo_aprendido/intereses porque son
            # instrucciones directas, no descripciones. Se acumulan (dedupe
            # sin importar mayúsculas) y se recortan a las últimas 15 para
            # que la lista no crezca sin límite.
            correcciones_actuales = perfil.get("correcciones_gemelo") or []
            mensajes_gemelo = _mensajes_al_propio_gemelo(db, uid)
            if mensajes_gemelo:
                correcciones_nuevas = extraer_correcciones_gemelo(mensajes_gemelo)
                vistas_corr = {c.casefold() for c in correcciones_actuales}
                a_agregar = [c for c in correcciones_nuevas if c.casefold() not in vistas_corr]
                if a_agregar:
                    cambios["correcciones_gemelo"] = (correcciones_actuales + a_agregar)[-15:]

                # Aclaraciones fácticas sobre sí misma que le dio a su propio
                # gemelo (ver extraer_matices_personales) -- distinto de una
                # corrección de comportamiento: matiza un dato que ya está en
                # el onboarding (ej: "soy de River pero no sé nada del
                # equipo") para que el gemelo no improvise entusiasmo o
                # conocimiento que la persona no tiene, en NINGUNA charla
                # (simulaciones, matches o consigo misma).
                matices_actuales = perfil.get("matices_aprendidos") or []
                matices_nuevos = extraer_matices_personales(mensajes_gemelo)
                vistos_matiz = {m.casefold() for m in matices_actuales}
                matices_a_agregar = [m for m in matices_nuevos if m.casefold() not in vistos_matiz]
                if matices_a_agregar:
                    cambios["matices_aprendidos"] = (matices_actuales + matices_a_agregar)[-15:]

            if cambios:
                perfil_ref.set(cambios, merge=True)
                actualizados += 1

        except Exception as e:
            print(f"actualizar_aprendizaje_gemelo: error procesando {uid}: {e}")
            con_error += 1

    print(
        f"actualizar_aprendizaje_gemelo: {actualizados} actualizados, "
        f"{sin_perfil_generado} sin perfil generado todavía, "
        f"{sin_mensajes_suficientes} sin mensajes suficientes, {con_error} con error."
    )


@https_fn.on_call(secrets=LLM_SECRETS, timeout_sec=120, memory=MemoryOption.MB_512)
def importar_estilo_chatgpt(request: https_fn.CallableRequest):
    """Analiza mensajes que el usuario escribió en ChatGPT (u otro chat de
    IA) para que SU gemelo aprenda su forma de escribir e intereses reales
    -- mismo mecanismo que actualizar_aprendizaje_gemelo usa todos los días
    con los chats dentro de la app, reutilizando extraer_aprendizaje_chats
    tal cual, solo que acá la fuente es un archivo que el usuario exportó de
    otro lado (ver gemelo-setup.html, etapa de comunicación).

    request.data espera {"mensajes": [str, ...]} -- SOLO los mensajes que
    el usuario mismo escribió, ya extraídos en el navegador del archivo de
    export (nunca las respuestas de la IA del otro lado, y el archivo
    completo nunca llega a este backend).

    Privacidad: esto se guarda en perfil.estilo_aprendido/intereses, exactamente
    igual que el aprendizaje de chats de la app -- generar_prompt_gemelo
    arma el prompt de CADA persona leyendo únicamente SU PROPIO perfil, así
    que esto nunca es visible para el gemelo de la otra persona en una
    simulación o match. Y los mensajes que llegan en request.data NUNCA se
    guardan en ningún lado -- se usan una sola vez en esta llamada para
    calcular estilo/intereses y se descartan apenas termina la función; lo
    único que persiste es el resultado compacto (una descripción de estilo,
    un puñado de ejemplos, la lista de intereses), no los mensajes crudos."""
    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED, "Hay que estar logueado."
        )
    uid = request.auth.uid
    data = request.data or {}
    mensajes_in = data.get("mensajes")
    if not isinstance(mensajes_in, list) or not mensajes_in:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT, "Faltan mensajes para analizar."
        )

    # Topes defensivos -- el navegador ya filtra y recorta antes de mandar
    # esto, pero nunca hay que confiar solo en el cliente.
    mensajes = [str(m).strip()[:2000] for m in mensajes_in if str(m).strip()][:500]
    if len(mensajes) < MIN_MENSAJES_APRENDIZAJE:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.INVALID_ARGUMENT,
            f"Hacen falta al menos {MIN_MENSAJES_APRENDIZAJE} mensajes para que sirva de algo."
        )

    db = firestore.client()

    datos_usuario = db.collection("usuarios").document(uid).get().to_dict() or {}
    if datos_usuario.get("consentimientoAprendizajeChats") is not True:
        # Mismo consentimiento que ya existe para el aprendizaje de chats de
        # la app (ver perfil.html) -- esto es la misma categoría de dato, no
        # tiene sentido un consentimiento aparte.
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION,
            "Primero tenés que aceptar que tu gemelo aprenda de tus mensajes reales (Perfil > tu gemelo está aprendiendo)."
        )

    perfil_ref = db.collection("usuarios").document(uid).collection("gemelo").document("perfil")
    perfil_snap = perfil_ref.get()
    if not perfil_snap.exists:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.FAILED_PRECONDITION, "Todavía no generaste tu gemelo."
        )
    perfil = perfil_snap.to_dict()

    try:
        resultado = extraer_aprendizaje_chats(mensajes, intereses_actuales=perfil.get("intereses") or [])
    except Exception as e:
        print(f"importar_estilo_chatgpt: error analizando mensajes de {uid}: {e}")
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAVAILABLE, "No se pudo analizar el archivo en este momento. Probá de nuevo."
        )

    intereses_actuales = perfil.get("intereses") or []
    vistos = {i.casefold() for i in intereses_actuales}
    intereses_nuevos = [i for i in (resultado.get("intereses_nuevos") or []) if i.casefold() not in vistos]

    cambios = {}
    if resultado.get("estilo"):
        cambios["estilo_aprendido"] = resultado["estilo"]
    if resultado.get("ejemplos_textuales"):
        cambios["estilo_ejemplos"] = resultado["ejemplos_textuales"]
    if intereses_nuevos:
        cambios["intereses"] = intereses_actuales + intereses_nuevos

    if cambios:
        perfil_ref.set(cambios, merge=True)

    return {
        "estilo": resultado.get("estilo") or "",
        "intereses_nuevos": intereses_nuevos,
    }


def _borrar_coleccion(ref):
    for doc in ref.stream():
        doc.reference.delete()


@https_fn.on_call(timeout_sec=120, memory=MemoryOption.MB_512)
def eliminar_cuenta(request: https_fn.CallableRequest):
    """Borra la cuenta y TODOS los datos de Pebble asociados -- perfil,
    respuestas del onboarding, chats, notificaciones, conexiones/matches
    (con sus simulaciones) y la cuenta de Firebase Auth. Irreversible: no
    hay forma de recuperar nada de esto después de llamado. Antes 'Eliminar
    mi cuenta' en perfil.html solo mostraba un toast pidiendo escribir a
    soporte -- no borraba nada de verdad."""

    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.UNAUTHENTICATED,
            "Hay que estar logueado."
        )

    uid = request.auth.uid
    db = firestore.client()

    ref_usuario = db.collection("usuarios").document(uid)
    _borrar_coleccion(ref_usuario.collection("gemelo"))
    _borrar_coleccion(ref_usuario.collection("gemelo_setup"))
    _borrar_coleccion(ref_usuario.collection("chats"))
    _borrar_coleccion(ref_usuario.collection("notificaciones"))
    _borrar_coleccion(ref_usuario.collection("simulaciones_pedidas"))
    ref_usuario.delete()

    for doc in db.collection("conexiones").where("participantes", "array_contains", uid).stream():
        _borrar_coleccion(doc.reference.collection("simulaciones"))
        _borrar_coleccion(doc.reference.collection("gemeloPrivado"))
        doc.reference.delete()

    # parejas_pendientes no tiene un campo "participantes" (array) como
    # conexiones -- son pocos docs y de corta vida (se consumen en el batch
    # nocturno), así que un escaneo completo acá es aceptable.
    for doc in db.collection("parejas_pendientes").stream():
        data = doc.to_dict()
        u1 = (data.get("usuario_1") or {}).get("uid")
        u2 = (data.get("usuario_2") or {}).get("uid")
        if uid in (u1, u2):
            doc.reference.delete()

    # Mensajes a soporte y reportes que mandó esta persona (los reportes que
    # otras personas hicieron sobre ella se conservan para moderación).
    for coleccion in ("contactos_soporte", "pruebas_mail", "reportes"):
        for doc in db.collection(coleccion).where("uid", "==", uid).stream():
            doc.reference.delete()

    try:
        auth.delete_user(uid)
    except Exception as e:
        print(f"eliminar_cuenta: error borrando la cuenta de Auth {uid}: {e}")


# ─────────────────────────────────────────────────────────────────────────
# FUNCIÓN TEMPORAL DE UN SOLO USO -- borrar después de correrla una vez.
#
# Se reemplazó la lista de green/red flags del juego (FLAGS en
# gemelo-setup.html / FLAGS_JUEGO en gemelo_perfil.py) por una nueva -- los
# votos viejos guardados en gemelo_setup/data.etapa5.flags quedaron
# apuntando a índices que ahora significan un comportamiento distinto (o ni
# siquiera existen si la lista nueva es más corta), así que la preferencia
# de personalidad que se calculaba a partir de esos votos (ver
# gemelo_perfil._construir_preferencias_pareja_personalidad) queda mal
# interpretada en cualquiera que ya haya completado el juego con la lista
# vieja. Esto borra SOLO ese campo puntual (etapa5.flags) para todos los
# que ya lo tengan, dejando el resto del onboarding intacto, y regenera
# gemelo/perfil de cada uno para que el cambio se refleje al toque -- así
# el juego vuelve a aparecer sin contestar y lo pueden rejugar con la
# lista nueva.
#
# Restringida a "estar logueado" nomás -- el chequeo por email específico
# rebotó porque la cuenta de prueba usada para dispararla no coincidía, y
# no vale la pena perseguir el email exacto para algo de un solo uso, bajo
# riesgo (solo borra un campo puntual y regenera perfiles, nunca borra
# cuentas ni expone datos de nadie) y que se borra apenas se corre.
# ─────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────
@https_fn.on_call(timeout_sec=300, memory=MemoryOption.MB_512)
def limpiar_flags_viejas(request: https_fn.CallableRequest):
    if request.auth is None:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.PERMISSION_DENIED,
            "No autorizado."
        )

    db = firestore.client()
    limpiados = []

    for doc in db.collection_group("gemelo_setup").stream():
        if doc.id != "data":
            continue
        data = doc.to_dict()
        if not (data.get("etapa5") or {}).get("flags"):
            continue

        doc.reference.update({"etapa5.flags": firestore.DELETE_FIELD})

        uid = doc.reference.parent.parent.id
        try:
            nuevo_setup = doc.reference.get().to_dict()
            perfil = construir_perfil_gemelo(nuevo_setup)
            db.collection("usuarios").document(uid).collection("gemelo").document("perfil").set(perfil)
        except Exception as e:
            print(f"limpiar_flags_viejas: error regenerando perfil de {uid}: {e}")

        limpiados.append(uid)

    return {"limpiados": limpiados, "total": len(limpiados)}


# ─────────────────────────────────────────────────────────────────────────
# FUNCIÓN TEMPORAL DE DIAGNÓSTICO -- borrar cuando ya no haga falta.
#
# "Forzar la corrida de matches" (buscar_parejas_pendientes +
# procesar_parejas_pendientes) devolvió "no se corrió ninguna simulación" --
# esto lee el estado real de Firestore para saber por qué: si es porque no
# hay parejas pendientes, porque todas dieron un score por debajo del
# umbral (comportamiento esperado: si no superan el umbral, no se gasta en
# una simulación real de OpenAI), o porque algo tiró una excepción real.
# ─────────────────────────────────────────────────────────────────────────
# ─────────────────────────────────────────────────────────────────────────
@https_fn.on_call(timeout_sec=120, memory=MemoryOption.MB_512)
def diagnostico_matches(request: https_fn.CallableRequest):
    correo = ((request.auth.token or {}).get("email") or "").lower() if request.auth else ""
    admins = {c.strip().lower() for c in os.getenv("ADMIN_EMAILS", "").split(",") if c.strip()}
    if not correo or correo not in admins:
        raise https_fn.HttpsError(
            https_fn.FunctionsErrorCode.PERMISSION_DENIED,
            "No autorizado."
        )

    db = firestore.client()

    # {"resetear_errores": true} vuelve a poner en PENDIENTE cualquier
    # pareja que haya quedado en ERROR, así procesar_parejas_pendientes la
    # vuelve a tomar en la próxima corrida forzada (por default solo mira
    # estado == PENDIENTE, nunca reintenta un ERROR solo).
    if (request.data or {}).get("resetear_errores"):
        reseteadas = 0
        for doc in db.collection("parejas_pendientes").where("estado", "==", "ERROR").stream():
            doc.reference.update({"estado": "PENDIENTE", "error": None})
            reseteadas += 1
        return {"reseteadas": reseteadas}

    # {"eliminar_par_id": "<uid1>_<uid2>"} borra ese match por completo --
    # conexiones/{par_id} (y su subcolección simulaciones) + parejas_pendientes
    # /{par_id}, para un caso puntual que no debería haberse creado (ej: el
    # filtro de género/orientación corrió con código viejo antes de un fix).
    eliminar_par_id = (request.data or {}).get("eliminar_par_id")
    if eliminar_par_id:
        con_ref = db.collection("conexiones").document(eliminar_par_id)
        for sub in con_ref.collection("simulaciones").stream():
            sub.reference.delete()
        con_existia = con_ref.get().exists
        con_ref.delete()
        pend_ref = db.collection("parejas_pendientes").document(eliminar_par_id)
        pend_existia = pend_ref.get().exists
        pend_ref.delete()
        return {"conexion_borrada": con_existia, "pareja_pendiente_borrada": pend_existia}

    pendientes = []
    for doc in db.collection("parejas_pendientes").stream():
        d = doc.to_dict()
        pendientes.append({
            "par_id": d.get("par_id"),
            "estado": d.get("estado"),
            "usuario_1": (d.get("usuario_1") or {}).get("nombre"),
            "usuario_2": (d.get("usuario_2") or {}).get("nombre"),
            "error": d.get("error"),
        })

    conexiones_recientes = []
    for doc in db.collection("conexiones").order_by("creado", direction=firestore.Query.DESCENDING).limit(50).stream():
        d = doc.to_dict()
        conexiones_recientes.append({
            "par_id": doc.id,
            "usuario_1": (d.get("usuario_1") or {}).get("nombre"),
            "usuario_1_uid": (d.get("usuario_1") or {}).get("uid"),
            "usuario_2": (d.get("usuario_2") or {}).get("nombre"),
            "usuario_2_uid": (d.get("usuario_2") or {}).get("uid"),
            "ultimo_score": d.get("ultimo_score"),
            "supera_umbral": d.get("supera_umbral"),
        })

    return {
        "umbral_actual": motor.UMBRAL_MATCH,
        "parejas_pendientes_count": len(pendientes),
        "parejas_pendientes": pendientes,
        "conexiones_recientes": conexiones_recientes,
    }
