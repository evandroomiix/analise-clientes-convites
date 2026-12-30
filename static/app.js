/* Análise de Clientes e Convites — Lojas Nordestina (v2.0 Web UI) */
let locs = { cidades: [], totais: {}, bairros: [] };
let defaultRules = {};
let pollTimer = null;

document.addEventListener("DOMContentLoaded", () => {
  if (window.lucide) lucide.createIcons();
  initThemeToggle();
  initTabs();
  carregarInit();
  setModoAdminConv(false);

  document.getElementById("selFilial").addEventListener("change", carregarLocalidades);
  document.getElementById("btnIniciar").addEventListener("click", iniciarAnalise);
  document.getElementById("btnParar").addEventListener("click", pararAnalise);
  document.getElementById("btnResetRegras").addEventListener("click", () => preencherRegras(defaultRules));
  document.getElementById("btnExcel").addEventListener("click", () => exportar("excel"));
  document.getElementById("btnPdf").addEventListener("click", () => exportar("pdf"));
  document.getElementById("btnPasta").addEventListener("click", () => fetch("/api/abrir_pasta", { method: "POST" }));

  document.getElementById("btnDesbloquearConv").addEventListener("click", desbloquearAdminConv);
  document.getElementById("admConvPass").addEventListener("keydown", (e) => { if (e.key === "Enter") desbloquearAdminConv(); });
  document.getElementById("btnBloquearConv").addEventListener("click", () => setModoAdminConv(false));
});

function initThemeToggle() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  document.getElementById("btnThemeToggle")?.addEventListener("click", () => {
    const sysDark = window.matchMedia("(prefers-color-scheme: dark)").matches;
    const current = meta.content === "light dark" ? (sysDark ? "dark" : "light") : meta.content;
    const target = current === "dark" ? "light" : "dark";
    const sysScheme = sysDark ? "dark" : "light";
    try {
      if (target === sysScheme) { localStorage.removeItem("color-scheme"); meta.content = "light dark"; }
      else { localStorage.setItem("color-scheme", target); meta.content = target; }
    } catch (e) { meta.content = target; }
  });
}

function initTabs() {
  const tabs = document.querySelectorAll('[role="tab"]');
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      tabs.forEach((t) => t.setAttribute("aria-selected", t === tab ? "true" : "false"));
      const target = tab.dataset.panel;
      document.querySelectorAll('[role="tabpanel"]').forEach((p) => { p.hidden = p.id !== target; });
    });
  });
}

function showMsg(msg, isErr = true) {
  const el = document.getElementById("statusBanner");
  el.style.display = msg ? "block" : "none";
  el.textContent = msg || "";
  el.style.borderColor = isErr ? "" : "var(--success)";
  el.style.color = isErr ? "" : "var(--success)";
  el.style.background = isErr ? "" : "var(--success-bg)";
}

function setModoAdminConv(ativo, usuario = "") {
  ["regMaxIdade", "regCarencia", "regMinCompras", "regMaxAtraso", "regTaxaGrave", "inpArquivo", "btnResetRegras"].forEach((id) => {
    document.getElementById(id).disabled = !ativo;
  });
  document.getElementById("boxAdminConv").hidden = ativo;
  document.getElementById("boxBloquearConv").hidden = !ativo;
  const b = document.getElementById("badgeModoAdminConv");
  b.textContent = ativo ? `Modo Admin (${usuario.toUpperCase()})` : "Somente Leitura";
  b.className = `badge ${ativo ? "badge-success" : "badge-info"}`;
}

async function desbloquearAdminConv() {
  showMsg("");
  const usuario = document.getElementById("admConvUser").value.trim();
  const senha = document.getElementById("admConvPass").value;
  try {
    const res = await fetch("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ usuario, senha }),
    });
    const d = await res.json();
    if (!d.ok) throw new Error(d.error || "Acesso negado");
    setModoAdminConv(true, usuario);
    showMsg("Modo Admin desbloqueado para edição de regras e arquivo!", false);
  } catch (e) { showMsg(e.message); }
}

async function carregarInit() {
  try {
    const res = await fetch("/api/init");
    const d = await res.json();
    const selF = document.getElementById("selFilial");
    selF.innerHTML = (d.filiais || []).map((f) => `<option value="${f.codigo}">${f.nome}</option>`).join("");
    defaultRules = d.regras || {};
    preencherRegras(defaultRules);
    locs = d.localidades || { cidades: [], totais: {}, bairros: [] };
    preencherLocalidades();
    const cx = d.conexoes || {};
    const ok = cx.icompany;
    const badge = document.getElementById("badgeDb");
    badge.textContent = ok ? "iCompany + MySoft Online" : "Offline";
    badge.className = `badge ${ok ? "badge-success" : "badge-danger"}`;
  } catch (e) { showMsg(e.message); }
}

function preencherRegras(r) {
  document.getElementById("regMaxIdade").value = r.MAX_IDADE ?? 75;
  document.getElementById("regCarencia").value = r.CARENCIA_DIAS_DEBITO ?? 5;
  document.getElementById("regMinCompras").value = r.MIN_COMPRAS ?? 2;
  document.getElementById("regMaxAtraso").value = r.MAX_MEDIA_ATRASO ?? 20;
  document.getElementById("regTaxaGrave").value = r.MAX_TAXA_ATRASO_GRAVE ?? 35;
}

async function carregarLocalidades() {
  const fil = document.getElementById("selFilial").value;
  try {
    const res = await fetch(`/api/localidades?filial=${encodeURIComponent(fil)}`);
    const d = await res.json();
    if (d.ok) { locs = d.localidades; preencherLocalidades(); }
  } catch (e) {}
}

function preencherLocalidades() {
  const selC = document.getElementById("selCidade");
  const totais = locs.totais || {};
  selC.innerHTML = `<option value="TODAS">TODAS CIDADES</option>` + (locs.cidades || []).map((c) => {
    const cnt = totais[c] ? ` (${totais[c]})` : "";
    return `<option value="${c}">${c}${cnt}</option>`;
  }).join("");

  const selB = document.getElementById("selBairro");
  selB.innerHTML = `<option value="TODOS">TODOS BAIRROS</option>` + (locs.bairros || []).map((b) => `<option value="${b}">${b}</option>`).join("");
}

function setEstadoAnalise(ativo) {
  const btnIni = document.getElementById("btnIniciar");
  const btnPar = document.getElementById("btnParar");
  const kpiSt = document.getElementById("kpiStatus");
  if (ativo) {
    btnIni.disabled = true;
    btnIni.classList.remove("btn-primary");
    btnIni.querySelector("span").textContent = "Analisando...";
    btnPar.disabled = false;
    btnPar.style.background = "#DC2626";
    btnPar.style.borderColor = "#B91C1C";
    btnPar.style.color = "#FFFFFF";
    kpiSt.style.color = "var(--primary)";
  } else {
    btnIni.disabled = false;
    btnIni.classList.add("btn-primary");
    btnIni.querySelector("span").textContent = "Analisar";
    btnPar.disabled = true;
    btnPar.style.background = "";
    btnPar.style.borderColor = "";
    btnPar.style.color = "";
    kpiSt.style.color = "";
  }
}

async function iniciarAnalise() {
  showMsg("");
  const fd = new FormData();
  fd.append("filial", document.getElementById("selFilial").value);
  fd.append("cidade", document.getElementById("selCidade").value);
  fd.append("bairro", document.getElementById("selBairro").value);
  fd.append("endereco", document.getElementById("inpEndereco").value || "");
  fd.append("limite", document.getElementById("inpLimite").value || "");
  fd.append("regras", JSON.stringify({
    MAX_IDADE: parseInt(document.getElementById("regMaxIdade").value, 10) || 75,
    CARENCIA_DIAS_DEBITO: parseInt(document.getElementById("regCarencia").value, 10) || 5,
    MIN_COMPRAS: parseInt(document.getElementById("regMinCompras").value, 10) || 2,
    MAX_MEDIA_ATRASO: parseFloat(document.getElementById("regMaxAtraso").value) || 20,
    MAX_TAXA_ATRASO_GRAVE: parseFloat(document.getElementById("regTaxaGrave").value) || 35,
  }));
  const arq = document.getElementById("inpArquivo").files[0];
  if (arq) fd.append("arquivo", arq);

  try {
    const res = await fetch("/api/analisar", { method: "POST", body: fd });
    const d = await res.json();
    if (!d.ok) throw new Error(d.error);
    setEstadoAnalise(true);
    document.getElementById("kpiStatus").textContent = "Iniciando busca...";
    pollTimer = setInterval(checarStatus, 600);
  } catch (e) { showMsg(e.message); }
}

async function pararAnalise() {
  await fetch("/api/parar", { method: "POST" });
  document.getElementById("kpiStatus").textContent = "Cancelando...";
}

async function checarStatus() {
  try {
    const res = await fetch("/api/status");
    const d = await res.json();
    document.getElementById("kpiStatus").textContent = d.msg || "Analisando...";
    if (d.running) return;
    clearInterval(pollTimer);
    setEstadoAnalise(false);
    if (d.error) showMsg(d.error);

    const ap = d.aprovados || [];
    const rp = d.reprovados || [];
    document.getElementById("kpiTotal").textContent = String(ap.length + rp.length);
    document.getElementById("kpiAprov").textContent = String(ap.length);
    document.getElementById("kpiReprov").textContent = String(rp.length);

    document.getElementById("tbodyAprov").innerHTML = ap.map((c) => `
      <tr>
        <td class="tabular"><strong>${c.codigo || ""}</strong></td>
        <td><strong>${c.nome || ""}</strong></td>
        <td class="tabular">${c.cpf || ""}</td>
        <td class="tabular">${c.telefone || ""}</td>
        <td>${c.cidade || ""}${c.bairro ? " / " + c.bairro : ""}</td>
        <td class="num">${c.total_compras ?? 0}</td>
        <td class="num">${Number(c.media_atraso || 0).toFixed(1)} d</td>
      </tr>`).join("");

    document.getElementById("tbodyReprov").innerHTML = rp.map((c) => `
      <tr>
        <td class="tabular"><strong>${c.codigo || ""}</strong></td>
        <td><strong>${c.nome || ""}</strong></td>
        <td class="tabular">${c.cpf || ""}</td>
        <td>${c.cidade || ""}</td>
        <td>${c.motivo || c.motivo_reprovacao || ""}</td>
      </tr>`).join("");
  } catch (e) {}
}

async function exportar(fmt) {
  lnShowExportOverlay(
    fmt === "pdf" ? "Gerando PDF de convites..." : "Gerando Excel de convites...",
    "Aguarde enquanto preparamos o relatório."
  );
  try {
    const res = await fetch(`/api/exportar/${fmt}`, { method: "POST" });
    if (!res.ok) throw new Error((await res.json()).error || "Erro ao exportar");
    await lnDownloadResponse(
      res,
      fmt === "excel" ? "Convites_Lojas_Nordestina.xlsx" : "Convites_Lojas_Nordestina.pdf"
    );
  } catch (e) { showMsg(e.message); }
  finally { lnHideExportOverlay(); }
}


/* === Helper Global de Animação de Exportação === */
function lnEnsureExportOverlay() {
  let el = document.getElementById("lnExportOverlay");
  if (!el) {
    el = document.createElement("div");
    el.id = "lnExportOverlay";
    el.className = "ln-export-overlay";
    el.setAttribute("role", "status");
    el.setAttribute("aria-live", "polite");
    el.innerHTML = `
      <div class="ln-export-card">
        <div class="ln-export-ring" aria-hidden="true"></div>
        <p class="ln-export-title" id="lnExportTitle">Gerando arquivo...</p>
        <p class="ln-export-sub" id="lnExportSub">Aguarde, isso pode levar alguns segundos.</p>
        <div class="ln-export-bar" aria-hidden="true"></div>
      </div>`;
    document.body.appendChild(el);
  }
  return el;
}
function lnShowExportOverlay(title, sub) {
  const el = lnEnsureExportOverlay();
  const t = el.querySelector("#lnExportTitle");
  const s = el.querySelector("#lnExportSub");
  if (t) t.textContent = title || "Gerando arquivo...";
  if (s) s.textContent = sub || "Aguarde, isso pode levar alguns segundos.";
  el.classList.add("is-visible");
}
function lnHideExportOverlay() {
  const el = document.getElementById("lnExportOverlay");
  if (el) el.classList.remove("is-visible");
}
function lnExtractFilename(res, fallback) {
  const disp = res.headers.get("Content-Disposition") || "";
  const mUtf = disp.match(/filename\*=UTF-8''([^;]+)/i);
  if (mUtf) return decodeURIComponent(mUtf[1]);
  const mPlain = disp.match(/filename="?([^";]+)"?/i);
  if (mPlain) return mPlain[1];
  return fallback;
}
async function lnDownloadResponse(res, fallbackName) {
  const filename = lnExtractFilename(res, fallbackName);
  const blob = await res.blob();
  const blobUrl = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = blobUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 2000);
}