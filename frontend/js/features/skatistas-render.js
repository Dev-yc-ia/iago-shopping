import { elemento } from "../core/dom.js";

const formatarData = (iso) => iso.split("-").reverse().join("/");

/** Somente nós textuais: nomes, escolas e demais valores nunca viram HTML. */
export function renderizarSkatistas(inscricoes, categorias, destino, editar, gerenciar) {
  const pessoas = new Map();
  for (const inscricao of inscricoes) {
    const chave = inscricao.skatista_id ?? inscricao.id;
    if (!pessoas.has(chave)) pessoas.set(chave, { ...inscricao, categorias: [], inscricoes: [] });
    pessoas.get(chave).categorias.push(inscricao.categoria_base);
    pessoas.get(chave).inscricoes.push(inscricao);
  }
  destino.replaceChildren(
    ...Array.from(pessoas.values(), (item) => {
      const card = elemento("article", "", "painel ficha");
      card.append(elemento("h2", item.nome));
      const campos = [
        ["Escola", item.escola],
        ["Nascimento", formatarData(item.data_nascimento)],
        ["Ano", item.ano_nascimento],
        ["Sexo confirmado", item.sexo_confirmado],
        ["Categorias", categorias.filter(codigo => item.categorias.includes(codigo)).join(", ")],
      ];
      const detalhes = elemento("dl");
      for (const [rotulo, valor] of campos)
        detalhes.append(elemento("dt", rotulo), elemento("dd", valor));
      const botao = elemento("button", "Editar");
      botao.type = "button";
      botao.setAttribute("aria-label", `Editar ${item.nome}`);
      botao.addEventListener("click", () => editar(item, botao));
      const acoes = elemento("ul");
      for (const inscricao of item.inscricoes) {
        if (typeof inscricao.ativa !== "boolean") continue;
        const descricao = "Categoria " + inscricao.categoria_base + " · #" + inscricao.numero_provisorio;
        const linha = elemento("li");
        linha.append(elemento("p", descricao + (inscricao.ativa ? " · Ativa" : " · Inativa")));
        const alternar = elemento("button", inscricao.ativa ? "Inativar inscrição" : "Reativar inscrição");
        alternar.type = "button";
        alternar.setAttribute("aria-label", alternar.textContent + " · " + descricao);
        alternar.addEventListener("click", () => gerenciar(inscricao, inscricao.ativa ? "inativar" : "reativar", alternar));
        const excluir = elemento("button", "Excluir inscrição");
        excluir.type = "button";
        excluir.setAttribute("aria-label", "Excluir inscrição · " + descricao);
        excluir.disabled = inscricao.tem_historico === true;
        excluir.addEventListener("click", () => gerenciar(inscricao, "excluir", excluir));
        linha.append(alternar, " ", excluir);
        if (inscricao.tem_historico) {
          const aviso = elemento("small", " Inscrição com histórico. Use Inativar para retirá-la do ranking.");
          if (inscricao.ativa) linha.append(aviso);
        }
        acoes.append(linha);
      }
      card.append(detalhes, botao, acoes);
      return card;
    }),
  );
}
