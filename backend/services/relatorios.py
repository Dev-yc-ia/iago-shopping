"""Consultas privadas das voltas concluídas do evento corrente."""

from collections import defaultdict

from backend.db import read_connection
from backend.security import sessao
from backend.services.votacao import classificar, validar_dia

CAMPOS_RESULTADO = ("categoria", "sexo", "nome", "posicao", "v1", "v2", "nf")


def consultar(settings, request, dia, *, dashboard):
    with read_connection(settings) as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        usuario = sessao(c, request, perfil="master" if dashboard else None)
        data = validar_dia(dia)
        rows = c.execute(
            """SELECT i.id, i.numero_provisorio, s.nome, cat.codigo AS categoria,
                      cat.ordem, s.sexo_confirmado AS sexo,
                      cat.id::text || ':' || s.sexo_confirmado AS grupo,
                      max(t.media) FILTER (WHERE t.volta=1) AS v1,
                      max(t.media) FILTER (WHERE t.volta=2) AS v2
            """ + (
                """, nullif(btrim(s.escola), '') AS escola,
                     dense_rank() OVER (ORDER BY s.id) AS pessoa"""
                if dashboard else ""
            ) + """
            FROM cadastro.eventos e
            JOIN operacao.tentativas t ON t.evento_id=e.id
            JOIN cadastro.inscricoes i ON (i.evento_id,i.id)=(t.evento_id,t.inscricao_id)
            JOIN cadastro.skatistas s ON s.id=i.skatista_id
            JOIN cadastro.categorias cat ON (cat.evento_id,cat.id)=(i.evento_id,i.categoria_base_id)
            WHERE e.codigo=%s AND t.dia_volta=%s AND t.estado='concluida'
              AND t.dia_volta <= (transaction_timestamp() AT TIME ZONE 'America/Sao_Paulo')::date
            GROUP BY i.id,s.id,cat.id
            ORDER BY cat.ordem, s.sexo_confirmado <> 'Masculino', s.sexo_confirmado
            """,
            (settings.evento_codigo, data),
        ).fetchall()
        votos = defaultdict(list)
        if dashboard:
            juizes = c.execute(
                """SELECT cat.codigo AS categoria, s.sexo_confirmado AS sexo, u.nome,
                       count(*) AS votos, round(avg(v.nota), 2) AS media,
                       round(avg(v.nota) FILTER (WHERE t.volta=1), 2) AS v1,
                       round(avg(v.nota) FILTER (WHERE t.volta=2), 2) AS v2,
                       min(v.nota) AS minima, max(v.nota) AS maxima,
                       round(stddev_samp(v.nota), 2) AS desvio
                FROM cadastro.eventos e JOIN operacao.tentativas t ON t.evento_id=e.id
                JOIN operacao.votos v ON (v.evento_id,v.tentativa_id)=(t.evento_id,t.id)
                JOIN operacao.usuarios u ON u.id=v.juiz_id
                JOIN cadastro.inscricoes i ON (i.evento_id,i.id)=(t.evento_id,t.inscricao_id)
                JOIN cadastro.categorias cat ON (cat.evento_id,cat.id)=(i.evento_id,i.categoria_base_id)
                JOIN cadastro.skatistas s ON s.id=i.skatista_id
                WHERE e.codigo=%s AND t.dia_volta=%s AND t.estado='concluida'
                  AND t.dia_volta <= (transaction_timestamp() AT TIME ZONE 'America/Sao_Paulo')::date
                GROUP BY cat.id,s.sexo_confirmado,u.id
                ORDER BY cat.ordem,s.sexo_confirmado <> 'Masculino',s.sexo_confirmado,
                         media DESC,u.nome COLLATE "C",u.id""",
                (settings.evento_codigo, data),
            ).fetchall()
        else:
            for row in c.execute(
                """SELECT t.inscricao_id, t.volta, u.nome,
                          dense_rank() OVER (ORDER BY u.nome COLLATE "C", u.id) AS juiz,
                          v.nota::text AS nota
                FROM cadastro.eventos e JOIN operacao.tentativas t ON t.evento_id=e.id
                JOIN operacao.bancas b ON (b.evento_id,b.tentativa_id)=(t.evento_id,t.id)
                JOIN operacao.usuarios u ON u.id=b.juiz_id
                LEFT JOIN operacao.votos v ON (v.evento_id,v.tentativa_id,v.juiz_id)
                    =(b.evento_id,b.tentativa_id,b.juiz_id)
                WHERE e.codigo=%s AND t.dia_volta=%s AND t.estado='concluida'
                  AND t.dia_volta <= (transaction_timestamp() AT TIME ZONE 'America/Sao_Paulo')::date
                  AND (%s OR b.juiz_id=%s)
                ORDER BY t.volta, juiz
                """,
                (settings.evento_codigo, data, usuario["perfil"] == "master", usuario["id"]),
            ).fetchall():
                votos[row.pop("inscricao_id")].append(row)

    grupos = [{"chave": chave} for chave in dict.fromkeys(row["grupo"] for row in rows)]
    resultados = []
    for row in classificar(rows, grupos):
        resultado = {campo: row[campo] for campo in CAMPOS_RESULTADO}
        if dashboard:
            resultado.update(escola=row["escola"], pessoa=row["pessoa"])
        else:
            resultado["votos"] = votos[row["id"]]
        resultados.append(resultado)

    relatorio = {"dia": data, "resultados": resultados}
    if dashboard:
        relatorio["juizes"] = juizes
    else:
        relatorio["abrangencia"] = usuario["perfil"]
        if usuario["perfil"] == "juiz":
            relatorio["juiz"] = usuario["nome"]
    return relatorio
