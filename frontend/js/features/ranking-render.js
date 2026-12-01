import { elemento, opcoes } from "../core/dom.js";
import { urlAvatar } from "../core/api.js";
const IDS = [
  "filtros-ranking",
  "ranking",
  "titulo-categoria",
  "status",
  "pista",
  "atleta",
  "volta",
  "chamar",
  "liberar",
  "enviar",
  "contador",
  "pendentes",
  "orientacao",
  "master",
  "juiz",
  "carga",
  "tentar",
  "cancelamento",
  "recibo",
];
export const formatarNota = (nota) =>
  nota === null || nota === undefined
    ? "—"
    : Number(nota).toLocaleString("pt-BR", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      });

/** Dados públicos contêm só médias fechadas. Este módulo não calcula nem recebe votos alheios. */
export function criarVisualizacao() {
  const dom = Object.fromEntries(
    IDS.map((id) => [id, document.getElementById(id)]),
  );
  function mostrarCarga(situacao, mensagem) {
    dom.carga.textContent = mensagem;
    dom.tentar.hidden = situacao !== "erro";
  }
  const avatares = new Map();
  function avatar(atleta) {
    const src = urlAvatar(atleta);
    const inicial = Array.from(atleta.nome.trim())[0]?.toLocaleUpperCase("pt-BR") ?? "?";
    const anterior = avatares.get(atleta.id);
    if (anterior?.src === src && anterior.inicial === inicial) return anterior.no;

    const no = elemento("span", "", "avatar-ranking");
    const letra = elemento("span", inicial);
    no.append(letra);
    no.setAttribute("aria-hidden", "true");
    if (src) {
      const img = document.createElement("img");
      img.alt = "";
      img.hidden = true;
      img.addEventListener("load", () => {
        letra.hidden = true;
        img.hidden = false;
      }, { once: true });
      img.addEventListener("error", () => img.remove(), { once: true });
      img.src = src;
      no.append(img);
    }
    avatares.set(atleta.id, { src, inicial, no });
    return no;
  }

  let assinaturaTabela = "";
  function renderizarTabela(dados, grupoSelecionado) {
    const atletas = dados.inscricoes.filter(atleta => atleta.grupo === grupoSelecionado);
    const assinatura = JSON.stringify([atletas, dados.pista?.inscricao_id, dados.pista?.volta, dados.pista?.estado]);
    if (assinatura === assinaturaTabela) return;
    assinaturaTabela = assinatura;
    const ids = new Set(atletas.map(atleta => atleta.id));
    for (const id of avatares.keys()) {
      if (!ids.has(id)) avatares.delete(id);
    }
    const pista = dados.pista;
    const linhas = atletas
      .map((atleta) => {
        const linha = elemento("tr");
        const ativo = pista?.inscricao_id === atleta.id;
        if (ativo) linha.className = "ativo";
        const nome = elemento("td", "", "nome");
        const competidor = elemento("span", "", "competidor-ranking");
        competidor.append(avatar(atleta), elemento("span", atleta.nome, "texto-ranking"));
        nome.append(competidor);
        const celulas = [1, 2].map((volta) => {
          const td = elemento("td");
          td.append(elemento("span", formatarNota(atleta[`v${volta}`]), "texto-ranking"));
          if (ativo && pista.volta === volta) {
            td.className = "volta-ativa";
            td.append(
              elemento(
                "span",
                pista.estado === "aberta" ? "Recebendo notas" : "Na pista",
                "selo-pista texto-ranking",
              ),
            );
          }
          return td;
        });
        const nf = elemento("td");
        const circulo = elemento("span", "", "nf");
        circulo.append(elemento("span", formatarNota(atleta.nf), "texto-ranking"));
        nf.append(circulo);
        linha.append(
          celulaTexto(atleta.posicao ?? "—"),
          nome,
          ...celulas,
          nf,
        );
        return linha;
      });
    if (!linhas.length) {
      const tr = elemento("tr");
      const td = celulaTexto("Nenhum competidor neste grupo.");
      td.colSpan = 5;
      tr.append(td);
      linhas.push(tr);
    }
    dom.ranking.replaceChildren(...linhas);
  }
  function celulaTexto(texto) {
    const td = elemento("td");
    td.append(elemento("span", texto, "texto-ranking"));
    return td;
  }
  let assinatura = "";
  let assinaturaCompetidores = "";
  function renderizar(dados, sessao, privado, ocupada = false, grupoSelecionado = null) {
    const grupos = dados.grupos ?? [];
    const nova = JSON.stringify(grupos.map(g => [g.chave, g.rotulo]));
    if (nova !== assinatura) {
      dom["filtros-ranking"].replaceChildren(...grupos.map(g => {
        const botao = elemento("button", g.rotulo);
        botao.type = "button";
        botao.dataset.grupo = g.chave;
        return botao;
      }));
      assinatura = nova;
    }
    for (const botao of dom["filtros-ranking"].children) {
      botao.setAttribute("aria-pressed", String(botao.dataset.grupo === grupoSelecionado));
      botao.disabled = ocupada;
    }
    dom["titulo-categoria"].textContent = grupos.find(g => g.chave === grupoSelecionado)?.rotulo ?? "Classificação local";
    renderizarTabela(dados, grupoSelecionado);
    const aoVivo = dados.modo === "hoje";
    const pista = aoVivo ? dados.pista : null;
    if (!aoVivo || privado?.tentativa?.id !== pista?.id) privado = null;
    dom.status.textContent = !aoVivo
      ? ({ passado: "Histórico", futuro: "Aguardando o dia oficial" }[dados.modo] ?? "Consultando")
      : pista
      ? pista.estado === "aberta"
        ? "Recebendo notas"
        : "Na pista"
      : "Aguardando chamada";
    const data = dados.dia?.split("-").reverse().join("/");
    dom.pista.textContent = !aoVivo
      ? (data ? `Data consultada: ${data}` : "Consultando a data selecionada.")
      : pista
      ? `Na pista: #${pista.numero_provisorio} · ${pista.nome} · Categoria ${pista.categoria} · V${pista.volta} · ${pista.estado === "aberta" ? "Recebendo notas" : "Aguardando liberação"}`
      : "Pista livre · aguardando o próximo competidor";
    dom.master.hidden =
      !aoVivo || !sessao.autenticado || sessao.perfil !== "master" || sessao.trocar_senha;
    dom.juiz.hidden =
      !aoVivo || !sessao.autenticado || sessao.perfil !== "juiz" || sessao.trocar_senha;
    const competidores = dados.inscricoes.filter(a => a.grupo === grupoSelecionado);
    const itens = competidores.map(a => ({
      valor: a.id,
      rotulo: `#${a.numero_provisorio} · ${a.nome} · ${a.categoria}`,
    }));
    const novaAssinatura = JSON.stringify([grupoSelecionado, itens]);
    if (novaAssinatura !== assinaturaCompetidores) {
      opcoes(dom.atleta, itens.length ? itens : [
        { valor: "", rotulo: "Nenhum competidor neste grupo." },
      ]);
      assinaturaCompetidores = novaAssinatura;
    }
    dom.atleta.disabled = ocupada || !competidores.length;
    dom.volta.disabled = ocupada || !competidores.length;
    // Recupere a inscrição e a volta ao retornar ao grupo de uma chamada.
    if (pista?.estado === "chamada" && competidores.some(a => a.id === pista.inscricao_id)) {
      dom.atleta.value = pista.inscricao_id;
      dom.volta.value = String(pista.volta);
      dom.atleta.disabled = true;
      dom.volta.disabled = true;
    }
    const selecionado = competidores.find(a => a.id === dom.atleta.value);
    const pronta = dados.voltas_concluidas_hoje?.some(
      ({ inscricao_id, volta }) => inscricao_id === selecionado?.id && volta === Number(dom.volta.value),
    );
    dom.chamar.disabled = ocupada || !!pista || !selecionado || pronta;
    const mesmaChamada =
      pista?.estado === "chamada" &&
      pista.inscricao_id === selecionado?.id &&
      pista.volta === Number(dom.volta.value);
    dom.liberar.disabled =
      ocupada || (!!pista && !mesmaChamada) || !selecionado || pronta;
    dom.cancelamento.hidden = !pista;
    dom.contador.textContent =
      privado?.total !== undefined
        ? `${privado.recebidos} de ${privado.total} notas recebidas`
        : "";
    dom.pendentes.textContent = privado?.pendentes?.length
      ? `Aguardando: ${privado.pendentes.map((j) => j.nome).join(", ")}`
      : "";
    const podeVotar =
      privado?.tentativa?.id === pista?.id &&
      privado?.elegivel &&
      !privado?.enviado &&
      pista?.estado === "aberta";
    dom.enviar.disabled = ocupada || !podeVotar;
    dom.orientacao.textContent = !pista
      ? "Aguarde a liberação do master."
      : privado?.enviado
        ? "Sua nota foi recebida. Aguarde o fechamento da volta."
        : !privado?.elegivel && pista.estado === "aberta"
          ? "Sua conta não integra a banca desta tentativa."
          : `#${pista.numero_provisorio} · ${pista.nome} · V${pista.volta}${pista.estado === "chamada" ? " · Aguarde a liberação." : ""}`;
    dom.recibo.textContent = privado?.recibo
      ? `Nota enviada: ${formatarNota(privado.recibo.nota)} · Recibo ${privado.recibo.id}`
      : "";
  }
  return { mostrarCarga, renderizar };
}
