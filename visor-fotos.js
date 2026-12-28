// Fotos en grande: VisorFotos.abrir(fotos, cual). Se pasa con las flechas de
// la pantalla o del teclado, y deslizando en el celular.
(function () {
  const CSS = `
.vf{position:fixed;inset:0;z-index:100001;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.94);touch-action:pan-y pinch-zoom;animation:vf-ap .18s}
.vf:focus{outline:0}
.vf img{max-width:calc(100vw - 176px);max-height:calc(100dvh - 120px);object-fit:contain;border-radius:14px;user-select:none;-webkit-user-drag:none}
.vf button{position:absolute;display:grid;place-items:center;width:52px;height:52px;padding:0;border:0;border-radius:50%;background:rgba(255,255,255,.16);color:#fff;cursor:pointer;-webkit-tap-highlight-color:transparent}
@media (hover:hover){.vf button:hover{background:#ff751f;color:#000}}
.vf button:focus-visible{outline:3px solid #ff751f;outline-offset:3px}
.vf svg{width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:2.5;stroke-linecap:round;stroke-linejoin:round}
.vf-a{left:22px}.vf-s{right:22px}
.vf .vf-x{top:18px;right:22px;width:44px;height:44px}
.vf p{position:absolute;bottom:20px;left:0;right:0;margin:0;text-align:center;color:#fff;font:600 .9rem "Open Sans",sans-serif;pointer-events:none}
@keyframes vf-ap{from{opacity:0}}
@media (max-width:700px){
.vf img{max-width:100vw;max-height:calc(100dvh - 190px);border-radius:0}
.vf-a,.vf-s{bottom:22px}.vf-a{left:20px}.vf-s{right:20px}
.vf p{bottom:37px}
.vf .vf-x{top:14px;right:14px}
}
@media (prefers-reduced-motion:reduce){.vf{animation:none}}`;
  const icono = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;

  let caja, fotos, cual, volverA, desde;

  // La dirección la carga otra persona: lo que no parezca una foto se descarta.
  const segura = (url) =>
    typeof url === "string" && /^(https:\/\/|data:image\/|\.\/)[^"'()<>\\\s]+$/.test(url) ? url : "";

  function pintar() {
    caja.querySelector("img").src = fotos[cual];
    caja.querySelector("img").alt = `Foto ${cual + 1} de ${fotos.length}`;
    caja.querySelector("p").textContent = fotos.length > 1 ? `${cual + 1} de ${fotos.length}` : "";
  }

  function mover(paso) {
    if (fotos.length < 2) return;
    cual = (cual + paso + fotos.length) % fotos.length;
    pintar();
  }

  function cerrar() {
    if (!caja) return;
    caja.remove();
    caja = null;
    removeEventListener("keydown", teclas, true);
    volverA?.focus?.({ preventScroll: true });
  }

  function teclas(e) {
    if (e.key === "Escape") cerrar();
    else if (e.key === "ArrowLeft") mover(-1);
    else if (e.key === "ArrowRight") mover(1);
    else if (e.key === "Tab") {
      const b = [...caja.querySelectorAll("button")];
      const i = b.indexOf(document.activeElement);
      b[(i + (e.shiftKey ? -1 : 1) + 2 * b.length) % b.length].focus();
    } else return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }

  function abrir(lista, inicial = 0) {
    const elegida = segura(lista?.[inicial]);
    fotos = (lista || []).map(segura).filter(Boolean);
    if (!fotos.length) return;
    cual = Math.max(0, fotos.indexOf(elegida));
    cerrar();
    if (!document.getElementById("vfCss"))
      document.head.append(Object.assign(document.createElement("style"), { id: "vfCss", textContent: CSS }));
    volverA = document.activeElement;
    caja = document.createElement("div");
    caja.className = "vf";
    caja.tabIndex = -1;
    caja.setAttribute("role", "dialog");
    caja.setAttribute("aria-modal", "true");
    caja.setAttribute("aria-label", "Fotos en grande");
    caja.innerHTML =
      `<img><p aria-live="polite"></p>` +
      (fotos.length > 1
        ? `<button type="button" class="vf-a" aria-label="Foto anterior">${icono("M15 5l-7 7 7 7")}</button><button type="button" class="vf-s" aria-label="Foto siguiente">${icono("M9 5l7 7-7 7")}</button>`
        : "") +
      `<button type="button" class="vf-x" aria-label="Cerrar">${icono("M6 6l12 12M18 6L6 18")}</button>`;
    caja.onclick = (e) => {
      e.stopPropagation();
      if (e.target.closest(".vf-a")) mover(-1);
      else if (e.target.closest(".vf-s")) mover(1);
      else if (e.target === caja || e.target.closest(".vf-x")) cerrar();
    };
    caja.addEventListener("touchstart", (e) => (desde = e.touches.length === 1 ? e.touches[0] : null), { passive: true });
    caja.addEventListener("touchend", (e) => {
      if (!desde || e.touches.length) return;
      const x = e.changedTouches[0].clientX - desde.clientX;
      const y = e.changedTouches[0].clientY - desde.clientY;
      desde = null;
      if (Math.abs(x) > 45 && Math.abs(x) > Math.abs(y) * 1.5 && !(window.visualViewport?.scale > 1.05)) mover(x < 0 ? 1 : -1);
    });
    document.body.append(caja);
    addEventListener("keydown", teclas, true);
    pintar();
    caja.focus({ preventScroll: true });
  }

  // La foto de perfil va primera si no está ya entre las otras.
  const conPerfil = (perfil, otras) => {
    const l = (otras || []).filter(Boolean);
    return perfil && !l.includes(perfil) ? [perfil, ...l] : l;
  };

  window.VisorFotos = { abrir, segura, conPerfil };
})();
