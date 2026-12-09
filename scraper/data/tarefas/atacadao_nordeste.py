"""
Tarefas de coleta do Atacadão (atacadao.com.br) para a planilha FNDE Nordeste (loja Fortaleza Aeroporto,
CEP 60741-215, fixada na sessão salva: `python setup_sessao.py`).

Mesma lista de insumos de todos os mercados do Nordeste (data/insumos_nordeste.py): uma tarefa por insumo e
por termo de busca, com a `categoria` no formato "FRUTA ## 39" (ID FGV usado pelo planilha_fgv.py). A busca é
a do site (`/s?q=<termo>`, aproximada); quem decide é o filtro estrito de palavras_chave do scraper.
O token "@avulso" (Mateus Mais) é descartado: o Atacadão só vende item embalado.
"""

from urllib.parse import quote

from data.insumos_nordeste import INSUMOS

_BUSCA = "https://www.atacadao.com.br/s?q="

# O Atacadão vende de tudo e a busca traz "Sabonete de Acerola", "Mr. Músculo"...: bebidas prontas/em pó e
# produtos de limpeza, higiene e beleza não são insumos da lista e ficam de fora de qualquer tarefa.
_NAO_INSUMO = [
    "-refresco", "-suco", "-sabonete", "-desengordurante", "-limpador", "-limpeza", "-multiuso",
    "-desinfetante", "-detergente", "-sabao", "-amaciante", "-agua sanitaria", "-lava", "-alvejante",
    "-shampoo", "-condicionador", "-creme", "-hidratacao", "-tratamento", "-cabelo", "-capilar",
    "-mascara", "-tintura", "-esmalte", "-desodorante", "-perfume", "-colonia", "-hidratante",
    "-locao", "-gel", "-higiene", "-absorvente", "-fralda", "-cosmetico", "-aromatizador",
    "-odorizador", "-inseticida", "-esponja", "-ração", "-racao", "-pet",
    # doces, salgadinhos e bebidas alcoólicas com sabor de fruta/ingrediente ("Chocolate Garoto Caju")
    "-gelatina", "-barra", "-mistura", "-coquetel", "-alcoolico", "-alcoolica", "-chocolate",
    "-cerveja", "-bala", "-balas", "-xarope", "-bebida", "-chiclete", "-biscoito", "-salgadinho",
    "-amendoim", "-sagu", "-vinho", "-licor", "-cachaca", "-vodka", "-whisky", "-gin", "-espumante",
    "-refrigerante", "-pipoca", "-bombom", "-wafer", "-pirulito", "-drink", "-energetico",
    "-achocolatado", "-chips", "-snack", "-recheado", "-nuts", "-bdj",
    "-cha", "-condicionante", "-tempero", "-desidratada", "-desidratado",
    "-suplemento", "-gelo", "-saborizado", "-isotonico", "-esfoliante",
]
# Ajustes por insumo (ID FGV) que só fazem sentido no Atacadão.
_EXTRA = {
    26: ["-instantaneo"],  # "Fermento em Pó Instantâneo" é o biológico (ID 308)
    57: ["-arroz"],  # macarrão de arroz não é "MACARRÃO, TRIGO"
    56: ["-arroz"],  # "Flocão de Arroz" não é farinha de milho
    310: ["-mel", "-frutas", "-morango", "-coco"],  # iogurte NATURAL sem sabor
}

# Carne moída é vendida em bandeja: nesse insumo a bandeja não é excluída.
_ACEITA_BANDEJA = {212}

TAREFAS_ATACADAO_NORDESTE = [
    {
        "fornecedor": "atacadao",
        "categoria": f"{categoria} ## {id_fgv}",
        "url": f"{_BUSCA}{quote(termo)}",
        "palavras_chave": [
            *[p for p in palavras_chave if p != "@avulso"],
            *[p for p in _NAO_INSUMO if not (id_fgv in _ACEITA_BANDEJA and p == "-bdj")],
            *_EXTRA.get(id_fgv, []),
            *([] if id_fgv == 44 or id_fgv in _ACEITA_BANDEJA or "-bandeja" in palavras_chave else ["-bandeja"]),
        ],
    }
    for id_fgv, categoria, termos, palavras_chave in INSUMOS
    for termo in termos
]
