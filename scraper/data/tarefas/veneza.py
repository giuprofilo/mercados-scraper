"""
Tarefas de coleta da Distribuidora Veneza (distribuidoraveneza.com.br) para a planilha FNDE Nordeste.

Mesma lista de insumos de todos os mercados do Nordeste (data/insumos_nordeste.py). A Veneza é uma
distribuidora de secos (feijões, grãos, farináceos, castanhas, açúcares, temperos), então as tarefas
derivam das do Atacadão (data/tarefas/atacadao_nordeste.py): mesmos insumos, termos de busca e filtro
estrito com as exclusões de não-insumos. Só troca o fornecedor e a URL (a busca do site, `/busca?s=`;
o scraper lê o termo do parâmetro `s`).

Muitos insumos (hortifrúti, carne fresca) não existem no catálogo de secos e saem 0 produtos — normal.
O Feijão Andu (= feijão guandu, insumo 307) existe: os termos "guandu"/"andu" o encontram.
"""

from urllib.parse import parse_qs, quote, urlsplit

from data.tarefas.atacadao_nordeste import TAREFAS_ATACADAO_NORDESTE

_BUSCA = "https://distribuidoraveneza.com.br/busca?s="


def _url(url_atacadao: str) -> str:
    termo = parse_qs(urlsplit(url_atacadao).query)["q"][0]
    return f"{_BUSCA}{quote(termo)}"


TAREFAS_VENEZA = [
    {**t, "fornecedor": "veneza", "url": _url(t["url"])}
    for t in TAREFAS_ATACADAO_NORDESTE
]
