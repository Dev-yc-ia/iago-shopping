import { elemento } from "../core/dom.js";
import { formatarNota } from "./ranking-render.js";

const celula = (tag, valor) => elemento(tag, valor ?? "—");
const nota = (valor) => valor == null ? "—" : formatarNota(valor);
const voltas = (row) => Number(row.v1 != null) + Number(row.v2 != null);

function agrupar(resultados, chave) {
  const grupos = new Map();
  for (const row of resultados) {
    const grupo = chave(row);
    if (!grupos.has(grupo)) grupos.set(grupo, []);
    grupos.get(grupo).push(row);
  }
  return grupos;
}

const escola = (valor) => valor ?? "Não informada";
const categoria = (row) => `${row.categoria} · ${row.sexo}`;

function tabela(linhas, classe = "") {
  const table = elemento("table", "", classe);
  const head = elemento("thead");
  for (const linha of linhas) head.append(linha);
  const body = elemento("tbody");
  table.append(head, body);
  return { table, body };
}

function cabecalho(texto, scope = "col", colspan = 1, rowspan = 1) {
  const th = elemento("th", texto);
  th.scope = scope;
  th.colSpan = colspan;
  th.rowSpan = rowspan;
  return th;
}

function tabelaSimples(titulos, linhas) {
  const header = elemento("tr");
  header.append(...titulos.map(texto => cabecalho(texto)));
  const { table, body } = tabela([header]);
  for (const valores of linhas) {
    const linha = elemento("tr");
    linha.append(...valores.map(valor => celula("td", valor)));
    body.append(linha);
  }
  return envolverTabela(table);
}

function envolverTabela(table) {
  const envoltoria = elemento("div", "", "tabela-relatorio");
  envoltoria.append(table);
  return envoltoria;
}

function tabelaVotos(rows, colunas) {
  const primeira = elemento("tr");
  const segunda = elemento("tr");
  primeira.append(cabecalho("Pos.", "col", 1, 2), cabecalho("Skatista", "col", 1, 2));
  colunas.forEach((juizes, i) => {
    primeira.append(cabecalho(`Volta ${i + 1}`, "colgroup", juizes.length + 1));
    segunda.append(cabecalho("Média oficial"), ...juizes.map(j => cabecalho(j.nome)));
  });
  primeira.append(cabecalho("NF", "col", 1, 2));
  const { table, body } = tabela([primeira, segunda], "tabela-votos");
  for (const row of rows) {
    const linha = elemento("tr");
    linha.append(celula("td", row.posicao), celula("td", row.nome));
    colunas.forEach((juizes, i) => {
      linha.append(celula("td", nota(row[`v${i + 1}`])));
      for (const juiz of juizes) {
        const voto = row.votos.find(v => v.volta === i + 1 && v.juiz === juiz.juiz);
        linha.append(celula("td", nota(voto?.nota)));
      }
    });
    linha.append(celula("td", nota(row.nf)));
    body.append(linha);
  }
  return envolverTabela(table);
}

export function renderizarResultados(destino, dados) {
  for (const [nome, rows] of agrupar(dados.resultados, categoria)) {
    const juizes = [new Map(), new Map()];
    for (const row of rows) {
      for (const voto of row.votos) juizes[voto.volta - 1].set(voto.juiz, voto);
    }
    const listas = juizes.map(banca => dados.abrangencia === "juiz"
      ? [{ juiz: 1, nome: dados.juiz }]
      : [...banca.values()].sort((a, b) => a.juiz - b.juiz));
    const porBloco = 4;
    const blocos = Math.max(1, Math.ceil(Math.max(...listas.map(banca => banca.length)) / porBloco));
    for (let bloco = 0; bloco < blocos; bloco++) {
      const secao = elemento("section", "", "painel secao-relatorio secao-votos");
      const rotulo = blocos > 1 ? `${nome} · banca ${bloco + 1}/${blocos}` : nome;
      secao.append(elemento("h2", rotulo), tabelaVotos(rows,
        listas.map(banca => banca.slice(bloco * porBloco, (bloco + 1) * porBloco))));
      destino.append(secao);
    }
  }
}

export function resumirDia(rows) {
  const escolas = agrupar(rows, row => row.escola);
  const categorias = agrupar(rows, categoria);
  const pessoas = (inscricoes) => new Set(inscricoes.map(row => row.pessoa)).size;
  const nfs = rows.filter(row => row.nf != null);
  const contarVoltas = (inscricoes) => inscricoes.reduce((total, row) => total + voltas(row), 0);
  const faixas = Array.from({ length: 5 }, (_, i) => ({
    rotulo: i === 4 ? "80 a 100" : `${20 * i} a <${20 * (i + 1)}`, valores: [0],
  }));
  for (const row of nfs) faixas[Math.min(4, Math.floor(Number(row.nf) / 20))].valores[0]++;
  return {
    totais: [escolas.size - Number(escolas.has(null)), pessoas(rows), rows.length, contarVoltas(rows), nfs.length],
    escolas: [...escolas].sort(([a], [b]) => escola(a).localeCompare(escola(b), "pt-BR"))
      .map(([nome, grupo]) => ({
        rotulo: escola(nome),
        valores: [pessoas(grupo), grupo.length,
          ...[1, 2, 3].map(posicao => pessoas(grupo.filter(row => row.posicao === posicao)))],
      })),
    categorias: [...categorias].map(([rotulo, grupo]) => ({
      rotulo, valores: [grupo.length, contarVoltas(grupo), grupo.filter(row => row.nf != null).length],
    })),
    faixas,
  };
}

function grafico(titulo, series, grupos) {
  const secao = elemento("section", "", "painel secao-relatorio");
  secao.append(elemento("h2", titulo));
  const escala = grupos.reduce((max, grupo) => Math.max(max, ...grupo.valores), 1);
  for (const { rotulo, valores } of grupos) {
    const grupo = elemento("div", "", "grupo-barras");
    grupo.append(elemento("h3", rotulo));
    valores.forEach((valor, i) => {
      const linha = elemento("div", "", "linha-barra");
      const trilho = elemento("div", "", "trilho-barra");
      trilho.setAttribute("aria-hidden", "true");
      const barra = elemento("span", "", `barra serie-${i}`);
      barra.style.width = `${valor / escala * 100}%`;
      trilho.append(barra);
      linha.append(elemento("span", series[i]), trilho, elemento("strong", valor));
      grupo.append(linha);
    });
    secao.append(grupo);
  }
  return secao;
}

function analiseJuizes(juizes) {
  const secao = elemento("section", "", "resultados-dashboard");
  secao.append(elemento("h2", "Análise das notas dos juízes"));
  if (!juizes.length) {
    secao.append(elemento("p", "Nenhum voto individual disponível para esta data."));
    return secao;
  }
  secao.append(elemento("p",
    "Ordem pela média geral das notas dadas em voltas concluídas. Compare também a quantidade de votos e as voltas avaliadas, pois as bancas podem ter julgado atletas diferentes.",
    "suave"));
  for (const [nome, rows] of agrupar(juizes, categoria)) {
    const painel = elemento("section", "", "painel secao-relatorio");
    painel.append(elemento("h3", nome), tabelaSimples(
      ["Juiz", "Votos", "Média geral", "Média V1", "Média V2", "Mínima", "Máxima", "Desvio padrão"],
      [...rows].sort((a, b) => Number(b.media) - Number(a.media)).map(row =>
        [row.nome, row.votos, ...[row.media, row.v1, row.v2, row.minima, row.maxima, row.desvio].map(nota)]),
    ));
    secao.append(painel);
  }
  return secao;
}

export function renderizarDashboard(destino, rows, juizes = []) {
  const resumo = resumirDia(rows);
  const indicadores = elemento("dl", "", "indicadores-relatorio");
  const rotulos = ["Escolas representadas", "Skatistas únicos", "Inscrições", "Voltas concluídas", "NFs publicadas"];
  resumo.totais.forEach((valor, i) => {
    const item = elemento("div", "", "painel indicador-relatorio");
    item.append(elemento("dt", rotulos[i]), elemento("dd", valor));
    indicadores.append(item);
  });
  destino.append(indicadores);
  if (!rows.length) return;
  const graficos = elemento("div", "", "graficos-relatorio");
  graficos.append(
    grafico("Participação e pódios por escola",
      ["Skatistas únicos", "Inscrições", "Skatistas em 1º", "Skatistas em 2º", "Skatistas em 3º"], resumo.escolas),
    grafico("Participação e resultados por categoria", ["Inscrições com volta", "Voltas concluídas", "Inscrições com NF"], resumo.categorias),
    grafico("Distribuição das NFs (0–100)", ["NFs publicadas"], resumo.faixas),
  );
  destino.append(graficos, analiseJuizes(juizes));
  const classificacao = elemento("section", "", "resultados-dashboard");
  classificacao.append(elemento("h2", "Classificação por categoria e sexo"));
  for (const [nome, atletas] of agrupar(rows, categoria)) {
    const secao = elemento("section", "", "painel secao-relatorio");
    secao.append(elemento("h3", nome),
      tabelaSimples(["Pos.", "Skatista", "Escola", "V1", "V2", "NF"],
        atletas.map(row => [row.posicao, row.nome, escola(row.escola), nota(row.v1), nota(row.v2), nota(row.nf)])));
    classificacao.append(secao);
  }
  destino.append(classificacao);
}
