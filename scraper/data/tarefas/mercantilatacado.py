"""
Tarefas de coleta do Mercantil Atacado (mercantilatacado.com.br) para a planilha FNDE Nordeste.

São as mesmas do Atacadão (data/tarefas/atacadao_nordeste.py): mesma lista de insumos, mesmos
termos de busca e mesmas palavras_chave (filtro estrito, com as exclusões de não-insumos). Só muda o
fornecedor e a URL, que no Mercantil é `/<termo>?_q=<termo>&map=ft` (a busca `/s?q=` não filtra).

A loja/região vem do CEP de `MERCANTIL_CEP` no `.env` (ver docstring de scrapers/mercantilatacado.py):
  Aracaju/SE:  MERCANTIL_CEP=49015-000  (padrão)
  Salvador/BA: MERCANTIL_CEP=40460-000  (loja Av. Jequitaia; a mais próxima de Salvador)
"""

import re
from urllib.parse import parse_qs, quote, urlsplit

from data.tarefas.atacadao_nordeste import TAREFAS_ATACADAO_NORDESTE

_BASE = "https://www.mercantilatacado.com.br"


def _url(url_atacadao: str) -> str:
    termo = parse_qs(urlsplit(url_atacadao).query)["q"][0]
    return f"{_BASE}/{quote(termo)}?_q={quote(termo)}&map=ft"


# Nomes do Mercantil que o filtro do Atacadão não pega (conferido na busca real em 25/11/2026):
# - "Tipo1" colado ("Arroz Branco Emoções Tipo1 1Kg") e "s/ Sal" no lugar de "sem sal";
# - garrafas de óleo vêm como "Óleo de Soja Liza Pet 900ml", então "-pet" (ração) não vale p/ o óleo (44).
_SEM_PET = {44}
# A busca por uma palavra só ("leite") não traz o leite em pó: termos extras por insumo (ID FGV).
_TERMOS_EXTRAS = {183: ["leite em po"], 313: ["queijo coalho"]}


def _palavras(id_fgv: int, palavras_chave: list[str]) -> list[str]:
    extras = []
    for p in palavras_chave:
        if p.startswith("-"):
            continue
        if re.search(r"tipo \d", p):
            extras.append(re.sub(r"tipo (\d)", r"tipo\1", p))
        if "sem sal" in p:
            extras.append(p.replace("sem sal", "s+sal"))
    base = [p for p in palavras_chave if not (id_fgv in _SEM_PET and p == "-pet")]
    return [*base, *extras]


def _id_fgv(categoria: str) -> int:
    return int(categoria.rsplit("## ", 1)[1])


def _tarefa(t: dict, url: str) -> dict:
    return {
        **t,
        "fornecedor": "mercantilatacado",
        "url": url,
        "palavras_chave": _palavras(_id_fgv(t["categoria"]), t["palavras_chave"]),
    }


def _tarefas_extras() -> list[dict]:
    extras = []
    for id_fgv, termos in _TERMOS_EXTRAS.items():
        base = next(t for t in TAREFAS_ATACADAO_NORDESTE if _id_fgv(t["categoria"]) == id_fgv)
        extras += [
            _tarefa(base, f"{_BASE}/{quote(termo)}?_q={quote(termo)}&map=ft")
            for termo in termos
        ]
    return extras


TAREFAS_MERCANTILATACADO = [
    *[_tarefa(t, _url(t["url"])) for t in TAREFAS_ATACADAO_NORDESTE],
    *_tarefas_extras(),
]
