"""
Tarefas de coleta da Quitandaria Delivery (quitandaria.com) para a planilha FNDE Nordeste.

Mesma lista de insumos de todos os mercados do Nordeste (data/insumos_nordeste.py). A Quitandaria é
um supermercado completo (vende bazar, higiene, limpeza, bebidas...), igual ao Atacadão, então as
tarefas derivam das do Atacadão (data/tarefas/atacadao_nordeste.py): reaproveitam as mesmas
palavras_chave COM as exclusões de não-insumos (`_NAO_INSUMO`), trocando só o fornecedor e a URL.

A busca é a do próprio site: https://quitandaria.com/pesquisar?search=<termo> (o scraper lê o termo
do parâmetro `search`). A loja/região vem do header x-store-id (ver scrapers/quitandaria.py), não
da URL nem do CEP.
"""

from urllib.parse import parse_qs, quote, urlsplit

from data.tarefas.atacadao_nordeste import TAREFAS_ATACADAO_NORDESTE

_BUSCA = "https://quitandaria.com/pesquisar?search="


def _url(url_atacadao: str) -> str:
    termo = parse_qs(urlsplit(url_atacadao).query)["q"][0]
    return f"{_BUSCA}{quote(termo)}"


TAREFAS_QUITANDARIA = [
    {**t, "fornecedor": "quitandaria", "url": _url(t["url"])}
    for t in TAREFAS_ATACADAO_NORDESTE
]
