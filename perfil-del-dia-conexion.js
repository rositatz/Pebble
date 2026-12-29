// Une el botón de Peb con la cuenta y las funciones de Firebase. Va después
// del script de cada página, que es quien inicia la app.
import { getApp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js";
import { getAuth, onAuthStateChanged } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js";
import { getFunctions, httpsCallable } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-functions.js";

const app = getApp();
const funciones = getFunctions(app);
const ETAPAS_DEL_DIA = ["disponible", "info", "revelado", "aceptado", "rechazado", "sin_personas"];

const hoy = () => new Date(Date.now() - 3 * 60 * 60 * 1000).toISOString().slice(0, 10);

async function llamar(nombre, datos = {}) {
  try {
    return (await httpsCallable(funciones, nombre)(datos)).data;
  } catch (e) {
    console.warn(`${nombre}:`, e);
    const propio = ["functions/failed-precondition", "functions/not-found", "functions/unavailable"];
    throw new Error(propio.includes(e.code) && e.message.includes(" ") ? e.message : "");
  }
}

// La etapa de hoy queda en el navegador para no consultarla en cada página.
function conexion(uid) {
  const clave = `pebble_perfil_del_dia_${uid}`;
  const recordar = (r) => {
    try {
      const etapa = r.etapa === "no_disponible" ? "rechazado" : r.etapa;
      if (r.fecha === hoy() && ETAPAS_DEL_DIA.includes(etapa))
        localStorage.setItem(clave, JSON.stringify({ fecha: r.fecha, etapa }));
    } catch {}
    return { ...r, deOtroDia: !!r.fecha && r.fecha !== hoy() };
  };
  return {
    estado: async () => {
      try {
        const g = JSON.parse(localStorage.getItem(clave));
        if (g?.fecha === hoy()) return g;
      } catch {}
      return recordar(await llamar("ver_perfil_del_dia", { soloEstado: true }));
    },
    ver: async () => recordar(await llamar("ver_perfil_del_dia")),
    revelar: async (fecha) => recordar(await llamar("revelar_perfil_del_dia", { fecha })),
    responder: async (acepta, fecha) => recordar(await llamar("responder_perfil_del_dia", { acepta, fecha })),
    verPropuesta: (otroUid) => llamar("ver_propuesta", { otroUid }),
    responderPropuesta: (otroUid, acepta) => llamar("responder_propuesta", { otroUid, acepta }),
  };
}

let iniciado = null;
onAuthStateChanged(getAuth(app), (user) => {
  if (!user) return iniciado && window.PerfilDelDia.quitar();
  if (iniciado === user.uid) return;
  iniciado = user.uid;
  window.PerfilDelDia.iniciar(conexion(user.uid)).catch(() => {});
  const de = new URLSearchParams(location.search).get("propuesta");
  if (de) {
    history.replaceState(null, "", location.pathname);
    window.PerfilDelDia.abrirPropuesta(de);
  }
});
