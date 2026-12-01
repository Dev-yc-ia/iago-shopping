import { obterRelatorio } from "../core/api.js";
import { diaDaUrl, urlRanking } from "../features/relatorios-navegacao.js";
import { renderizarDashboard, renderizarResultados } from "../features/relatorios-render.js";

const url = new URL(window.location.href);
const dia = diaDaUrl(url);
const tipo = url.searchParams.get("tipo");
const dashboard = tipo === "analise";
if (dashboard) document.body.classList.add("documento-dashboard");
if (tipo === "resultados") document.body.classList.add("documento-transparencia");
const $ = (id) => document.getElementById(id);
const titulo = dashboard ? "Análise do dia" : "Resultados e transparência";
const estado = $("estado-relatorio");
const imprimir = $("imprimir-relatorio");
$("voltar-ranking").href = $("marca-ranking").href = urlRanking(dia);
$("titulo-relatorio").textContent = dia ? `${titulo} · ${dia.split("-").reverse().join("/")}` : titulo;
document.title = dia ? `Iago System · ${titulo} · ${dia}` : `Iago System · ${titulo}`;

async function carregar() {
  if (!dia || !["analise", "resultados"].includes(tipo)) {
    estado.textContent = "Selecione uma data válida no ranking para abrir o relatório.";
    return;
  }
  try {
    const dados = await obterRelatorio(tipo, dia);
    if (dados.dia !== dia || !Array.isArray(dados.resultados)) {
      throw new Error("A API não confirmou a data do relatório.");
    }
    const conteudo = $("conteudo-relatorio");
    if (dashboard) {
      renderizarDashboard(conteudo, dados.resultados, dados.juizes);
    } else {
      const abrangencia = $("abrangencia-relatorio");
      abrangencia.textContent = dados.abrangencia === "master"
        ? "Banca completa · voltas concluídas"
        : `Somente seus votos individuais · ${dados.juiz}`;
      abrangencia.hidden = false;
      renderizarResultados(conteudo, dados);
    }
    estado.hidden = dados.resultados.length > 0;
    if (!estado.hidden) estado.textContent = "Nenhuma volta concluída para esta data.";
    imprimir.textContent = dashboard ? "PDF do dashboard" : "Salvar como PDF";
    imprimir.hidden = false;
  } catch (erro) {
    estado.textContent = erro.message;
  }
}

imprimir.addEventListener("click", () => window.print());
carregar();
