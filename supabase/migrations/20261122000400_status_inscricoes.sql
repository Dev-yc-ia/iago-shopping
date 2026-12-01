BEGIN;
SET LOCAL lock_timeout = '8s';

ALTER TABLE cadastro.inscricoes ADD COLUMN ativa boolean NOT NULL DEFAULT true;

-- Os chamadores validam a sessão Master e serializam as ações por evento.
CREATE FUNCTION cadastro.gerenciar_inscricao(p_evento uuid, p_id uuid, p_acao text)
RETURNS void LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF p_acao IS NULL OR p_acao NOT IN ('inativar', 'reativar', 'excluir') THEN
        RAISE EXCEPTION USING ERRCODE = 'IA422', MESSAGE = 'Ação de inscrição inválida.';
    END IF;
    PERFORM 1 FROM operacao.controle_evento WHERE evento_id = p_evento FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'IA409', MESSAGE = 'Evento sem controle de votação.';
    END IF;
    PERFORM 1 FROM cadastro.inscricoes WHERE evento_id = p_evento AND id = p_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = 'IA404', MESSAGE = 'Inscrição não encontrada.';
    END IF;
    IF p_acao = 'excluir' THEN
        PERFORM cadastro.retirar_inscricao(p_evento, p_id);
        RETURN;
    END IF;
    IF p_acao = 'inativar' AND EXISTS (
        SELECT FROM operacao.tentativas WHERE evento_id = p_evento AND inscricao_id = p_id
        AND estado IN ('chamada', 'aberta')
    ) THEN
        RAISE EXCEPTION USING ERRCODE = 'IA409',
            MESSAGE = 'Conclua ou cancele a tentativa em andamento antes de inativar.';
    END IF;
    UPDATE cadastro.inscricoes SET ativa = (p_acao = 'reativar')
    WHERE evento_id = p_evento AND id = p_id;
END;
$$;

REVOKE ALL ON FUNCTION cadastro.gerenciar_inscricao(uuid,uuid,text) FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'iago_runtime') THEN
        GRANT EXECUTE ON FUNCTION cadastro.gerenciar_inscricao(uuid,uuid,text) TO iago_runtime;
        GRANT UPDATE (ativa) ON cadastro.inscricoes TO iago_runtime;
    END IF;
END;
$$;
COMMIT;
