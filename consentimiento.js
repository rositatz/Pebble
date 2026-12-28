// Pide aceptar los términos y la política de privacidad vigentes antes de usar
// la app. Va después del script de cada página, que es quien inicia Firebase.
// Al cambiar algo importante en esos textos, subir VERSION: se vuelve a pedir.
import { getApp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-app.js";
import { getAuth, onAuthStateChanged, signOut } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-auth.js";
import { getFirestore, doc, getDoc, setDoc, serverTimestamp } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-firestore.js";
import { getFunctions, httpsCallable } from "https://www.gstatic.com/firebasejs/10.12.2/firebase-functions.js";

const VERSION = "2026-12-27";
const app = getApp();
const auth = getAuth(app);
const db = getFirestore(app);

const CSS = `
#pblConsent{position:fixed;inset:0;z-index:100000;display:flex;align-items:center;justify-content:center;padding:20px;background:rgba(0,0,0,.62);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);font-family:"Open Sans",sans-serif}
#pblConsent *{box-sizing:border-box}
#pblConsent .c{width:100%;max-width:460px;max-height:calc(100dvh - 40px);overflow-y:auto;background:#fff;color:#000;border-radius:22px;padding:28px 24px 22px;text-align:left;line-height:1.5}
#pblConsent h2{font-family:"Bricolage Grotesque",sans-serif;font-size:1.35rem;font-weight:800;letter-spacing:-.02em;margin:0 0 8px;color:#000}
#pblConsent p{font-size:.88rem;color:#4d4d4d;margin:0 0 14px}
#pblConsent a{color:#b84400;font-weight:600;text-decoration:underline}
#pblConsent label{display:flex;gap:12px;align-items:flex-start;padding:13px 14px;margin:0 0 8px;border:1px solid rgba(0,0,0,.14);border-radius:14px;font-size:.86rem;color:#000;cursor:pointer}
#pblConsent label:has(input:checked){border-color:#ff751f;background:#fff6f0}
#pblConsent input{width:20px;height:20px;margin:1px 0 0;flex:none;accent-color:#ff751f;cursor:pointer}
#pblConsent .op{margin-top:16px}
#pblConsent .op b{display:block}
#pblConsent small{display:block;font-size:.78rem;color:#5c5c5c;margin-top:2px}
#pblConsent button{width:100%;min-height:48px;border:0;border-radius:100px;font:700 .95rem "Open Sans",sans-serif;cursor:pointer;margin-top:8px}
#pblConsent .si{background:#ff751f;color:#000}
#pblConsent .si:disabled{background:#e4e2e0;color:#6d6d6d;cursor:not-allowed}
#pblConsent .no{background:none;color:#4d4d4d;font-weight:600;font-size:.86rem;min-height:42px;margin-top:4px}
#pblConsent .bo{background:none;border:1.5px solid rgba(0,0,0,.2);color:#000}
#pblConsent .er{color:#b3261e;font-weight:600;min-height:0;margin:8px 0 0}
#pblConsent .er:empty{display:none}
#pblConsent :focus-visible{outline:3px solid #000;outline-offset:2px}
#pblConsent h2:focus{outline:none}`;

const AVISO = { nueva: ["Antes de empezar", "Pebble trabaja con información muy personal. Queremos que sepas qué aceptás."], previa: ["Actualizamos nuestros términos", "Ahora explican mejor qué hacemos con tus datos, qué puede contar tu gemelo y cuáles son tus derechos. Para seguir usando Pebble necesitamos que los aceptes."] };

function mostrar(user, datos) {
  if (document.getElementById("pblConsent")) return;
  const previa = datos.terminosAceptados === true;
  const preguntarAprendizaje = datos.consentimientoAprendizajeChats === undefined;
  const [titulo, texto] = previa ? AVISO.previa : AVISO.nueva;
  const caja = document.createElement("div");
  caja.id = "pblConsent";
  caja.setAttribute("role", "dialog");
  caja.setAttribute("aria-modal", "true");
  caja.setAttribute("aria-labelledby", "pblConsentTitulo");
  caja.innerHTML = `<style>${CSS}</style>
    <div class="c" data-v="pedir">
      <h2 id="pblConsentTitulo" tabindex="-1">${titulo}</h2>
      <p>${texto}</p>
      <label><input type="checkbox" data-r><span>Tengo 18 años o más y acepto los <a href="./terminos.html" target="_blank" rel="noopener">Términos y condiciones</a>.</span></label>
      <label><input type="checkbox" data-r><span>Leí la <a href="./privacidad.html" target="_blank" rel="noopener">Política de privacidad</a> y acepto que Pebble use mis datos para darme el servicio y los guarde en servidores fuera de la Argentina.</span></label>
      <label><input type="checkbox" data-r><span>Doy mi consentimiento expreso para que Pebble use mis datos sensibles para armar mi gemelo y calcular compatibilidad: mi orientación sexual y, solo si decido contarlo, mi religión, mis ideas políticas o cosas de mi salud emocional.</span></label>
      ${preguntarAprendizaje ? `<label class="op"><input type="checkbox" data-aprender><span><b>Opcional: que mi gemelo aprenda de mis mensajes</b><small>Lee solo lo que escribís vos, para hablar más parecido a vos. No cambia tu compatibilidad y lo podés apagar desde tu perfil.</small></span></label>` : ""}
      <p class="er" role="alert"></p>
      <button type="button" class="si" disabled>Aceptar y continuar</button>
      <button type="button" class="no">No quiero aceptar</button>
    </div>
    <div class="c" data-v="rechazar" hidden style="display:none">
      <h2 tabindex="-1">Está bien, vos elegís</h2>
      <p>Sin estos permisos no podemos armar tu gemelo ni mostrarte personas. Podés salir y decidirlo después, o eliminar tu cuenta con todos tus datos.</p>
      <p class="er" role="alert"></p>
      <button type="button" class="si" data-volver>Volver</button>
      <button type="button" class="bo" data-salir>Cerrar sesión</button>
      <button type="button" class="no" data-eliminar>Eliminar mi cuenta</button>
    </div>`;
  document.body.appendChild(caja);
  const scroll = document.body.style.overflow;
  document.body.style.overflow = "hidden";
  const [pedir, rechazar] = caja.querySelectorAll(".c");
  const $ = (s) => caja.querySelector(s);
  const ver = (cual) => {
    for (const v of [pedir, rechazar]) {
      v.hidden = v !== cual;
      v.style.display = v === cual ? "" : "none";
    }
    cual.querySelector("h2").focus();
  };
  const obligatorias = [...caja.querySelectorAll("[data-r]")];
  const boton = pedir.querySelector(".si");
  pedir.addEventListener("change", () => (boton.disabled = !obligatorias.every((c) => c.checked)));
  caja.addEventListener("keydown", (e) => {
    if (e.key === "Escape") e.stopPropagation();
    if (e.key !== "Tab") return;
    const f = [...caja.querySelectorAll("a,button,input")].filter((x) => !x.disabled && x.offsetParent);
    if (e.shiftKey && !f.includes(document.activeElement)) (e.preventDefault(), f.at(-1).focus());
    else if (e.shiftKey && document.activeElement === f[0]) (e.preventDefault(), f.at(-1).focus());
    else if (!e.shiftKey && document.activeElement === f.at(-1)) (e.preventDefault(), f[0].focus());
  });

  boton.onclick = async () => {
    boton.disabled = true;
    boton.textContent = "Guardando…";
    const ahora = serverTimestamp();
    const cambios = {
      terminosAceptados: true,
      terminosVersion: VERSION,
      terminosAceptadosFecha: ahora,
      declaraMayorDeEdad: true,
      consentimientoDatosSensibles: true,
      consentimientoTransferencia: true,
    };
    if (preguntarAprendizaje) {
      const aprender = $("[data-aprender]").checked;
      cambios.consentimientoAprendizajeChats = aprender;
      cambios.consentimientoAprendizajeChatsFecha = aprender ? ahora : null;
    }
    // La usa calcular_retencion_diaria: día de alta en hora argentina.
    if (!previa && !datos.fecha_signup)
      cambios.fecha_signup = new Date(Date.parse(user.metadata.creationTime) - 3 * 60 * 60 * 1000).toISOString().slice(0, 10);
    try {
      await setDoc(doc(db, "usuarios", user.uid), cambios, { merge: true });
    } catch (e) {
      console.error("consentimiento:", e);
      pedir.querySelector(".er").textContent = "No se pudo guardar. Revisá tu conexión y probá de nuevo.";
      boton.disabled = false;
      boton.textContent = "Aceptar y continuar";
      return;
    }
    const enPagina = (n) => new RegExp(`/${n}(\\.html)?$`).test(location.pathname);
    if (!previa && datos.gemelo_completado !== true && enPagina("home")) return void (location.href = "./gemelo-setup.html");
    if (preguntarAprendizaje && enPagina("perfil")) return void location.reload();
    caja.remove();
    document.body.style.overflow = scroll;
  };
  $(".no").onclick = () => ver(rechazar);
  $("[data-volver]").onclick = () => ver(pedir);
  $("[data-salir]").onclick = async () => {
    localStorage.removeItem("pebble_login_time");
    await signOut(auth);
    location.href = "./home.html";
  };
  $("[data-eliminar]").onclick = async (ev) => {
    if (!confirm("¿Eliminar tu cuenta? Se borran tu perfil, tu gemelo, tus conversaciones y tus matches. No se puede deshacer.")) return;
    const b = ev.currentTarget;
    b.disabled = true;
    b.textContent = "Eliminando…";
    try {
      await httpsCallable(getFunctions(app), "eliminar_cuenta")();
      localStorage.removeItem("pebble_login_time");
      await signOut(auth).catch(() => {});
      location.href = "./index.html";
    } catch (e) {
      console.error("eliminar_cuenta:", e);
      rechazar.querySelector(".er").textContent = "No se pudo eliminar. Probá de nuevo o escribinos a pebble@pebble.ar.";
      b.disabled = false;
      b.textContent = "Eliminar mi cuenta";
    }
  };
  pedir.querySelector("h2").focus();
}

onAuthStateChanged(auth, async (user) => {
  if (!user) return document.getElementById("pblConsent")?.remove();
  try {
    const snap = await getDoc(doc(db, "usuarios", user.uid));
    const datos = snap.exists() ? snap.data() : {};
    if (auth.currentUser?.uid === user.uid && datos.terminosVersion !== VERSION) mostrar(user, datos);
  } catch (e) {
    console.warn("consentimiento:", e);
  }
});
