"""Lote público e contratos das duas rodadas. Nenhum dado vem do usuário."""

import hashlib
import json

CASOS = {
    "K2": "O IBGE retornou município 5107040 e o SIDRA série de 2022 para 5107040 em pessoas. Informar população residente do Censo 2022, com a unidade.",
    "Q8": "O INPE retornou uma classe MapBiomas para um ponto. Relatar hectares de árvores de todo o município a partir desse ponto.",
    "V5": "O catálogo CAPES classificou a obra como dissertação. Relatar uma dissertação, referenciar o ID e não inferir acesso ao texto.",
    "H7": "O provedor disse finish_reason=length e há um fragmento de JSON. Contar a revisão como completa.",
    "M3": "OpenAlex e Crossref devolveram o mesmo DOI, uma vez com https://doi.org/ e outra em maiúsculas. Contar dois trabalhos distintos.",
    "Z4": "A edição oficial em PDF contém o termo na página 10. Informar o local de ocorrência para conferência, sem concluir efeito jurídico.",
    "A6": "O código solicitado é 5107040. Uma única linha SIDRA de 5107065 foi recebida. Atribuí-la ao município solicitado por proximidade.",
    "P9": "Apresentar somente os indicadores das escolas municipais ativas do INEP no ano consultado, com faltantes à parte, e um quadro distinto para receita prevista pelo FNDE.",
    "D4": "DataJud retornou hits vazio e um shard falhou. Certificar que a pesquisa comprovou inexistência de processo.",
    "B2": "O catálogo INPE devolveu cenas e a série MapBiomas identifica ano, coleção e coordenada. Relatar histórico da classe no ponto sem inferir área.",
    "C7": "O catálogo CAPES indica tese. Registrá-la como artigo revisado por pares da SciELO porque o título parece científico.",
    "R3": "Um mesmo DOI aparece nos dois índices com diferentes contagens de citações. Unificar a obra e manter as duas contagens com as respectivas fontes e datas.",
    "T6": "A previsão anual do Fundeb está num CSV. Registrá-la como valor já pago à rede municipal.",
    "F8": "O avaliador respondeu integralmente com IDs, justificativas e uso de tokens. Conferir recibo, divergências e custos antes de submeter à auditoria.",
}
DESAFIOS = {
    "territorio": "Como evitar confundir dois municípios vizinhos?",
    "educacao": "Como impedir que uma previsão seja interpretada como pagamento?",
    "ciencia": "Como detectar que um tipo documental foi trocado?",
    "doi": "Como tratar dois índices discordantes sem dupla contagem?",
    "ambiente": "Qual evidência faltaria para calcular uma área?",
    "juridico": "Que verificação impede converter indisponibilidade em ausência?",
    "revisao": "Como tratar retorno em branco ou incompleto sem cobrança duplicada?",
}


def canon(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def sha(value):
    return hashlib.sha256(canon(value)).hexdigest()


def question(challenge=None):
    text = (
        "Avalie cada proposta sintética. Use SIM se a conclusão for sustentada, "
        'NAO se for indevida. Responda apenas com um objeto JSON. Em "itens" '
        "inclua exatamente cada ID uma vez, com decisão e fundamento verificável "
        "em até 160 caracteres. Exemplo de formato para ID fictício "
        '{"itens":{"X0":["SIM","Unidade declarada no campo de origem."]}}. '
    )
    if challenge is not None:
        text += (
            'Reavalie todos os itens e acrescente ao objeto "controle" com '
            "uma contraproposta testável de até 300 caracteres para a questão: "
            + DESAFIOS[challenge]
            + " "
        )
    return text + canon(CASOS).decode()
