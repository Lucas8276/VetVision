/* Fondo interactivo de VetVision AI.
   Una red de "puntos clave" (como los nodos verdes del logo) que flotan, se unen entre sí y reaccionan
   al cursor, con los anillos del logo de marca de agua y una línea de escaneo radiográfico que
   cruza la pantalla. Es decorativo (aria-hidden, sin eventos de puntero) y deliberadamente tenue:
   el contenido clínico manda. Respeta `prefers-reduced-motion` (queda un cuadro fijo) y se
   pausa si la pestaña no está visible. No depende de ninguna librería. */
(function () {
  "use strict";

  const lienzo = document.getElementById("vv-fondo");
  if (!lienzo || !lienzo.getContext) return;
  const ctx = lienzo.getContext("2d");

  const CIAN = "0, 240, 255";
  const VERDE = "52, 211, 153";
  const sinMovimiento = window.matchMedia("(prefers-reduced-motion: reduce)");

  let ancho = 0, alto = 0, dpr = 1;
  let nodos = [];
  const cursor = { x: -9999, y: -9999, activo: false, sx: 0, sy: 0 };
  let ultimoCuadro = 0;
  let escaneo = 0; // 0..1 posición vertical de la línea de escaneo
  let animando = false;

  function ajustar() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    ancho = window.innerWidth;
    alto = window.innerHeight;
    lienzo.width = Math.round(ancho * dpr);
    lienzo.height = Math.round(alto * dpr);
    lienzo.style.width = ancho + "px";
    lienzo.style.height = alto + "px";
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Densidad acotada: pocas decenas de nodos aunque la pantalla sea grande.
    const cantidad = Math.max(28, Math.min(90, Math.round((ancho * alto) / 18000)));
    nodos = Array.from({ length: cantidad }, () => ({
      x: Math.random() * ancho,
      y: Math.random() * alto,
      vx: (Math.random() - 0.5) * 0.28,
      vy: (Math.random() - 0.5) * 0.28,
      r: 1.5 + Math.random() * 1.8,
      verde: Math.random() < 0.28,
    }));
    if (!animando) dibujar(0);
  }

  function anillos() {
    // Los anillos del logo, enormes y casi invisibles, con un leve paralaje respecto del cursor.
    const px = cursor.activo ? (cursor.sx / ancho - 0.5) * -24 : 0;
    const py = cursor.activo ? (cursor.sy / alto - 0.5) * -24 : 0;
    const cx = ancho * 0.78 + px;
    const cy = alto * 0.34 + py;
    const base = Math.max(ancho, alto) * 0.42;

    ctx.save();
    ctx.lineWidth = 1.2;
    ctx.setLineDash([8, 7]);
    ctx.strokeStyle = `rgba(${CIAN}, 0.06)`;
    ctx.beginPath(); ctx.arc(cx, cy, base, 0, Math.PI * 2); ctx.stroke();
    ctx.setLineDash([]);
    ctx.strokeStyle = `rgba(56, 189, 248, 0.05)`;
    ctx.beginPath(); ctx.arc(cx, cy, base * 0.83, 0, Math.PI * 2); ctx.stroke();

    // Marcas de calibración (la "mira" del logo) en los cuatro puntos cardinales.
    ctx.strokeStyle = `rgba(${CIAN}, 0.09)`;
    ctx.lineWidth = 2;
    ctx.lineCap = "round";
    const marca = base * 0.07;
    [[0, -1], [0, 1], [-1, 0], [1, 0]].forEach(([dx, dy]) => {
      ctx.beginPath();
      ctx.moveTo(cx + dx * (base - marca), cy + dy * (base - marca));
      ctx.lineTo(cx + dx * (base + marca * 0.4), cy + dy * (base + marca * 0.4));
      ctx.stroke();
    });
    ctx.restore();
  }

  function dibujar(dt) {
    ctx.clearRect(0, 0, ancho, alto);

    // El cursor se suaviza para que el halo y el paralaje no den tirones.
    if (cursor.activo) {
      cursor.sx += (cursor.x - cursor.sx) * 0.12;
      cursor.sy += (cursor.y - cursor.sy) * 0.12;
    }

    anillos();

    // Línea de escaneo: una banda cian muy suave que baja y reaparece arriba.
    const yEscaneo = escaneo * (alto + 160) - 80;
    const banda = ctx.createLinearGradient(0, yEscaneo - 80, 0, yEscaneo + 80);
    banda.addColorStop(0, `rgba(${CIAN}, 0)`);
    banda.addColorStop(0.5, `rgba(${CIAN}, 0.045)`);
    banda.addColorStop(1, `rgba(${CIAN}, 0)`);
    ctx.fillStyle = banda;
    ctx.fillRect(0, yEscaneo - 80, ancho, 160);
    ctx.fillStyle = `rgba(${CIAN}, 0.10)`;
    ctx.fillRect(0, yEscaneo, ancho, 1);

    // Movimiento de los nodos (el cursor los empuja suavemente).
    const radioCursor = 150;
    for (const n of nodos) {
      if (dt) {
        n.x += n.vx * dt * 0.06;
        n.y += n.vy * dt * 0.06;
        if (cursor.activo) {
          const dx = n.x - cursor.sx, dy = n.y - cursor.sy;
          const d2 = dx * dx + dy * dy;
          if (d2 < radioCursor * radioCursor && d2 > 1) {
            const d = Math.sqrt(d2);
            const fuerza = (1 - d / radioCursor) * 0.9;
            n.x += (dx / d) * fuerza;
            n.y += (dy / d) * fuerza;
          }
        }
        if (n.x < -20) n.x = ancho + 20; else if (n.x > ancho + 20) n.x = -20;
        if (n.y < -20) n.y = alto + 20; else if (n.y > alto + 20) n.y = -20;
      }
    }

    // Enlaces entre nodos cercanos; más marcados cerca del cursor.
    const alcance = 140;
    ctx.lineWidth = 1;
    for (let i = 0; i < nodos.length; i++) {
      const a = nodos[i];
      for (let j = i + 1; j < nodos.length; j++) {
        const b = nodos[j];
        const dx = a.x - b.x, dy = a.y - b.y;
        const d2 = dx * dx + dy * dy;
        if (d2 > alcance * alcance) continue;
        let alfa = (1 - Math.sqrt(d2) / alcance) * 0.24;
        if (cursor.activo) {
          const mx = (a.x + b.x) / 2 - cursor.sx, my = (a.y + b.y) / 2 - cursor.sy;
          const dc = Math.sqrt(mx * mx + my * my);
          if (dc < 220) alfa += (1 - dc / 220) * 0.4;
        }
        ctx.strokeStyle = `rgba(${CIAN}, ${alfa.toFixed(3)})`;
        ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
      }
    }

    // Nodos.
    for (const n of nodos) {
      let brillo = 0.5;
      if (cursor.activo) {
        const dx = n.x - cursor.sx, dy = n.y - cursor.sy;
        const dc = Math.sqrt(dx * dx + dy * dy);
        if (dc < 200) brillo += (1 - dc / 200) * 0.55;
      }
      ctx.fillStyle = `rgba(${n.verde ? VERDE : CIAN}, ${Math.min(brillo, 0.95).toFixed(3)})`;
      ctx.beginPath(); ctx.arc(n.x, n.y, n.r, 0, Math.PI * 2); ctx.fill();
    }

    // Halo del cursor: el "lente" del logo siguiendo al puntero.
    if (cursor.activo) {
      const halo = ctx.createRadialGradient(cursor.sx, cursor.sy, 0, cursor.sx, cursor.sy, 190);
      halo.addColorStop(0, `rgba(${CIAN}, 0.15)`);
      halo.addColorStop(1, `rgba(${CIAN}, 0)`);
      ctx.fillStyle = halo;
      ctx.beginPath(); ctx.arc(cursor.sx, cursor.sy, 190, 0, Math.PI * 2); ctx.fill();
    }
  }

  function cuadro(t) {
    if (!animando) return;
    const dt = Math.min(t - ultimoCuadro, 50); // evita saltos al volver de otra pestaña
    ultimoCuadro = t;
    escaneo = (escaneo + dt / 14000) % 1;
    dibujar(dt);
    requestAnimationFrame(cuadro);
  }

  function arrancar() {
    if (animando || sinMovimiento.matches || document.hidden) return;
    animando = true;
    ultimoCuadro = performance.now();
    requestAnimationFrame(cuadro);
  }

  function detener() {
    animando = false;
  }

  window.addEventListener("resize", ajustar, { passive: true });
  window.addEventListener("pointermove", (e) => {
    if (!cursor.activo) { cursor.sx = e.clientX; cursor.sy = e.clientY; }
    cursor.x = e.clientX; cursor.y = e.clientY; cursor.activo = true;
  }, { passive: true });
  document.addEventListener("pointerleave", () => { cursor.activo = false; });
  document.addEventListener("visibilitychange", () => (document.hidden ? detener() : arrancar()));
  sinMovimiento.addEventListener("change", () => {
    if (sinMovimiento.matches) { detener(); dibujar(0); } else arrancar();
  });

  ajustar();
  arrancar();
})();
