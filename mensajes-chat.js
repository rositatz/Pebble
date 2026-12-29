// Reacciones y edición de los mensajes entre personas (chats.html).
(function () {
  const RAPIDAS = ["👍", "❤️", "😂", "😮", "😢", "🙏"];
  const TODAS = [
    "😀", "😄", "😊", "🥰", "😍", "😘", "😉", "😏",
    "🤣", "😅", "🙈", "🫣", "🤭", "🤔", "🫠", "🙄",
    "😳", "🥺", "😭", "😴", "😡", "🤯", "🥳", "😎",
    "🔥", "✨", "💯", "🎉", "👏", "🙌", "🤝", "💪",
    "👋", "👌", "👎", "🤞", "🧡", "💔", "🐧", "🪨",
    "☕", "🍕", "🍷", "🧉", "🎬", "🎵", "⚽", "✈️",
  ];
  const LIMITE_EDICION = 15 * 60 * 1000;

  const CSS = `
.pmsg[data-mid] .pbubble{position:relative}
.pmsg.con-reac{margin-bottom:15px}
.pmsg.con-reac .pmsg-time,.pmsg.con-reac .pmsg-av{position:relative}
.mc-reac{position:absolute;bottom:-17px;display:flex;align-items:center;gap:2px;height:24px;padding:0 7px;border:1px solid var(--border2);border-radius:12px;background:#fff;color:#000;font:600 .72rem/1 var(--font-body);white-space:nowrap;cursor:pointer;-webkit-tap-highlight-color:transparent;touch-action:manipulation}
.mc-reac::after{content:"";position:absolute;inset:-10px -8px}
.mc-reac i{font-style:normal;font-size:.9rem}
.mc-reac.mia{border-color:var(--orange);background:#fff1e8}
.pmsg.me .mc-reac{right:10px}.pmsg.them .mc-reac{left:10px}
.mc-btn{display:none;flex:0 0 28px;width:28px;height:28px;padding:0;place-items:center;align-self:center;border:0;border-radius:50%;background:transparent;color:var(--text-secondary);cursor:pointer;opacity:0}
.mc-btn svg,.mc-menu svg,.mc-editando svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.pmsg.me .mc-btn{order:-2}
.mc-editado{display:block}
.pmsg.me .pmsg-time{text-align:right}
@media (hover:hover){.mc-btn{display:grid}.pmsg:hover .mc-btn,.pmsg.mc-activo .mc-btn{opacity:1}.mc-btn:hover{background:rgba(0,0,0,.08);color:#000}}
.mc-btn:focus-visible{opacity:1}
.mc-btn:focus-visible,.mc-reac:focus-visible,.mc-menu button:focus-visible,.mc-editando button:focus-visible{outline:2px solid var(--orange);outline-offset:2px}
@media (hover:none){.pmsg[data-mid] .pbubble{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}.pmsg.mc-activo .pbubble{transform:scale(1.03);transition:transform .15s}}
.mc-menu{position:fixed;z-index:900;width:max-content;max-width:calc(100vw - 16px);padding:6px;border:1px solid var(--border);border-radius:20px;background:#fff;color:#000;box-shadow:0 8px 28px rgba(0,0,0,.18);animation:mc-ap .14s}
.mc-menu button{border:0;background:transparent;color:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent;touch-action:manipulation}
.mc-fila{display:flex;gap:2px}
.mc-emo{display:grid;place-items:center;width:42px;height:42px;padding:0;border-radius:50%;font-size:1.45rem;line-height:1}
.mc-emo.mia{background:#ffe0cc!important}
.mc-mas{color:var(--text-secondary)!important}
.mc-todas{display:grid;grid-template-columns:repeat(7,42px);gap:2px;max-height:min(240px,42vh);overflow-y:auto;overscroll-behavior:contain}
.mc-acc{display:flex;flex-direction:column;margin-top:6px;padding-top:6px;border-top:1px solid var(--border)}
.mc-acc button{display:flex;align-items:center;gap:12px;padding:11px 12px;border-radius:12px;font:600 .88rem var(--font-body);text-align:left}
@media (hover:hover){.mc-menu button:hover{background:#f1efed}}
.mc-editando{display:flex;align-items:center;gap:12px;padding:9px 12px 9px 16px;border-top:1px solid var(--border);background:var(--surf-1);flex-shrink:0}
.mc-editando[hidden]{display:none}
.mc-editando div{flex:1;min-width:0;padding-left:10px;border-left:3px solid var(--orange)}
.mc-editando b{display:block;font:700 .76rem var(--font-body);color:#000}
.mc-editando span{display:block;overflow:hidden;font-size:.8rem;color:var(--text-secondary);text-overflow:ellipsis;white-space:nowrap}
.mc-editando button{display:grid;place-items:center;width:40px;height:40px;border:0;border-radius:50%;background:transparent;color:var(--text-secondary);cursor:pointer}
@keyframes mc-ap{from{opacity:0;transform:scale(.94)}}
@media (max-width:360px){.mc-emo{width:37px;height:37px}.mc-todas{grid-template-columns:repeat(7,37px)}}
@media (prefers-reduced-motion:reduce){.mc-menu{animation:none}.pmsg.mc-activo .pbubble{transition:none!important}}`;
  const icono = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`;
  const CARITA = icono('<circle cx="12" cy="12" r="9"/><path d="M8.5 14.5a4.5 4.5 0 0 0 7 0M9 9.5h.01M15 9.5h.01"/>');
  const MAS = icono('<path d="M12 5v14M5 12h14"/>');
  const LAPIZ = icono('<path d="M4 20h4L19 9l-4-4L4 16zM13 7l4 4"/>');
  const COPIA = icono('<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4V4h11v1"/>');
  const CRUZ = icono('<path d="M18 6L6 18M6 6l12 12"/>');

  document.head.insertAdjacentHTML("beforeend", `<style>${CSS}</style>`);
  const $ = (id) => document.getElementById(id);

  // Los mensajes viejos no tienen id: se identifican por fecha y autor.
  function clave(msg) {
    if (msg?.id) return String(msg.id);
    const f = msg && _fechaMsg(msg);
    return f && msg.from ? `f${f.getTime()}_${msg.from}` : "";
  }

  const esReal = () => curPerson && curMode === "real" && people[curPerson];
  const buscar = (k) => people[curPerson]?.real?.msgs?.find((m) => clave(m) === k);
  const esEmoji = (e) => typeof e === "string" && e.length > 0 && e.length <= 16 && !/[\w<>&"']/.test(e);

  function editable(msg) {
    const f = _fechaMsg(msg);
    return !!f && msg.from === window._uid && !msg.photo && Date.now() - f.getTime() < LIMITE_EDICION;
  }

  /* ── En cada burbuja ── */
  function decorar(div, msg, p) {
    const k = clave(msg);
    if (!k) return;
    if (!p.cerrado) div.dataset.mid = k;
    if (menu?.dataset.mid === k) div.classList.add("mc-activo");
    if (msg.editado) div.querySelector(".pmsg-time").insertAdjacentHTML("afterbegin", `<span class="mc-editado">Editado</span>`);

    const b = document.createElement("button");
    b.type = "button";
    b.className = "mc-btn";
    b.setAttribute("aria-label", "Reaccionar y más opciones");
    b.innerHTML = CARITA;
    b.onclick = () => abrir(k);
    if (!p.cerrado) div.append(b);

    const suyas = Object.entries(p.real.reacciones?.[k] || {}).filter(([, e]) => esEmoji(e));
    if (!suyas.length) return;
    const mia = suyas.some(([u]) => u === window._uid);
    const r = document.createElement("button");
    r.type = "button";
    r.className = `mc-reac${mia ? " mia" : ""}`;
    r.innerHTML =
      [...new Set(suyas.map(([, e]) => e))].map((e) => `<i>${esc(e)}</i>`).join("") +
      (suyas.length > 1 ? `<span>${suyas.length}</span>` : "");
    r.title = suyas.map(([u, e]) => `${u === window._uid ? "Vos" : p.name} ${e}`).join(", ");
    r.setAttribute("aria-label", `Reacciones: ${r.title}`);
    r.onclick = () => abrir(k);
    div.querySelector(".pbubble").append(r);
    div.classList.add("con-reac");
  }

  /* ── Menú ── */
  let menu = null;
  const burbuja = (k) => document.querySelector(`#panelMsgsInner .pmsg[data-mid="${CSS_esc(k)}"]`);
  const CSS_esc = (k) => window.CSS.escape(k);

  function cerrar(conFoco) {
    if (!menu) return;
    const fila = burbuja(menu.dataset.mid);
    menu.remove();
    menu = null;
    fila?.classList.remove("mc-activo");
    if (conFoco) fila?.querySelector(".mc-btn")?.focus({ preventScroll: true });
  }

  function ubicar() {
    const r = burbuja(menu.dataset.mid)?.querySelector(".pbubble").getBoundingClientRect();
    if (!r) return;
    const { offsetWidth: w, offsetHeight: h } = menu;
    const techo = $("panelMessages").getBoundingClientRect().top + 4;
    const mio = r.right > innerWidth - r.left;
    const x = mio ? r.right - w : r.left;
    let y = r.top - h - 8;
    if (y < techo) y = r.bottom + (burbuja(menu.dataset.mid).classList.contains("con-reac") ? 22 : 8);
    menu.style.left = `${Math.max(8, Math.min(x, innerWidth - w - 8))}px`;
    menu.style.top = `${Math.max(8, Math.min(y, innerHeight - h - 8))}px`;
  }

  function abrir(k) {
    const ya = menu?.dataset.mid === k;
    cerrar();
    const msg = esReal() && buscar(k);
    if (!msg || ya || people[curPerson].cerrado) return;
    const mia = people[curPerson].real.reacciones?.[k]?.[window._uid];
    const emo = (e) =>
      `<button type="button" class="mc-emo${e === mia ? " mia" : ""}" data-e="${e}" aria-label="Reaccionar con ${e}" aria-pressed="${e === mia}">${e}</button>`;
    const fila = mia && esEmoji(mia) && !RAPIDAS.includes(mia) ? [...RAPIDAS.slice(0, 5), mia] : RAPIDAS;

    menu = document.createElement("div");
    menu.className = "mc-menu";
    menu.dataset.mid = k;
    menu.setAttribute("role", "dialog");
    menu.setAttribute("aria-label", "Opciones del mensaje");
    menu.innerHTML =
      `<div class="mc-fila">${fila.map(emo).join("")}<button type="button" class="mc-emo mc-mas" data-a="mas" aria-label="Más emojis">${MAS}</button></div>` +
      (msg.photo
        ? ""
        : `<div class="mc-acc">${editable(msg) ? `<button type="button" data-a="editar">${LAPIZ}Editar</button>` : ""}<button type="button" data-a="copiar">${COPIA}Copiar</button></div>`);
    menu.onclick = (ev) => {
      const b = ev.target.closest("button");
      if (!b) return;
      if (b.dataset.a === "mas") {
        menu.innerHTML = `<div class="mc-todas">${[...RAPIDAS, ...TODAS].map(emo).join("")}</div>`;
        ubicar();
        menu.querySelector("button").focus({ preventScroll: true });
        return;
      }
      cerrar(true);
      if (b.dataset.e) reaccionar(k, b.dataset.e);
      else if (b.dataset.a === "editar") editar(k);
      else if (b.dataset.a === "copiar")
        navigator.clipboard.writeText(msg.text).then(() => avisar("Mensaje copiado"), () => avisar("No se pudo copiar"));
    };
    document.body.append(menu);
    burbuja(k)?.classList.add("mc-activo");
    ubicar();
    menu.querySelector("button").focus({ preventScroll: true });
  }

  /* ── Reaccionar ── */
  async function reaccionar(k, emoji) {
    const persona = curPerson;
    const real = people[persona].real;
    const de = ((real.reacciones ||= {})[k] ||= {});
    const antes = de[window._uid];
    const nueva = antes === emoji ? null : emoji;
    const poner = (e) => {
      const r = ((people[persona].real.reacciones ||= {})[k] ||= {});
      if (e) r[window._uid] = e;
      else delete r[window._uid];
      if (curPerson === persona) renderMessages();
    };
    poner(nueva);
    const ultimo = real.msgs[real.msgs.length - 1];
    if (nueva && ultimo && clave(ultimo) === k) setTimeout(scrollBottom, 40);
    try {
      await window._db_reaccionar(persona, k, nueva);
    } catch (e) {
      console.error("reaccionar:", e);
      poner(antes);
      avisar("No se pudo guardar la reacción. Probá de nuevo.");
    }
  }

  /* ── Editar ── */
  let edicion = null;

  function editar(k) {
    const msg = buscar(k);
    if (!msg) return;
    if (!editable(msg)) return avisar("Los mensajes se pueden editar durante 15 minutos.");
    const input = $("panelInput");
    edicion = { k, persona: curPerson, borrador: edicion ? edicion.borrador : input.value };
    let barra = $("mcEditando");
    if (!barra) {
      document.querySelector("#chatPanel .panel-input-wrap").insertAdjacentHTML(
        "beforebegin",
        `<div class="mc-editando" id="mcEditando"><div><b>Editando mensaje</b><span></span></div><button type="button" aria-label="Cancelar la edición">${CRUZ}</button></div>`,
      );
      barra = $("mcEditando");
      barra.querySelector("button").onclick = cancelar;
    }
    barra.hidden = false;
    barra.querySelector("span").textContent = msg.text;
    $("panelPhotoBtn").style.display = "none";
    $("panelSendBtn").setAttribute("aria-label", "Guardar los cambios");
    input.value = msg.text;
    panelResize(input);
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
  }

  function cancelar() {
    if (!edicion) return;
    const input = $("panelInput");
    input.value = edicion.borrador;
    panelResize(input);
    edicion = null;
    $("mcEditando").hidden = true;
    $("panelPhotoBtn").style.display = curMode === "real" ? "flex" : "none";
    $("panelSendBtn").setAttribute("aria-label", "Enviar");
  }

  async function guardar() {
    const { k, persona } = edicion;
    const texto = $("panelInput").value.trim();
    if (!texto) return;
    const msg = buscar(k);
    cancelar();
    if (!msg || msg.text === texto) return;
    if (!editable(msg)) return avisar("Ya pasaron 15 minutos y no se puede editar.");
    const poner = (t, e) => {
      const m = people[persona].real.msgs.find((x) => clave(x) === k);
      if (!m) return;
      m.text = t;
      if (e) m.editado = true;
      else delete m.editado;
      if (curPerson === persona) renderMessages();
      refreshListItem(persona);
    };
    const antes = [msg.text, msg.editado];
    poner(texto, true);
    try {
      await window._db_editarMensaje(persona, k, texto);
    } catch (e) {
      console.error("editar mensaje:", e);
      poner(...antes);
      avisar("No se pudo editar el mensaje. Probá de nuevo.");
    }
  }

  /* ── Mantener apretado en el celular ── */
  let espera = null;
  let inicio = null;
  let tragarClick = false;
  const lista = $("panelMessages");
  const soltar = () => {
    clearTimeout(espera);
    espera = null;
  };
  lista.addEventListener("pointerdown", (e) => {
    tragarClick = false;
    const fila = e.pointerType !== "mouse" && e.target.closest(".pbubble")?.closest(".pmsg[data-mid]");
    if (!fila || e.target.closest(".mc-reac")) return;
    inicio = [e.clientX, e.clientY];
    soltar();
    espera = setTimeout(() => {
      tragarClick = true;
      navigator.vibrate?.(12);
      if (menu?.dataset.mid !== fila.dataset.mid) abrir(fila.dataset.mid);
    }, 420);
  });
  lista.addEventListener("pointermove", (e) => {
    if (espera && Math.hypot(e.clientX - inicio[0], e.clientY - inicio[1]) > 10) soltar();
  });
  for (const t of ["pointerup", "pointercancel", "pointerleave"]) lista.addEventListener(t, soltar);
  lista.addEventListener("contextmenu", (e) => {
    if ((espera || tragarClick) && e.target.closest(".pmsg[data-mid]")) e.preventDefault();
  });
  lista.addEventListener(
    "click",
    (e) => {
      if (!tragarClick) return;
      tragarClick = false;
      e.preventDefault();
      e.stopPropagation();
    },
    true,
  );

  document.addEventListener("pointerdown", (e) => {
    if (menu && !e.target.closest(".mc-menu,.mc-btn,.mc-reac")) cerrar();
  });
  lista.addEventListener("scroll", () => menu && ubicar(), { passive: true });
  addEventListener("resize", () => cerrar());
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (menu) cerrar(true);
    else if (edicion) cancelar();
  });

  window.MensajesChat = {
    clave,
    decorar,
    LIMITE_EDICION,
    editando: () => !!edicion,
    guardar,
    salir: () => {
      cerrar();
      cancelar();
    },
    alFinal: () => lista.scrollHeight - lista.scrollTop - lista.clientHeight < 60,
    refrescado: (alFinal) => {
      if (alFinal) scrollBottom();
      if (menu) esReal() && buscar(menu.dataset.mid) ? ubicar() : cerrar();
    },
  };
})();
