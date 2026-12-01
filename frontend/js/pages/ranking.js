import { diaDaUrl, urlRelatorio } from "../features/relatorios-navegacao.js";
import { ATUALIZACAO_MS } from "../config/ranking.js";
import { obterRanking, consultar, enviarAcao } from "../core/api.js";
import { carregarSessao, sessaoAtual } from "../core/sessao.js";
import { criarVisualizacao, formatarNota } from "../features/ranking-render.js";
const $ = (id) => document.getElementById(id);
const visualizacao = criarVisualizacao();
let dados = { categorias: [], inscricoes: [], pista: null, modo: "carregando" };
let diaAplicado = diaDaUrl(new URL(window.location.href));
const campoData = $("data-ranking");
if (diaAplicado) campoData.value = diaAplicado;
let editandoData = false;
let versaoConsulta = 0;
let grupoSelecionado = null;
let revisaoFiltro = -1n;
function aplicarFiltro(filtro, grupos = dados.grupos ?? []) {
  const revisao = BigInt(filtro?.revisao ?? 0);
  if (revisao > revisaoFiltro) {
    revisaoFiltro = revisao;
    grupoSelecionado = grupos.some(g => g.chave === filtro?.grupo) ? filtro.grupo : grupos[0]?.chave ?? null;
  }
  if (!grupos.some(g => g.chave === grupoSelecionado)) grupoSelecionado = grupos[0]?.chave ?? null;
}
let privado = null;
let tentativaAtual = null;
let emVoo = null;
let pendente = false;
let timer;
let acaoEmVoo = false;

/** Uma consulta por ciclo; ações e retorno à aba solicitam atualização imediata sem sobreposição. */
async function atualizar() {
  const versao = versaoConsulta;
  if (emVoo === versao) {
    pendente = true;
    return;
  }
  clearTimeout(timer);
  emVoo = versao;
  try {
    const [ranking, sessao] = await Promise.all([
      obterRanking(diaAplicado),
      carregarSessao(),
    ]);
    if (versao !== versaoConsulta) return;
    if (!ranking.dia_oficial || !ranking.dia || (diaAplicado && ranking.dia !== diaAplicado)) {
      throw new Error("A API não confirmou a data consultada.");
    }
    const modo = ranking.dia === ranking.dia_oficial ? "hoje"
      : ranking.dia < ranking.dia_oficial ? "passado" : "futuro";
    if (!editandoData) campoData.value = ranking.dia;
    const estado =
      modo === "hoje" && sessao.autenticado && !sessao.trocar_senha
        ? await consultar("api/competicao/estado")
        : null;
    if (versao !== versaoConsulta) return;
    const grupos = ranking.grupos ?? [];
    if (modo === "hoje") {
      if (dados.modo !== "hoje" || dados.dia !== ranking.dia) revisaoFiltro = -1n;
      aplicarFiltro(ranking.filtro, grupos);
    } else if (!grupos.some(g => g.chave === grupoSelecionado)) {
      grupoSelecionado = grupos[0]?.chave ?? null;
    }
    dados = { ...ranking, modo };
    privado = estado;
    const idTentativa = dados.pista?.id ?? null;
    if (tentativaAtual !== idTentativa) {
      tentativaAtual = idTentativa;
      if (tentativaAtual) $("feedback").textContent = "";
      $("nota").value = "";
      $("recibo").textContent = "";
    }
    renderizar();
  } catch (erro) {
    if (versao === versaoConsulta) {
      if (dados.modo === "hoje") limparResultado();
      visualizacao.mostrarCarga("erro", erro.message);
    }
  } finally {
    if (versao === versaoConsulta) {
      emVoo = null;
      if (pendente) {
        pendente = false;
        atualizar();
      } else timer = setTimeout(atualizar, ATUALIZACAO_MS);
    }
  }
}

function renderizar() {
  const sessao = sessaoAtual();
  const podeExportar = Boolean(dados.dia && dados.modo !== "carregando" &&
    sessao.autenticado && !sessao.trocar_senha);
  $("pdf-resultados").hidden = !podeExportar;
  $("analise-dia").hidden = !podeExportar || sessao.perfil !== "master";
  if (podeExportar) {
    $("pdf-resultados").href = urlRelatorio("resultados", dados.dia);
    $("analise-dia").href = urlRelatorio("analise", dados.dia);
  }
  visualizacao.renderizar(dados, sessaoAtual(), privado, acaoEmVoo && dados.modo === "hoje", grupoSelecionado);
  let mensagem = "";
  if (dados.modo === "passado" &&
      !dados.inscricoes.some(a => a.grupo === grupoSelecionado && (a.v1 != null || a.v2 != null))) {
    mensagem = "Nenhuma nota publicada para esta data e categoria.";
  } else if (dados.modo === "hoje" && !dados.inscricoes.length) {
    mensagem = "Cadastro vazio. Execute a importação local.";
  }
  visualizacao.mostrarCarga("pronto", mensagem);
}

function limparResultado() {
  dados = { categorias: [], inscricoes: [], pista: null, modo: "carregando", dia: diaAplicado };
  privado = tentativaAtual = null;
  for (const id of ["feedback", "recibo"]) $(id).textContent = "";
  $("nota").value = "";
  renderizar();
}

campoData.addEventListener("input", () => { editandoData = true; });
$("filtro-data-ranking").addEventListener("submit", (e) => {
  e.preventDefault();
  if (!campoData.value) return;
  diaAplicado = campoData.value;
  const url = new URL(window.location.href);
  url.searchParams.set("dia", diaAplicado);
  window.history.replaceState(null, "", url);
  editandoData = false;
  versaoConsulta++;
  pendente = false;
  limparResultado();
  atualizar();
});
async function executar(rota, corpo, alvo = null) {
  if (acaoEmVoo || dados.modo !== "hoje") return;
  const versao = versaoConsulta;
  const diaDaAcao = dados.dia;
  const aindaEmPista = () =>
    versao === versaoConsulta && dados.modo === "hoje" && dados.dia === diaDaAcao;
  acaoEmVoo = true;
  visualizacao.renderizar(dados, sessaoAtual(), privado, true, grupoSelecionado);
  try {
    const resposta = await enviarAcao(rota, corpo);
    if (!aindaEmPista()) return;
    if (resposta.filtro) aplicarFiltro(resposta.filtro);
    // Uma resposta da tentativa anterior nunca limpa ou confirma a nota de uma nova tentativa.
    if (!alvo || tentativaAtual === alvo) {
      $("feedback").textContent = resposta.recibo
        ? `Nota ${formatarNota(resposta.recibo.nota)} recebida. Recibo ${resposta.recibo.id}`
        : (resposta.mensagem ?? "Pista atualizada.");
      if (resposta.recibo) $("nota").value = "";
    }
  } catch (erro) {
    if (aindaEmPista() && (!alvo || tentativaAtual === alvo))
      $("feedback").textContent = erro.message;
  } finally {
    acaoEmVoo = false;
    await atualizar();
  }
}
const selecao = () => ({
  inscricao_id: $("atleta").value,
  volta: Number($("volta").value),
});
$("chamada").addEventListener("submit", (e) => {
  e.preventDefault();
  executar("api/competicao/abrir", selecao());
});
$("chamar").addEventListener("click", () =>
  executar("api/competicao/chamar", selecao()),
);
$("cancelamento").addEventListener("submit", (e) => {
  e.preventDefault();
  const id = tentativaAtual;
  if (
    id &&
    confirm(
      "Cancelar esta tentativa? Os votos serão preservados internamente e não contarão no ranking.",
    )
  )
    executar(
      `api/competicao/${id}/cancelar`,
      { motivo: $("motivo").value },
      id,
    );
});
$("votacao").addEventListener("submit", (e) => {
  e.preventDefault();
  if (dados.modo !== "hoje") return;
  const id = tentativaAtual;
  const nota = $("nota").value.trim();
  if (
    !/^\d{1,3}([.,]\d{1,2})?$/.test(nota) ||
    Number(nota.replace(",", ".")) > 100
  ) {
    $("feedback").textContent =
      "Informe nota de 0 a 100 com até duas casas decimais.";
    return;
  }
  const pista = dados.pista;
  if (
    id &&
    confirm(
      `Confirmar nota ${nota} para #${pista.numero_provisorio} · ${pista.nome}, V${pista.volta}? A nota não poderá ser alterada.`,
    )
  )
    executar(`api/competicao/${id}/votos`, { nota }, id);
});
for (const id of ["atleta", "volta"])
  $(id).addEventListener("change", () =>
    visualizacao.renderizar(dados, sessaoAtual(), privado, acaoEmVoo, grupoSelecionado),
  );
$("filtros-ranking").addEventListener("click", (e) => {
  const botao = e.target.closest("button[data-grupo]");
  if (!botao || (acaoEmVoo && dados.modo === "hoje")) return;
  const sessao = sessaoAtual();
  if (dados.modo === "hoje" && sessao.perfil === "master" && !sessao.trocar_senha) {
    executar("api/competicao/filtro", { grupo: botao.dataset.grupo });
  } else {
    grupoSelecionado = botao.dataset.grupo;
    renderizar();
  }
});
$("tentar").addEventListener("click", atualizar);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) atualizar();
});
window.addEventListener("online", atualizar);
atualizar();
