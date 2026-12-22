// Interfaz del MVP de VetVision AI (specs/004-mvp-web). HTML + JS simples, sin framework.
// Tres vistas en una sola pagina, con navegacion por hash: #nuevo, #estudio/CODIGO, #estudios.
"use strict";

const TIPOS_HALLAZGO_RESPALDO = [
  { id: "patron_alveolar", etiqueta: "Patrón alveolar" },
  { id: "patron_bronquial", etiqueta: "Patrón bronquial" },
  { id: "patron_vascular", etiqueta: "Patrón vascular" },
  { id: "patron_intersticial", etiqueta: "Patrón intersticial" },
  { id: "efusion_pleural", etiqueta: "Derrame pleural" },
  { id: "neumotorax", etiqueta: "Neumotórax" },
  { id: "cardiomegalia", etiqueta: "Cardiomegalia" },
  { id: "masa_nodulo", etiqueta: "Masa o nódulo" },
  { id: "sin_hallazgos", etiqueta: "Sin hallazgos" },
  { id: "otro", etiqueta: "Otro" },
];

const contenido = document.getElementById("contenido");
let tiposHallazgo = TIPOS_HALLAZGO_RESPALDO;

async function pedir(url, opciones) {
  const respuesta = await fetch(url, opciones);
  const cuerpo = await respuesta.json().catch(() => ({}));
  if (!respuesta.ok) {
    const error = new Error(cuerpo.mensaje || "Ocurrió un error inesperado.");
    error.codigo = cuerpo.codigo;
    error.cuerpo = cuerpo;
    throw error;
  }
  return cuerpo;
}

function escapar(texto) {
  const div = document.createElement("div");
  div.textContent = texto == null ? "" : String(texto);
  return div.innerHTML;
}

function marcarNav(vista) {
  document.querySelectorAll(".vv-nav a").forEach((enlace) => {
    if (enlace.dataset.vista === vista) enlace.setAttribute("aria-current", "page");
    else enlace.removeAttribute("aria-current");
  });
}

async function enrutar() {
  const hash = location.hash.slice(1) || "nuevo";
  try {
    if (hash === "nuevo") {
      marcarNav("nuevo");
      await vistaNuevo();
    } else if (hash === "estudios") {
      marcarNav("estudios");
      await vistaListado();
    } else if (hash.startsWith("estudio/")) {
      marcarNav("estudios");
      await vistaDetalle(hash.slice("estudio/".length));
    } else {
      location.hash = "#nuevo";
    }
  } catch (error) {
    contenido.innerHTML = `<div class="vv-panel"><p class="vv-error" role="alert">${escapar(error.message)}</p></div>`;
  }
}

// ---------------------------------------------------------------- vista: nuevo estudio

async function vistaNuevo() {
  try {
    const salud = await pedir("/api/salud");
    tiposHallazgo = salud.tipos_hallazgo || TIPOS_HALLAZGO_RESPALDO;
  } catch (_error) {
    // Si /api/salud falla, seguimos con el catálogo de respaldo: la carga igual puede intentarse.
  }

  contenido.innerHTML = `
    <section class="vv-panel">
      <h1>Nuevo estudio</h1>
      <p class="vv-subtitulo">Cargá una radiografía para que el modelo verifique si corresponde a tórax.</p>
    </section>
    <section class="vv-panel">
      <div class="vv-campo">
        <label for="vv-especie">Especie</label>
        <select id="vv-especie">
          <option value="canino" selected>Canino</option>
          <option value="felino">Felino</option>
        </select>
        <p id="vv-aviso-especie" class="vv-error" hidden>La especie felina queda fuera del alcance evaluado del modelo.</p>
      </div>
      <div class="vv-zona-carga" id="vv-zona-carga" tabindex="0" role="button"
           aria-describedby="vv-ayuda-carga">
        <p><strong>Arrastrá la radiografía acá</strong></p>
        <p class="vv-subtitulo">o hacé clic para elegir un archivo · JPG o PNG</p>
        <input type="file" id="vv-archivo" accept=".jpg,.jpeg,.png" class="vv-oculto"
               style="display:none" />
      </div>
      <p id="vv-ayuda-carga" class="vv-error" role="alert" aria-live="assertive"></p>
      <p id="vv-cargando" hidden>Procesando la radiografía…</p>
    </section>
    <section class="vv-panel vv-nota-alerta" id="vv-confirmacion-calidad" role="alertdialog" aria-live="assertive" hidden></section>
  `;

  const selectEspecie = document.getElementById("vv-especie");
  const avisoEspecie = document.getElementById("vv-aviso-especie");
  selectEspecie.addEventListener("change", () => {
    avisoEspecie.hidden = selectEspecie.value !== "felino";
  });

  const zona = document.getElementById("vv-zona-carga");
  const archivo = document.getElementById("vv-archivo");
  const ayuda = document.getElementById("vv-ayuda-carga");
  const cargando = document.getElementById("vv-cargando");

  const abrirSelector = () => archivo.click();
  zona.addEventListener("click", abrirSelector);
  zona.addEventListener("keydown", (evento) => {
    if (evento.key === "Enter" || evento.key === " ") {
      evento.preventDefault();
      abrirSelector();
    }
  });
  ["dragenter", "dragover"].forEach((tipo) =>
    zona.addEventListener(tipo, (evento) => {
      evento.preventDefault();
      zona.classList.add("vv-arrastrando");
    })
  );
  ["dragleave", "drop"].forEach((tipo) =>
    zona.addEventListener(tipo, () => zona.classList.remove("vv-arrastrando"))
  );
  zona.addEventListener("drop", (evento) => {
    evento.preventDefault();
    const archivos = evento.dataTransfer && evento.dataTransfer.files;
    if (archivos && archivos.length) cargarArchivo(archivos[0]);
  });
  archivo.addEventListener("change", () => {
    if (archivo.files.length) cargarArchivo(archivo.files[0]);
  });

  const confirmacion = document.getElementById("vv-confirmacion-calidad");

  async function cargarArchivo(file, confirmada = false) {
    ayuda.textContent = "";
    confirmacion.hidden = true;
    confirmacion.innerHTML = "";
    cargando.hidden = false;
    const datos = new FormData();
    datos.append("imagen", file);
    datos.append("especie", selectEspecie.value);
    if (confirmada) datos.append("confirmar_calidad", "true");
    try {
      const estudio = await pedir("/api/estudios", { method: "POST", body: datos });
      location.hash = `#estudio/${estudio.codigo}`;
    } catch (error) {
      if (error.codigo === "calidad_requiere_confirmacion" && error.cuerpo && error.cuerpo.calidad) {
        pedirConfirmacionCalidad(file, error.cuerpo.calidad);
      } else {
        ayuda.textContent = error.message;
      }
    } finally {
      cargando.hidden = true;
      archivo.value = "";
    }
  }

  // La imagen no es apta o es dudosa: no se corre ningún modelo hasta que el profesional decida (FR-016).
  function pedirConfirmacionCalidad(file, calidad) {
    const motivos = calidad.motivos.map((m) => `<li>${escapar(m.mensaje)}</li>`).join("");
    confirmacion.innerHTML = `
      <h2>${escapar(calidad.etiqueta)}</h2>
      <p>Esta imagen no parece apta para una buena interpretación:</p>
      <ul>${motivos}</ul>
      <p class="vv-hallazgo-meta">Es un control técnico automático (contraste, nitidez y exposición). Si seguís, el análisis se hace igual y queda registrado que lo confirmaste; los resultados pueden ser menos confiables.</p>
      <div class="vv-acciones">
        <button type="button" class="vv-secundario" id="vv-calidad-cancelar">Cargar otra imagen</button>
        <button type="button" id="vv-calidad-seguir">Analizar igual</button>
      </div>`;
    confirmacion.hidden = false;
    document.getElementById("vv-calidad-cancelar").addEventListener("click", () => {
      confirmacion.hidden = true;
      confirmacion.innerHTML = "";
    });
    document.getElementById("vv-calidad-seguir").addEventListener("click", () => cargarArchivo(file, true));
    document.getElementById("vv-calidad-seguir").focus();
  }
}

// ---------------------------------------------------------------- vista: detalle del estudio

function nivelClase(nivel) {
  return { alta: "vv-nivel-alta", media: "vv-nivel-media", baja: "vv-nivel-baja" }[nivel] || "";
}

// Mismos cortes que app/modelos_ia.py (UMBRAL_ALTA, UMBRAL_MEDIA): solo para dibujar la marca
// de los umbrales en la barra de confianza, el nivel en si ya viene calculado del servidor.
const VV_UMBRAL_ALTA = 0.9;
const VV_UMBRAL_MEDIA = 0.7;

function filaHallazgo(h) {
  const confianza = h.confianza != null ? `${Math.round(h.confianza * 100)} %` : "sin confianza (manual)";
  const nivel = h.nivel ? `<span class="vv-nivel ${nivelClase(h.nivel)}">${escapar(h.nivel)}</span>` : "";
  const deshabilitado = h.estado !== "pendiente" ? "disabled" : "";
  return `
    <article class="vv-hallazgo" data-estado="${escapar(h.estado)}" data-id="${h.id}">
      <div>
        <strong class="vv-hallazgo-texto">${escapar(h.tipo_etiqueta)}</strong> — ${confianza} ${nivel}
      </div>
      <p class="vv-hallazgo-meta">Estado: ${escapar(h.estado)}${h.origen === "manual" ? " (agregado a mano)" : ""}</p>
      ${h.comentario ? `<p class="vv-hallazgo-meta">Comentario: ${escapar(h.comentario)}</p>` : ""}
      <div class="vv-acciones-hallazgo">
        <button type="button" data-accion="validar" ${deshabilitado}>Validar</button>
        <button type="button" class="vv-secundario" data-accion="corregir" ${deshabilitado}>Corregir</button>
        <button type="button" class="vv-peligro" data-accion="descartar" ${deshabilitado}>Descartar</button>
      </div>
    </article>
  `;
}

// ---------------------------------------------------------------- comparativa de modelos (spec 010, FR-035)

function vvPct(valor, decimales = 1) {
  return valor == null ? "sin dato" : `${(valor * 100).toFixed(decimales).replace(".", ",")} %`;
}

function vvCifra(valor) {
  return valor == null ? "sin dato" : valor.toFixed(4).replace(".", ",");
}

// Barra de una probabilidad con la marca del umbral contra el que se decide.
function vvBarra(probabilidad, umbral, supera) {
  const ancho = Math.max(0, Math.min(100, (probabilidad || 0) * 100));
  return `
    <div class="vv-barra-confianza vv-barra-comparativa">
      <span style="width:${ancho}%; background:var(--vv-${supera ? "acento" : "texto-2"});"></span>
      <span class="vv-umbral vv-umbral-visible" style="left:${umbral * 100}%"></span>
    </div>`;
}

// "Eficacia medida": la cifra de la evaluacion registrada, sobre que se midio y si se puede comparar con la otra.
function vvReferencia(ref) {
  if (!ref) return "";
  const desvio = ref.desvio != null ? ` ± ${vvCifra(ref.desvio)}` : "";
  const n = ref.n != null ? `, n = ${ref.n}` : "";
  const comparable = ref.comparable
    ? `<span class="vv-nivel vv-nivel-alta">comparable entre los dos</span>`
    : `<span class="vv-nivel vv-nivel-media">no comparable entre los dos</span>`;
  return `
    <p class="vv-hallazgo-meta">
      Eficacia medida: <strong>${escapar(ref.metrica)} ${vvCifra(ref.valor)}${desvio}</strong>
      (${escapar(ref.sobre)}${n}). ${comparable}
    </p>
    ${ref.ademas ? `<p class="vv-hallazgo-meta">${escapar(ref.ademas)}</p>` : ""}`;
}

function vvBotonMapa(modelo, salida, titulo) {
  return `<button type="button" class="vv-secundario vv-boton-mapa" data-modelo="${escapar(modelo)}"
            data-salida="${escapar(salida)}" data-titulo="${escapar(titulo)}">Ver mapa</button>`;
}

function vvColumnaComparativa(r) {
  const ref = r.referencia || {};
  let region = `<p class="vv-hallazgo-meta">Sin modelo de región.</p>`;
  if (r.region) {
    region = `
      <div class="vv-comparativa-fila">
        <div><strong>${escapar(r.region.etiqueta)}</strong> · probabilidad de tórax ${vvPct(r.region.p_torax)}</div>
        ${vvBotonMapa(r.id, "region", "Región (tórax)")}
      </div>
      ${vvBarra(r.region.p_torax, r.region.umbral, r.region.etiqueta === "TORAX")}
      <p class="vv-hallazgo-meta">Decide tórax si supera ${vvPct(r.region.umbral, 0)}. Modelo: ${escapar(r.region.modelo)}.</p>`;
  }

  let triaje = "";
  if (r.triaje) {
    const noSano = r.triaje.etiqueta === "NO_SANO";
    triaje = `
      <h4>Triaje</h4>
      <div class="vv-comparativa-fila">
        <div><strong>${noSano ? "No sano" : "Sano"}</strong> · probabilidad de no sano ${vvPct(r.triaje.p_no_sano)}</div>
        ${vvBotonMapa(r.id, "triaje", "Triaje (no sano)")}
      </div>
      ${vvBarra(r.triaje.p_no_sano, r.triaje.umbral, noSano)}
      <p class="vv-hallazgo-meta">Decide no sano si supera ${vvPct(r.triaje.umbral, 0)}${r.triaje.calibrado ? "" : " (probabilidad sin calibrar)"}.</p>
      ${vvReferencia(ref.triaje)}`;
  }

  let hallazgos = "";
  if (r.hallazgos) {
    const filas = r.hallazgos.evaluados.map((h) => `
      <tr class="${h.propuesto ? "vv-fila-propuesta" : ""}">
        <td>${escapar(h.tipo_etiqueta || h.tipo)}</td>
        <td class="vv-num">${vvPct(h.probabilidad)}</td>
        <td>${h.propuesto ? "propuesto" : "no"}</td>
        <td class="vv-num">${h.auc != null ? vvCifra(h.auc) : "—"}</td>
        <td>${vvBotonMapa(r.id, h.clase, h.tipo_etiqueta || h.tipo)}</td>
      </tr>`).join("");
    hallazgos = `
      <h4>Hallazgos</h4>
      <div class="vv-tabla-contenedor">
        <table class="vv-tabla vv-tabla-comparativa">
          <thead><tr><th>Hallazgo</th><th>Probabilidad</th><th>¿Lo propone?</th><th>AUC medida</th><th>Mapa</th></tr></thead>
          <tbody>${filas}</tbody>
        </table>
      </div>
      <p class="vv-hallazgo-meta">Propone un hallazgo si su probabilidad supera ${vvPct(r.hallazgos.umbral, 0)}.</p>
      ${vvReferencia(ref.hallazgos)}`;
  }

  return `
    <article class="vv-comparativa-columna" data-modelo="${escapar(r.id)}">
      <h3>${escapar(r.etiqueta)}</h3>
      <p class="vv-hallazgo-meta">${escapar(ref.descripcion || "")}</p>
      <h4>Región</h4>
      ${region}
      ${vvReferencia(ref.region)}
      ${r.motivo_sin_hallazgos ? `<p class="vv-nota-alerta">${escapar(r.motivo_sin_hallazgos)}</p>` : ""}
      ${triaje}
      ${hallazgos}
      <p class="vv-hallazgo-meta">Tiempo de respuesta: ${r.tiempo_ms} ms. Fuente de las cifras: ${escapar(ref.fuente || "")}.</p>
    </article>`;
}

async function vvCargarComparativa(codigo, destino) {
  destino.innerHTML = `<p>Calculando la respuesta de los dos juegos de modelos…</p>`;
  let datos;
  try {
    datos = await pedir(`/api/estudios/${encodeURIComponent(codigo)}/comparativa`);
  } catch (error) {
    destino.innerHTML = `<p class="vv-error" role="alert">${escapar(error.message)}</p>`;
    return;
  }
  if (!datos.disponible) {
    destino.innerHTML = `<p class="vv-hallazgo-meta">${escapar(datos.motivo)}</p>`;
    return;
  }
  const acuerdo = datos.coinciden_en_region
    ? `<p class="vv-hallazgo-meta">Los dos coinciden en la región.</p>`
    : `<p class="vv-nota-alerta" role="alert">Los dos juegos no coinciden en la región de esta placa.</p>`;
  destino.innerHTML = `
    ${acuerdo}
    <div class="vv-comparativa">${datos.respuestas.map(vvColumnaComparativa).join("")}</div>
    <p class="vv-hallazgo-meta">
      Las probabilidades son de esta placa. La eficacia medida no: es el resultado de las evaluaciones registradas de cada
      modelo, y solo se puede comparar donde dice «comparable». En el mapa, las zonas cálidas son las que más empujaron esa
      salida; ayuda a interpretar la respuesta, no marca dónde está una lesión.
    </p>`;

  destino.addEventListener("click", (evento) => {
    const boton = evento.target.closest(".vv-boton-mapa");
    if (!boton) return;
    const yaActivo = boton.classList.contains("vv-activo");
    destino.querySelectorAll(".vv-boton-mapa").forEach((b) => b.classList.remove("vv-activo"));
    if (yaActivo) { vvVolverALaPlaca(); return; }
    boton.classList.add("vv-activo");
    // El mapa se dibuja sobre la placa en el visor principal (con zoom), no en la columna de la comparativa.
    vvMostrarMapaEnVisor(codigo, boton.dataset.modelo, boton.dataset.salida, boton.dataset.titulo);
    document.getElementById("vv-marco-imagen").scrollIntoView({ behavior: "smooth", block: "center" });
  });
}

// ---- Visor de la placa: zoom con rueda o botones, arrastre para mover, doble clic para volver ----
let vvVisor = null;

function vvIniciarVisor(marco, img) {
  const e = { escala: 1, x: 0, y: 0, arrastre: null };
  const MIN = 1, MAX = 8;
  const aplicar = () => {
    img.style.transform = `translate(${e.x}px, ${e.y}px) scale(${e.escala})`;
    marco.classList.toggle("vv-con-zoom", e.escala > 1);
    const etiqueta = document.getElementById("vv-zoom-valor");
    if (etiqueta) etiqueta.textContent = `${Math.round(e.escala * 100)} %`;
  };
  const limitar = () => {
    const r = marco.getBoundingClientRect();
    const minX = r.width - r.width * e.escala, minY = r.height - r.height * e.escala;
    e.x = Math.min(0, Math.max(minX, e.x));
    e.y = Math.min(0, Math.max(minY, e.y));
  };
  const zoomEn = (px, py, factor) => {
    const nueva = Math.min(MAX, Math.max(MIN, e.escala * factor));
    if (nueva === e.escala) return;
    const k = nueva / e.escala;
    e.x = px - (px - e.x) * k;
    e.y = py - (py - e.y) * k;
    e.escala = nueva;
    limitar();
    aplicar();
  };
  const centro = () => { const r = marco.getBoundingClientRect(); return [r.width / 2, r.height / 2]; };
  const reiniciar = () => { e.escala = 1; e.x = 0; e.y = 0; aplicar(); };

  marco.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    const r = marco.getBoundingClientRect();
    zoomEn(ev.clientX - r.left, ev.clientY - r.top, ev.deltaY < 0 ? 1.2 : 1 / 1.2);
  }, { passive: false });
  marco.addEventListener("pointerdown", (ev) => {
    if (e.escala <= 1) return;
    e.arrastre = { x: ev.clientX - e.x, y: ev.clientY - e.y };
    marco.setPointerCapture(ev.pointerId);
    marco.classList.add("vv-arrastrando");
  });
  marco.addEventListener("pointermove", (ev) => {
    if (!e.arrastre) return;
    e.x = ev.clientX - e.arrastre.x;
    e.y = ev.clientY - e.arrastre.y;
    limitar();
    aplicar();
  });
  const soltar = () => { e.arrastre = null; marco.classList.remove("vv-arrastrando"); };
  marco.addEventListener("pointerup", soltar);
  marco.addEventListener("pointercancel", soltar);
  marco.addEventListener("dblclick", reiniciar);
  document.getElementById("vv-zoom-mas").addEventListener("click", () => zoomEn(...centro(), 1.4));
  document.getElementById("vv-zoom-menos").addEventListener("click", () => zoomEn(...centro(), 1 / 1.4));
  document.getElementById("vv-zoom-reiniciar").addEventListener("click", reiniciar);
  aplicar();
  return { reiniciar };
}

function vvMostrarMapaEnVisor(codigo, modelo, salida, titulo) {
  const img = document.getElementById("vv-imagen");
  const aviso = document.getElementById("vv-aviso-mapa");
  if (!img || !aviso) return;
  img.dataset.original = img.dataset.original || img.getAttribute("src");
  img.classList.remove("vv-invertida", "vv-contraste");   // los filtros deformarian los colores del mapa
  document.getElementById("vv-invertir").classList.remove("vv-activo");
  document.getElementById("vv-contraste").classList.remove("vv-activo");
  img.alt = `Mapa de calor de ${titulo} sobre la radiografía`;
  img.onerror = () => { aviso.querySelector("span").textContent = `No hay mapa para ${titulo}.`; };
  const marcar = document.getElementById("vv-marcar-zona")?.getAttribute("aria-pressed") === "true" ? "&marcar=true" : "";
  img.src = `/api/estudios/${encodeURIComponent(codigo)}/mapa?modelo=${encodeURIComponent(modelo)}` +
            `&salida=${encodeURIComponent(salida)}${marcar}`;
  aviso.querySelector("span").textContent = marcar
    ? `Mapa de calor: ${titulo}. El recuadro encierra la zona donde la respuesta se apoyó más; es aproximado y no es la ubicación exacta de una lesión.`
    : `Mapa de calor: ${titulo}. Las zonas cálidas empujaron esa respuesta; no es la ubicación exacta de una lesión.`;
  aviso.hidden = false;
}

function vvVolverALaPlaca() {
  const img = document.getElementById("vv-imagen");
  const aviso = document.getElementById("vv-aviso-mapa");
  if (img && img.dataset.original) { img.onerror = null; img.src = img.dataset.original; img.alt = "Radiografía cargada del estudio"; }
  if (aviso) aviso.hidden = true;
  document.querySelectorAll(".vv-boton-mapa.vv-activo").forEach((b) => b.classList.remove("vv-activo"));
}

// Mapa de calor desde el visor, sin pasar por la comparativa: usa los modelos que la aplicacion tiene en uso.
async function vvIniciarMapaSuperior(codigo) {
  const selector = document.getElementById("vv-salida-mapa");
  const boton = document.getElementById("vv-ver-mapa");
  let salidas = [];
  try { salidas = await pedir("/api/mapas/salidas"); } catch (e) { salidas = []; }
  if (!salidas.length) {
    selector.innerHTML = `<option>No disponible</option>`;
    selector.disabled = true;
    boton.disabled = true;
    return;
  }
  selector.innerHTML = salidas.map((s) => `<option value="${escapar(s.salida)}">${escapar(s.titulo)}</option>`).join("");
  const mostrar = () => {
    const opcion = selector.options[selector.selectedIndex];
    document.querySelectorAll(".vv-boton-mapa.vv-activo").forEach((b) => b.classList.remove("vv-activo"));
    vvMostrarMapaEnVisor(codigo, "actual", selector.value, opcion.textContent);
  };
  boton.addEventListener("click", mostrar);
  selector.addEventListener("change", () => { if (!document.getElementById("vv-aviso-mapa").hidden) mostrar(); });
  const interruptor = document.getElementById("vv-marcar-zona");
  interruptor.addEventListener("click", () => {
    const activo = interruptor.getAttribute("aria-pressed") !== "true";
    interruptor.setAttribute("aria-pressed", String(activo));
    interruptor.classList.toggle("vv-activo", activo);
    if (!document.getElementById("vv-aviso-mapa").hidden) mostrar();
  });
}

async function vistaDetalle(codigo) {
  const estudio = await pedir(`/api/estudios/${encodeURIComponent(codigo)}`);
  const opcionesTipo = tiposHallazgo
    .map((t) => `<option value="${escapar(t.id)}">${escapar(t.etiqueta)}</option>`)
    .join("");

  const region = estudio.region;
  const regionAviso = region && !region.es_torax
    ? `<p class="vv-nota-alerta" role="alert">La imagen no parece ser de tórax: revisá igual, el modelo puede equivocarse.</p>` : "";
  const fecha = estudio.fecha_carga ? estudio.fecha_carga.slice(0, 19).replace("T", " ") : "";

  let bloqueRegion = "";
  if (region) {
    const pct = Math.round(region.confianza * 100);
    bloqueRegion = `
      <section class="vv-panel">
        <div class="vv-region">
          <div>
            <p class="vv-subtitulo">¿Es una radiografía de tórax?</p>
            <p class="vv-region-valor">${escapar(region.etiqueta)}</p>
          </div>
          <span class="vv-nivel ${nivelClase(region.nivel)}">Confianza ${escapar(region.nivel)} · ${pct} %</span>
        </div>
        <div class="vv-barra-confianza">
          <span style="width:${pct}%; background:var(--vv-${region.nivel === "baja" ? "alerta" : region.nivel === "media" ? "advertencia" : "acento"});"></span>
          <span class="vv-umbral" style="left:${VV_UMBRAL_MEDIA * 100}%"></span>
          <span class="vv-umbral" style="left:${VV_UMBRAL_ALTA * 100}%"></span>
        </div>
        <div class="vv-escala-confianza">
          <span>baja &lt; ${VV_UMBRAL_MEDIA * 100}%</span><span>media</span><span>alta ≥ ${VV_UMBRAL_ALTA * 100}%</span>
        </div>
        ${regionAviso}
        <p class="vv-hallazgo-meta">El modelo solo indica si la imagen corresponde a tórax. No detecta, sugiere ni descarta patologías.</p>
      </section>`;
  }

  // Calidad técnica de la placa: se muestra ANTES de preguntar si es de tórax (spec 004, FR-016). Es consultiva.
  let bloqueCalidad = "";
  const calidad = estudio.calidad;
  if (calidad) {
    const claseCalidad = { apta: "vv-nivel-alta", dudosa: "vv-nivel-media", no_apta: "vv-nivel-baja" }[calidad.nivel] || "vv-nivel-media";
    const motivos = calidad.motivos.map((m) => `<p class="vv-nota-alerta" role="alert">${escapar(m.mensaje)}</p>`).join("");
    bloqueCalidad = `
      <section class="vv-panel" id="vv-calidad">
        <div class="vv-region">
          <div>
            <p class="vv-subtitulo">¿La imagen sirve para interpretarla bien?</p>
            <p class="vv-region-valor">${escapar(calidad.etiqueta)}</p>
          </div>
          <span class="vv-nivel ${claseCalidad}">${escapar(calidad.etiqueta)}</span>
        </div>
        ${motivos}
        ${calidad.confirmada ? `<p class="vv-hallazgo-meta"><strong>Analizada igual: el profesional confirmó seguir pese a esta advertencia.</strong></p>` : ""}
        <p class="vv-hallazgo-meta">Control técnico automático (contraste, nitidez y exposición). No juzga el posicionamiento ni si la lesión se ve: eso lo decide quien lee la placa.</p>
      </section>`;
  }

  contenido.innerHTML = `
    <section class="vv-panel">
      <button type="button" class="vv-secundario" id="vv-volver" style="margin-bottom:10px">← Estudios</button>
      <h1>Estudio ${escapar(estudio.codigo)}</h1>
      <p class="vv-subtitulo">Especie: ${escapar(estudio.especie)} · Estado: ${escapar(estudio.estado)}${fecha ? ` · ${escapar(fecha)}` : ""}</p>
      ${estudio.avisos.filter((a) => !a.codigo.startsWith("calidad_")).map((a) => `<p class="vv-nota-alerta" role="alert">${escapar(a.mensaje)}</p>`).join("")}
    </section>
    <div class="vv-estudio-detalle">
      <div class="vv-columna-imagen">
        <div class="vv-marco-imagen" id="vv-marco-imagen">
          <img class="vv-imagen-radiografia" id="vv-imagen" src="/api/estudios/${encodeURIComponent(estudio.codigo)}/imagen"
               alt="Radiografía cargada del estudio ${escapar(estudio.codigo)}" />
        </div>
        <div class="vv-herramientas-imagen">
          <button type="button" class="vv-secundario" id="vv-invertir">Invertir</button>
          <button type="button" class="vv-secundario" id="vv-contraste">Realzar contraste</button>
          <button type="button" class="vv-secundario" id="vv-zoom-menos" aria-label="Alejar">−</button>
          <span class="vv-zoom-valor" id="vv-zoom-valor">100 %</span>
          <button type="button" class="vv-secundario" id="vv-zoom-mas" aria-label="Acercar">+</button>
          <button type="button" class="vv-secundario" id="vv-zoom-reiniciar">Restablecer</button>
        </div>
        <div class="vv-herramientas-imagen vv-herramientas-mapa">
          <label for="vv-salida-mapa">Mapa de calor</label>
          <select id="vv-salida-mapa"><option>Cargando…</option></select>
          <button type="button" class="vv-secundario" id="vv-ver-mapa">Ver mapa</button>
          <button type="button" class="vv-secundario vv-interruptor" id="vv-marcar-zona" aria-pressed="false">
            <span class="vv-interruptor-caja" aria-hidden="true"></span>Marcar la zona
          </button>
        </div>
        <p class="vv-hallazgo-meta">Rueda del mouse o +/− para acercar; arrastrá para mover; doble clic para restablecer.</p>
        <p class="vv-nota-alerta vv-aviso-mapa" id="vv-aviso-mapa" hidden>
          <span></span> <button type="button" class="vv-secundario" id="vv-volver-placa">Ver la placa original</button>
        </p>
        ${bloqueCalidad}
        ${bloqueRegion}
      </div>
      <div class="vv-hallazgos">
        <div class="vv-panel">
          <h2>Hallazgos</h2>
          <div id="vv-lista-hallazgos">
            ${estudio.hallazgos.length ? estudio.hallazgos.map(filaHallazgo).join("") : "<p>Sin hallazgos todavía.</p>"}
          </div>
        </div>
        <form id="vv-form-manual" class="vv-panel">
          <h3>Agregar hallazgo</h3>
          <div class="vv-campo">
            <label for="vv-tipo-manual">Tipo</label>
            <select id="vv-tipo-manual">${opcionesTipo}</select>
          </div>
          <div class="vv-campo">
            <label for="vv-comentario-manual">Comentario (opcional)</label>
            <textarea id="vv-comentario-manual" rows="2"></textarea>
          </div>
          <button type="submit">Agregar hallazgo</button>
        </form>
        <button type="button" id="vv-cerrar" ${estudio.puede_cerrarse ? "" : "disabled"} style="width:100%">
          Cerrar informe
        </button>
        <p id="vv-motivo-cierre" class="vv-error" role="alert"></p>
      </div>
    </div>
    <section class="vv-panel">
      <h2>Comparativa de modelos</h2>
      <p class="vv-subtitulo">La misma placa, respondida por el modelo nuevo y por los modelos anteriores. No cambia el borrador de este estudio.</p>
      <div id="vv-comparativa">
        <button type="button" class="vv-secundario" id="vv-comparar">Comparar los dos modelos</button>
      </div>
    </section>
  `;

  document.getElementById("vv-comparar").addEventListener("click", () => {
    const destino = document.getElementById("vv-comparativa");
    const limpio = destino.cloneNode(false);   // sin los escuchas de una comparativa anterior
    destino.replaceWith(limpio);
    vvCargarComparativa(codigo, limpio);
  });

  document.getElementById("vv-volver").addEventListener("click", () => { location.hash = "#estudios"; });
  const imagen = document.getElementById("vv-imagen");
  vvVisor = vvIniciarVisor(document.getElementById("vv-marco-imagen"), imagen);
  document.getElementById("vv-volver-placa").addEventListener("click", vvVolverALaPlaca);
  vvIniciarMapaSuperior(codigo);
  document.getElementById("vv-invertir").addEventListener("click", (e) => {
    imagen.classList.toggle("vv-invertida");
    e.target.classList.toggle("vv-activo");
  });
  document.getElementById("vv-contraste").addEventListener("click", (e) => {
    imagen.classList.toggle("vv-contraste");
    e.target.classList.toggle("vv-activo");
  });

  document.getElementById("vv-lista-hallazgos").addEventListener("click", async (evento) => {
    const boton = evento.target.closest("button[data-accion]");
    if (!boton) return;
    const articulo = boton.closest(".vv-hallazgo");
    const idHallazgo = articulo.dataset.id;
    const accion = boton.dataset.accion;
    let tipo, comentario;
    if (accion === "corregir") {
      tipo = prompt("Nuevo tipo de hallazgo (dejar vacío para no cambiarlo):") || null;
      comentario = prompt("Comentario:") || null;
      if (!tipo && !comentario) return;
    }
    try {
      await pedir(`/api/estudios/${encodeURIComponent(codigo)}/hallazgos/${idHallazgo}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ accion, tipo, comentario }),
      });
      vistaDetalle(codigo);
    } catch (error) {
      alert(error.message);
    }
  });

  document.getElementById("vv-form-manual").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const tipo = document.getElementById("vv-tipo-manual").value;
    const comentario = document.getElementById("vv-comentario-manual").value;
    try {
      await pedir(`/api/estudios/${encodeURIComponent(codigo)}/hallazgos`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tipo, comentario }),
      });
      vistaDetalle(codigo);
    } catch (error) {
      alert(error.message);
    }
  });

  document.getElementById("vv-cerrar").addEventListener("click", async () => {
    try {
      await pedir(`/api/estudios/${encodeURIComponent(codigo)}/cerrar`, { method: "POST" });
      vistaDetalle(codigo);
    } catch (error) {
      document.getElementById("vv-motivo-cierre").textContent = error.message;
    }
  });
}

// ---------------------------------------------------------------- vista: listado

let vvListadoEstado = { q: "", especie: "todas", region: "todas", estado: "" };

async function vistaListado() {
  const listado = await pedir("/api/estudios");
  const f = vvListadoEstado;
  const qq = f.q.trim().toLowerCase();
  const filtrados = listado.estudios.filter((e) =>
    (f.especie === "todas" || e.especie === f.especie) &&
    (f.region === "todas" || (e.region.etiqueta || "").toLowerCase() === f.region) &&
    (f.estado === "" || e.estado === f.estado) &&
    (!qq || e.codigo.toLowerCase().includes(qq)));

  const filas = filtrados
    .map(
      (e) => `
      <tr data-codigo="${escapar(e.codigo)}" style="cursor:pointer">
        <td><a href="#estudio/${escapar(e.codigo)}">${escapar(e.codigo)}</a></td>
        <td>${escapar(e.fecha_carga ? e.fecha_carga.slice(0, 19).replace("T", " ") : "")}</td>
        <td>${escapar(e.especie)}</td>
        <td>${escapar(e.region.etiqueta || "—")}</td>
        <td>${e.cantidad_hallazgos} (${e.pendientes} pendientes)</td>
        <td><span class="vv-estado-punto vv-estado-${escapar(e.estado)}">${escapar(e.estado)}</span></td>
      </tr>`
    )
    .join("");

  contenido.innerHTML = `
    <section class="vv-panel">
      <h1>Estudios</h1>
      <p class="vv-subtitulo">${filtrados.length} de ${listado.estudios.length} estudios</p>
    </section>
    <div class="vv-filtros" role="group" aria-label="Filtrar estudios">
      <input type="text" class="vv-buscar" id="vv-buscar" placeholder="Buscar por N.º de estudio" value="${escapar(f.q)}" />
      <select id="vv-filtro-especie">
        <option value="todas">Especie: todas</option>
        <option value="canino">Canino</option>
        <option value="felino">Felino</option>
      </select>
      <select id="vv-filtro-region">
        <option value="todas">Región: todas</option>
        <option value="torax">Tórax</option>
        <option value="no_torax">No tórax</option>
      </select>
      <div class="vv-grupo-filtro" role="group" aria-label="Filtrar por estado">
        <button type="button" data-estado="" class="${f.estado === "" ? "vv-activo" : ""}">Todos</button>
        <button type="button" data-estado="borrador" class="${f.estado === "borrador" ? "vv-activo" : ""}">Borrador</button>
        <button type="button" data-estado="validado" class="${f.estado === "validado" ? "vv-activo" : ""}">Validado</button>
      </div>
    </div>
    <div class="vv-tabla-contenedor">
      <table class="vv-tabla">
        <thead>
          <tr><th>Código</th><th>Fecha</th><th>Especie</th><th>Región detectada</th><th>Hallazgos</th><th>Estado</th></tr>
        </thead>
        <tbody>${filas || '<tr><td colspan="6">Ningún estudio coincide con los filtros.</td></tr>'}</tbody>
      </table>
    </div>
  `;

  document.getElementById("vv-filtro-especie").value = f.especie;
  document.getElementById("vv-filtro-region").value = f.region;

  document.getElementById("vv-buscar").addEventListener("input", (e) => {
    vvListadoEstado = { ...f, q: e.target.value };
    vistaListado();
  });
  document.getElementById("vv-filtro-especie").addEventListener("change", (e) => {
    vvListadoEstado = { ...f, especie: e.target.value };
    vistaListado();
  });
  document.getElementById("vv-filtro-region").addEventListener("change", (e) => {
    vvListadoEstado = { ...f, region: e.target.value };
    vistaListado();
  });
  contenido.querySelectorAll("[data-estado]").forEach((boton) => {
    boton.addEventListener("click", () => {
      vvListadoEstado = { ...f, estado: boton.dataset.estado };
      vistaListado();
    });
  });
  contenido.querySelectorAll("tr[data-codigo]").forEach((fila) => {
    fila.addEventListener("click", (e) => {
      if (e.target.closest("a")) return;
      location.hash = `#estudio/${encodeURIComponent(fila.dataset.codigo)}`;
    });
  });
}

window.addEventListener("hashchange", enrutar);
enrutar();
