// Perfil del día: botón de Peb + ventana. Ver app/docs/perfil-del-dia.md.
// PerfilDelDia.iniciar(api), con api = { estado, ver, revelar, responder,
// verPropuesta, responderPropuesta }.
(function () {
  const IMG = "./images/peb/";

  const CSS = `
.pd-btn{position:fixed;right:24px;bottom:calc(var(--nav-bot,68px) + 26px);z-index:190;width:84px;height:76px;padding:0;border:0;border-radius:24px;cursor:pointer;background:var(--orange,#ff751f);box-shadow:0 7px 0 #b8480a,0 14px 26px rgba(0,0,0,.26);transition:transform .12s,box-shadow .12s,background .2s;touch-action:manipulation;-webkit-tap-highlight-color:transparent}
.pd-btn:hover{background:#ff8536;transform:translateY(-2px);box-shadow:0 9px 0 #b8480a,0 18px 30px rgba(0,0,0,.28)}
.pd-btn:active{transform:translateY(6px);box-shadow:0 1px 0 #b8480a,0 5px 10px rgba(0,0,0,.25)}
.pd-btn:focus-visible,.pd-caja button:focus-visible{outline:3px solid #000;outline-offset:3px}
.pd-btn i{position:absolute;inset:7px;border-radius:18px;background:#000}
.pd-btn img{position:absolute;left:50%;bottom:7px;height:80px;transform:translateX(-50%);clip-path:inset(0 -20px 0 -20px round 0 0 18px 18px);pointer-events:none}
.pd-btn.usado{cursor:default;background:#c9c6c2;box-shadow:none;transform:translateY(7px)}
.pd-btn.pendiente{cursor:pointer}.pd-btn.pendiente:hover{background:#bdb9b4}
.pd-btn.abriendo{cursor:progress}.pd-btn.abriendo img{animation:pd-late .7s infinite alternate}
.pd-btn.usado i{background:#2b2a29}
.pd-btn.usado img{height:auto;width:66px;bottom:14px}
.pd-velo{position:fixed;inset:0;z-index:600;display:flex;align-items:center;justify-content:center;padding:24px;background:rgba(0,0,0,.55);animation:pd-ap .2s}
.pd-caja{position:relative;width:100%;max-width:900px;height:min(600px,calc(100vh - 48px));overflow:hidden;border-radius:26px;background:var(--surf-1,#fff);color:#000;font-family:var(--font-body,sans-serif);box-shadow:0 24px 70px rgba(0,0,0,.35);}
.pd-caja.entra{animation:pd-sube .32s cubic-bezier(.2,.9,.3,1.1)}
.pd-caja.osc{background:#000;color:#fff}
.pd-caja:focus{outline:0}
.pd-caja p{margin:0}
.pd-x{position:absolute;right:16px;top:16px;z-index:3;width:40px;height:40px;border:0;border-radius:50%;background:rgba(0,0,0,.07);color:inherit;font-size:18px;cursor:pointer}
.osc .pd-x{background:rgba(255,255,255,.14)}
.pd-dos{display:grid;grid-template-columns:1.2fr 1fr;height:100%}
.pd-txt{display:flex;flex-direction:column;justify-content:center;padding:48px 20px 48px 56px}
.pd-peb{align-self:center;justify-self:center;width:88%;max-width:400px}
.pd-h{margin:0;font:800 clamp(2.4rem,5.4vw,3.6rem)/1 var(--font-display,sans-serif);letter-spacing:-.03em}
.pd-h b{color:var(--orange,#ff751f);font-weight:800}
.pd-sub{margin-top:18px!important;font-size:1.02rem;line-height:1.55;color:#4d4d4d}
.osc .pd-sub{color:#cfcdca}
.pd-acc{display:flex;gap:12px;align-items:center;margin-top:30px}
.pd-b{min-height:50px;padding:0 20px;white-space:nowrap;border-radius:6px;border:0;background:var(--orange,#ff751f);color:#000;font:700 .8rem var(--font-body,sans-serif);letter-spacing:.05em;text-transform:uppercase;cursor:pointer;clip-path:polygon(0 0,calc(100% - 10px) 0,100% 10px,100% 100%,10px 100%,0 calc(100% - 10px))}
.pd-b:hover{background:#ff8536}
.pd-b.g{clip-path:none;background:none;border:1.5px solid rgba(0,0,0,.2);color:inherit}
.pd-b.g:hover{background:rgba(0,0,0,.05)}
.osc .pd-b.g{border-color:rgba(255,255,255,.35)}
.osc .pd-b.g:hover{background:rgba(255,255,255,.1)}
.pd-b:disabled{opacity:.55;cursor:wait}
.pd-ini{align-self:center;justify-self:center;width:min(290px,70%);aspect-ratio:1;border-radius:50%;display:grid;place-items:center;background:linear-gradient(145deg,var(--orange-light,#ffbb30),var(--orange,#ff751f));color:#000;font:800 8.4rem var(--font-display,sans-serif)}
.pd-n{font:800 2.1rem/1.1 var(--font-display,sans-serif);letter-spacing:-.02em}
.pd-m{margin-top:6px!important;font-size:.92rem;color:#5f5d5b}
.osc .pd-m{color:#bdbbb8}
.pd-oc{display:flex;gap:7px;align-items:flex-start;margin-top:7px;font-size:.92rem;line-height:1.35;text-align:left;overflow-wrap:anywhere}
.pd-oc svg{flex:none;width:17px;height:17px;margin-top:1px;fill:none;stroke:#ff751f;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.pd-bio{font:italic 300 1.08rem/1.65 var(--font-serif,serif);color:#4d4d4d}
.osc .pd-bio{margin:22px 0;color:#e6e4e1;font-size:1.2rem}
.pd-tags span{display:inline-block;margin:0 7px 8px 0;padding:6px 14px;border-radius:20px;border:1px solid rgba(0,0,0,.13);background:#f5f4f3;font-size:.82rem;color:#4d4d4d}
.pd-tags .c{border-color:rgba(255,117,31,.45);background:rgba(255,117,31,.09);color:#b34700}
.osc .pd-tags span{border-color:rgba(255,255,255,.2);background:rgba(255,255,255,.1);color:#eee}
.osc .pd-tags .c{border-color:var(--orange,#ff751f);background:rgba(255,117,31,.2);color:#ffb488}
.pd-per{display:grid;grid-template-columns:330px 1fr;height:100%}
.pd-lado{display:flex;flex-direction:column;padding:26px;border-right:1px solid rgba(0,0,0,.08);background:#f5f4f3}
.pd-foto{flex:1;min-height:120px;border-radius:18px;background:#000 center 20%/cover;display:grid;place-items:center;color:#fff;font:800 5rem var(--font-display,sans-serif)}
.pd-lado .pd-n{font-size:1.6rem;margin-top:16px}
.pd-lado .pd-acc{margin-top:18px}
.pd-lado .pd-b{flex:1;padding:0 8px}
.pd-lado .pd-b:last-child{flex:1.5}
.pd-info{overflow-y:auto;padding:30px 34px 34px}
.pd-pct{display:flex;align-items:center;gap:16px;padding-right:44px}
.pd-pct b{font:800 4rem/1 var(--font-display,sans-serif);letter-spacing:-.04em;color:var(--orange,#ff751f)}
.pd-pct span{font-size:.95rem;line-height:1.45;color:#4d4d4d}
.pd-t{margin:26px 0 11px!important;font-size:.7rem;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:#6d6b69}
.pd-col{display:grid;grid-template-columns:1fr 1fr;gap:0 28px}
.pd-r{display:flex;gap:10px;margin-bottom:10px;font-size:.9rem;line-height:1.45}
.pd-r i{flex:none;width:21px;height:21px;border-radius:50%;display:grid;place-items:center;font:800 .85rem var(--font-display,sans-serif);background:var(--orange,#ff751f);color:#000}
.pd-r.no i{background:#000;color:#fff}
.pd-info .pd-nota{margin:12px 0 0;font-size:.8rem;line-height:1.45;color:#6b6b6b}
.pd-info .pd-ha{margin-bottom:6px;font-size:.9rem;line-height:1.45;color:#4d4d4d}
.pd-ba{margin-bottom:11px;font-size:.86rem}
.pd-ba div{display:flex;justify-content:space-between;margin-bottom:5px}
.pd-ba div b{color:#b34700}
.pd-ba u{display:block;height:7px;border-radius:4px;background:#efedea;overflow:hidden}
.pd-ba u s{display:block;height:100%;border-radius:4px;background:linear-gradient(90deg,var(--orange-light,#ffbb30),var(--orange,#ff751f))}
.pd-fotos{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.pd-fotos button{aspect-ratio:1;padding:0;border:0;border-radius:12px;background:#ddd center 20%/cover;cursor:zoom-in}
button.pd-foto{width:100%;padding:0;border:0;cursor:zoom-in}
.pd-banda{display:flex;align-items:center;gap:12px;height:64px;margin:-30px -34px 24px;padding:0 34px;overflow:hidden;background:#000;color:#fff;font:800 1.05rem var(--font-display,sans-serif)}
.pd-banda img{height:60px;align-self:flex-end;margin-bottom:-12px}
.pd-circ{align-self:center;justify-self:center;width:320px;height:320px;border-radius:50%;background:#000;display:grid;place-items:center;overflow:hidden}
.pd-circ img{width:78%}
@keyframes pd-late{to{opacity:.45}}
@keyframes pd-ap{from{opacity:0}}
@keyframes pd-sube{from{opacity:0;transform:translateY(24px) scale(.97)}}
@media (max-width:700px){
.pd-btn{right:14px;bottom:calc(var(--nav-bot,68px) + 20px);width:74px;height:68px;border-radius:21px}
.pd-btn img{height:71px}.pd-btn.usado img{width:58px;bottom:12px}
.pd-velo{padding:0;align-items:stretch}
.pd-caja{max-width:none;height:100dvh;border-radius:0}
.pd-dos{grid-template-columns:1fr;grid-template-rows:44% 1fr}
.pd-dos>:last-child{order:-1;align-self:end}
.pd-peb{width:66%;max-width:270px}.pd-ini{width:150px;font-size:4.4rem}.pd-circ{width:210px;height:210px}
.pd-txt{justify-content:flex-start;padding:26px 24px 24px}
.pd-txt .pd-acc{flex-direction:column-reverse;align-items:stretch;margin-top:auto}
.pd-per{display:block;overflow-y:auto;padding-bottom:84px}
.pd-lado{border:0;padding:16px 16px 18px}.pd-foto{flex:none;height:300px}
.pd-lado .pd-acc{position:absolute;left:0;right:0;bottom:0;margin:0;padding:14px 16px calc(14px + env(safe-area-inset-bottom,0px));background:#fff;border-top:1px solid rgba(0,0,0,.08);z-index:2}
.pd-info{overflow:visible;padding:24px 20px}.pd-pct{padding-right:0}.pd-col{grid-template-columns:1fr}
.pd-banda{margin:-24px -20px 22px;padding:0 20px}
.pd-caja:not(.osc) .pd-x{background:rgba(255,255,255,.9)}
}
@media (prefers-reduced-motion:reduce){.pd-btn,.pd-btn img,.pd-velo,.pd-caja{animation:none;transition:none}}
`;

  let api, boton, velo, volverA, ocupado;

  const esc = (t) =>
    String(t ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const fondo = (url) =>
    /^(https:|data:image\/|\.\/)/.test(url || "")
      ? `style="background-image:url(&quot;${esc(url.replace(/["\\\n]/g, encodeURIComponent))}&quot;)"`
      : "";
  const acc = (...b) =>
    `<div class="pd-acc">${b.map(([t, a, g]) => `<button class="pd-b${g ? " g" : ""}" data-a="${a}">${esc(t)}</button>`).join("")}</div>`;
  const tags = (l) =>
    `<div class="pd-tags">${(l || []).map((i) => `<span${i.compartido ? ' class="c"' : ""}>${esc(i.nombre)}</span>`).join("")}</div>`;
  const razon = (l, no) =>
    (l || []).map((t) => `<div class="pd-r${no ? " no" : ""}"><i>${no ? "−" : "+"}</i><span>${esc(t)}</span></div>`).join("");
  const ICONO = {
    estudio: '<path d="M22 9L12 4 2 9l10 5 10-5z"/><path d="M6 11.2V16c0 1.4 2.7 3 6 3s6-1.6 6-3v-4.8"/>',
    trabajo: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 12.5h18"/>',
  };
  const ocupacion = (l) =>
    (l || []).map((o) => `<div class="pd-oc"><svg viewBox="0 0 24 24" aria-hidden="true">${ICONO[o.tipo] || ""}</svg><span>${esc(o.texto)}</span></div>`).join("");
  const titulo = (t) => `<p class="pd-t">${esc(t)}</p>`;
  const dos = (texto, imagen) =>
    `<div class="pd-dos"><div class="pd-txt">${texto}</div>${imagen}</div>`;

  const pantallas = {
    sorpresa: () => ({
      oscura: true,
      html: dos(
        `<h2 class="pd-h">¿Será tu<br><b>alma gemela?</b></h2><p class="pd-sub">Una persona por día.<br>Vos elegís si querés conocerla.</p>${acc(["Ver quién es", "pista"])}`,
        `<img class="pd-peb" src="${IMG}estrella.webp" alt="">`,
      ),
    }),
    pista: (p) => ({
      oscura: true,
      html: dos(
        `<h2 class="pd-n">${esc(p.inicial)}${p.edad ? `, ${p.edad} años` : ""}</h2><p class="pd-m">${esc(p.ciudad)}</p>${p.bio ? `<p class="pd-bio">${esc(p.bio)}</p>` : "<br>"}${tags(p.intereses)}${acc(["No me interesa", "paso", 1], ["Ver la compatibilidad", "revelar"])}`,
        `<div class="pd-ini" aria-hidden="true">${esc(p.inicial)}</div>`,
      ),
    }),
    perfil: (p, esPropuesta) => {
      const otras = (p.diferencias || []).filter((d) => !(p.por_que_no || []).includes(d));
      return {
        html: `<div class="pd-per"><div class="pd-lado">${p.foto ? `<button type="button" class="pd-foto" data-foto aria-label="Ver la foto en grande" ${fondo(p.foto)}></button>` : `<div class="pd-foto">${esc(p.nombre[0])}</div>`}
<h2 class="pd-n">${esc(p.nombre)}${p.edad ? `, ${p.edad}` : ""}</h2><p class="pd-m">${esc([p.ciudad, ...(p.identidad || [])].filter(Boolean).join(" · "))}</p>${ocupacion(p.ocupacion)}
${acc(["Paso", "paso", 1], ["Me interesa", "acepto"])}</div>
<div class="pd-info" tabindex="0" aria-label="Perfil de ${esc(p.nombre)}">
${esPropuesta ? `<div class="pd-banda"><img src="${IMG}saludo.webp" alt="">${esc(p.nombre)} ya dijo que sí</div>` : ""}
<div class="pd-pct"><b>${Number(p.porcentaje)}%</b><span>de compatibilidad.<br>El número orienta, la decisión es tuya.</span></div>
<div class="pd-col"><div>${titulo("Por qué sí")}${razon(p.por_que_si)}</div><div>${titulo("Por qué no")}${razon(p.por_que_no, 1)}</div></div>
${p.para_hablar?.length ? titulo("Si hacen match, para empezar a hablar") + p.para_hablar.map((t) => `<p class="pd-ha">${esc(t)}</p>`).join("") : ""}
${p.bio ? titulo(`Sobre ${p.nombre}`) + `<p class="pd-bio">${esc(p.bio)}</p>` : ""}
${titulo("La compatibilidad, por partes")}<div class="pd-col">${(p.barras || []).map((b) => `<div class="pd-ba"><div><span>${esc(b.nombre)}</span><b>${Number(b.valor)}%</b></div><u><s style="width:${Number(b.valor)}%"></s></u></div>`).join("")}</div><p class="pd-nota">Van de la que más pesa a la que menos.${p.barras?.some((b) => b.pendiente) ? " Sus gemelos todavía no hablaron, así que por ahora esa parte vale 50%." : ""}</p>
${otras.length ? titulo("Más diferencias") + razon(otras, 1) : ""}
${p.intereses?.length ? titulo("Intereses, en naranja los que compartís") + tags(p.intereses) : ""}
${p.fotos?.length ? titulo("Fotos") + `<div class="pd-fotos">${p.fotos.map((f, i) => `<button type="button" data-foto="${i}" aria-label="Ver la foto ${i + 1} en grande" ${fondo(f)}></button>`).join("")}</div>` : ""}
</div></div>`,
      };
    },
    enviado: (p) => aviso("saludo", `Ya le avisamos a ${p.nombre}`, "Va a ver tu perfil y decidir. Si también le interesa, son match."),
    paso: () => aviso("dormido", "Será otra persona", "No le decimos nada a nadie. Mañana hay un perfil nuevo."),
    sin_personas: () => aviso("dormido", "Hoy no hay nadie nuevo", "No quedó nadie que encaje con lo que buscás. Probá mañana."),
    falta_gemelo: () => aviso("lupa", "Primero, tu gemelo", "Peb necesita tus respuestas para encontrarte a alguien. Completalas y volvé a tocar el botón.", ["Ahora no", "cerrar", 1], ["Completar mi gemelo", "gemelo"]),
    no_disponible: () => aviso("dormido", "Ese perfil ya no está disponible", "Puede haber cambiado lo que busca o pausado su cuenta."),
    error: (m) => aviso("dormido", "No pudimos abrirlo", m || "Probá de nuevo en un rato."),
    match: (p) => ({
      oscura: true,
      html: dos(
        `<h2 class="pd-h">Un sí de<br><b>los dos lados</b></h2><p class="pd-sub">Vos y ${esc(p.nombre)} ya son match.</p>${acc(["Más tarde", "cerrar", 1], [`Escribirle a ${p.nombre}`, "escribir"])}`,
        `<img class="pd-peb" src="${IMG}bufanda.webp" alt="">`,
      ),
    }),
  };

  function aviso(peb, t, sub, ...botones) {
    return {
      html: dos(
        `<h2 class="pd-h" style="font-size:clamp(2rem,4.4vw,2.8rem)">${esc(t)}</h2><p class="pd-sub">${esc(sub)}</p>${acc(...(botones.length ? botones : [["Listo", "cerrar"]]))}`,
        `<div class="pd-circ"><img src="${IMG}${peb}.webp" alt=""></div>`,
      ),
    };
  }

  let actual = {};

  function mostrar(nombre, ...datos) {
    const v = pantallas[nombre](...datos);
    const entra = !velo;
    if (!velo) {
      volverA = document.activeElement;
      velo = document.createElement("div");
      velo.className = "pd-velo";
      velo.onclick = (e) => {
        if (e.target === velo) cerrar();
        const foto = e.target.closest("[data-foto]");
        if (foto) verFotos(foto.dataset.foto);
        const a = e.target.closest("[data-a]")?.dataset.a;
        if (a) hacer(a);
      };
      document.body.append(velo);
      document.body.style.overflow = "hidden";
    }
    velo.innerHTML = `<div class="pd-caja${v.oscura ? " osc" : ""}${entra ? " entra" : ""}" role="dialog" aria-modal="true" aria-label="Perfil del día" tabindex="-1">${v.html}<button class="pd-x" data-a="cerrar" aria-label="Cerrar">✕</button></div>`;
    velo.firstChild.focus({ preventScroll: true });
  }

  function verFotos(i) {
    const p = actual.persona;
    const fotos = VisorFotos.conPerfil(p.foto, p.fotos);
    VisorFotos.abrir(fotos, fotos.indexOf(i === "" ? p.foto : p.fotos[i]));
  }

  function cerrar() {
    if (!velo) return;
    velo.remove();
    velo = null;
    document.body.style.overflow = "";
    volverA?.focus?.();
  }

  function pintarBoton(etapa) {
    const activo = ["disponible", "falta_gemelo"].includes(etapa);
    // Ya lo vio pero no decidió: se apaga igual y al tocarlo vuelve a esa persona.
    const pendiente = ["info", "revelado"].includes(etapa);
    boton.className = `pd-btn${activo ? "" : " usado"}${pendiente ? " pendiente" : ""}`;
    boton.setAttribute("aria-disabled", String(!activo && !pendiente));
    boton.setAttribute(
      "aria-label",
      activo ? "Ver tu perfil de hoy" : pendiente ? "Volver a tu perfil de hoy para decidir" : "Ya viste tu perfil de hoy. Mañana hay otro",
    );
    boton.innerHTML = `<i></i><img src="${IMG}${activo ? "lupa" : "dormido"}.webp" alt="">`;
  }

  function seguir(r) {
    actual = { ...actual, ...r };
    if (!r.deOtroDia) pintarBoton(r.etapa);
    const p = r.persona;
    if (r.etapa === "aceptado") mostrar(r.match ? "match" : "enviado", p);
    else if (r.etapa === "rechazado") mostrar("paso");
    else if (r.etapa === "revelado") mostrar("perfil", p);
    else if (r.etapa === "info") mostrar("pista", p);
    else mostrar(r.etapa);
  }

  function seguirPropuesta(r) {
    if (r.persona) actual.persona = r.persona;
    if (r.estado === "enviada") mostrar("perfil", actual.persona, true);
    else if (r.estado === "match" || r.estado === "aceptada") mostrar("match", actual.persona);
    else if (r.estado === "rechazada") mostrar("paso");
    else mostrar("no_disponible");
  }

  async function hacer(a) {
    if (a === "cerrar") return cerrar();
    if (a === "gemelo") {
      location.href = "./gemelo-setup.html";
      return;
    }
    if (a === "escribir") {
      location.href = `./chats.html?persona=${encodeURIComponent(actual.persona.uid)}&modo=real`;
      return;
    }
    if (ocupado) return;
    ocupado = true;
    velo?.querySelectorAll(".pd-b").forEach((b) => (b.disabled = true));
    try {
      const acepta = a === "acepto";
      if (actual.propuestaDe) seguirPropuesta(await api.responderPropuesta(actual.propuestaDe, acepta));
      else if (a === "pista") seguir(await api.ver());
      else if (a === "revelar") seguir(await api.revelar(actual.fecha));
      else seguir(await api.responder(acepta, actual.fecha));
    } catch (e) {
      mostrar("error", e?.message);
    } finally {
      ocupado = false;
    }
  }

  async function abrirPropuesta(uid) {
    actual = { propuestaDe: uid };
    try {
      seguirPropuesta(await api.verPropuesta(uid));
    } catch (e) {
      mostrar("error", e?.message);
    }
  }

  function quitar() {
    cerrar();
    boton?.remove();
  }

  async function iniciar(conexion) {
    api = conexion;
    if (boton) return ponerBoton();
    document.head.append(Object.assign(document.createElement("style"), { textContent: CSS }));
    boton = Object.assign(document.createElement("button"), { type: "button" });
    boton.onclick = () => {
      if (boton.classList.contains("pendiente")) return retomar();
      if (boton.classList.contains("usado")) return;
      actual = {};
      mostrar("sorpresa");
    };
    // Al volver atrás, o si se usó en otra pestaña o cambió el día.
    addEventListener("pageshow", (e) => e.persisted && repintar());
    document.addEventListener("visibilitychange", () => !document.hidden && repintar());
    document.addEventListener("keydown", (e) => {
      if (!velo) return;
      if (e.key === "Escape") cerrar();
      if (e.key !== "Tab") return;
      const f = [...velo.querySelectorAll("button:not(:disabled),[tabindex='0']")];
      const [primero, ultimo] = [f[0], f[f.length - 1]];
      if (e.shiftKey && (document.activeElement === primero || !f.includes(document.activeElement))) {
        e.preventDefault();
        ultimo.focus();
      } else if (!e.shiftKey && document.activeElement === ultimo) {
        e.preventDefault();
        primero.focus();
      }
    });
    return ponerBoton();
  }

  async function retomar() {
    if (ocupado) return;
    ocupado = true;
    actual = {};
    boton.classList.add("abriendo");
    try {
      seguir(await api.ver());
    } catch (e) {
      mostrar("error", e?.message);
    } finally {
      ocupado = false;
      boton.classList.remove("abriendo");
    }
  }

  async function repintar() {
    if (velo || ocupado || !boton.isConnected) return;
    try {
      const { etapa } = await api.estado();
      if (!velo && !ocupado) pintarBoton(etapa);
    } catch {}
  }

  async function ponerBoton() {
    const { etapa } = await api.estado();
    pintarBoton(etapa);
    document.body.append(boton);
  }

  window.PerfilDelDia = { iniciar, abrirPropuesta, quitar };
})();
