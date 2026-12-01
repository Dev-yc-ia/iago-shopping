import { session } from "./auth.ts";
import { type Context } from "./common.ts";
import { classificacao, validarDia } from "./ranking.ts";

export async function consultarRelatorio({ sql, codigo, request, url }: Context, dashboard: boolean) {
  const usuario = await session(sql, request, dashboard ? { role: "master" } : {});
  const dia = validarDia(url.searchParams.get("dia"));
  const bancaCompleta = usuario.perfil === "master";
  const votos = dashboard ? sql`` : sql`, votos_visiveis AS (
    SELECT t.inscricao_id, t.volta, u.nome, v.nota::text AS nota,
           dense_rank() OVER (ORDER BY u.nome COLLATE "C", u.id) AS juiz
    FROM concluidas t
    JOIN operacao.bancas b ON (b.evento_id,b.tentativa_id)=(t.evento_id,t.id)
    JOIN operacao.usuarios u ON u.id=b.juiz_id
    LEFT JOIN operacao.votos v ON (v.evento_id,v.tentativa_id,v.juiz_id)
      =(b.evento_id,b.tentativa_id,b.juiz_id)
    WHERE (${bancaCompleta} OR b.juiz_id=${usuario.id})
  ), votos_por_inscricao AS (
    SELECT inscricao_id, jsonb_agg(jsonb_build_object(
      'volta', volta, 'juiz', juiz, 'nome', nome, 'nota', nota
    ) ORDER BY volta, juiz) AS votos
    FROM votos_visiveis GROUP BY inscricao_id
  )`;
  const dadosCadastrais = dashboard ? sql`,
    nullif(btrim(s.escola), '') AS escola,
    dense_rank() OVER (ORDER BY s.id) AS pessoa` : sql``;
  const campos = dashboard ? sql`, 'escola', a.escola, 'pessoa', a.pessoa`
    : sql`, 'votos', coalesce(v.votos, '[]'::jsonb)`;
  const vinculoVotos = dashboard ? sql`` : sql`LEFT JOIN votos_por_inscricao v ON v.inscricao_id=a.id`;

  const estatisticas = dashboard ? sql`, (
    SELECT coalesce(jsonb_agg(to_jsonb(j)), '[]'::jsonb) FROM (
      SELECT cat.codigo AS categoria, s.sexo_confirmado AS sexo, u.nome,
             count(*) AS votos, round(avg(v.nota), 2) AS media,
             round(avg(v.nota) FILTER (WHERE t.volta=1), 2) AS v1,
             round(avg(v.nota) FILTER (WHERE t.volta=2), 2) AS v2,
             min(v.nota) AS minima, max(v.nota) AS maxima,
             round(stddev_samp(v.nota), 2) AS desvio
      FROM concluidas t
      JOIN operacao.votos v ON (v.evento_id,v.tentativa_id)=(t.evento_id,t.id)
      JOIN operacao.usuarios u ON u.id=v.juiz_id
      JOIN cadastro.inscricoes i ON (i.evento_id,i.id)=(t.evento_id,t.inscricao_id)
      JOIN cadastro.categorias cat ON (cat.evento_id,cat.id)=(i.evento_id,i.categoria_base_id)
      JOIN cadastro.skatistas s ON s.id=i.skatista_id
      GROUP BY cat.id,s.sexo_confirmado,u.id
      ORDER BY cat.ordem,s.sexo_confirmado <> 'Masculino',s.sexo_confirmado,
               media DESC,u.nome COLLATE "C",u.id
    ) j
  ) AS juizes` : sql``;
  const [{ resultados, juizes }] = await sql`
    WITH concluidas AS (
      SELECT t.id, t.evento_id, t.inscricao_id, t.volta, t.media
      FROM cadastro.eventos e JOIN operacao.tentativas t ON t.evento_id=e.id
      WHERE e.codigo=${codigo} AND t.dia_volta=${dia}::date AND t.estado='concluida'
        AND t.dia_volta <= (statement_timestamp() AT TIME ZONE 'America/Sao_Paulo')::date
    ), participantes AS (
      SELECT DISTINCT evento_id, inscricao_id FROM concluidas
    ), atletas AS (
      SELECT i.id, i.numero_provisorio, s.nome, cat.codigo AS categoria, cat.ordem,
             s.sexo_confirmado AS sexo, cat.id::text || ':' || s.sexo_confirmado AS grupo
             ${dadosCadastrais}
      FROM participantes p
      JOIN cadastro.inscricoes i ON (i.evento_id,i.id)=(p.evento_id,p.inscricao_id)
      JOIN cadastro.skatistas s ON s.id=i.skatista_id
      JOIN cadastro.categorias cat ON (cat.evento_id,cat.id)=(i.evento_id,i.categoria_base_id)
    ), ${classificacao(sql)} ${votos}
    SELECT coalesce(jsonb_agg(jsonb_build_object(
      'categoria', a.categoria, 'sexo', a.sexo, 'nome', a.nome,
      'posicao', a.posicao, 'v1', a.v1::text, 'v2', a.v2::text, 'nf', a.nf
      ${campos}
    ) ORDER BY a.ordem, a.sexo <> 'Masculino', a.sexo, a.melhor DESC NULLS LAST, a.numero_provisorio),
    '[]'::jsonb) AS resultados ${estatisticas}
    FROM classificados a ${vinculoVotos}
  `;
  if (dashboard) return { dia, resultados, juizes };
  return bancaCompleta
    ? { dia, resultados, abrangencia: "master" }
    : { dia, resultados, abrangencia: "juiz", juiz: usuario.nome };
}
