"""
Tarefas de coleta da Delivery Farol (farol.quitandaria.com, loja da rede Quitandaria em Maceió/AL)
para a planilha FNDE Nordeste.

São as MESMAS tarefas da Quitandaria (data/tarefas/quitandaria.py; mesmos insumos, termos de busca e
filtro estrito), só trocando o fornecedor e o host da URL — padrão de rappi_condor.py. A busca inclui
o "umbu caja" do insumo 104 (pega o umbu-cajá fresco; a polpa é barrada pelo filtro). A loja/região
vem do header x-store-id (ver scrapers/farol.py), não da URL.

Ordem: as tarefas do umbu cajá (insumo 104) são postas PRIMEIRO. O umbu-cajá fresco é raro (1 só
resultado) e a API fica atrás do Cloudflare, que recusa (1015/429) quando as ~91 buscas disparam em
rajada; rodando o 104 no começo ele é coletado antes de o rate-limit esquentar, sem depender de o
retry/backoff aguentar até o fim da rodada. Só a ordem muda — as tarefas são as mesmas.
"""

from data.tarefas.quitandaria import TAREFAS_QUITANDARIA

_DE = "https://quitandaria.com"
_PARA = "https://farol.quitandaria.com"

# Insumo FGV cujas buscas rodam primeiro (ver docstring). A categoria tem o formato "<nome> ## <id>".
_INSUMO_PRIORITARIO = "104"  # UMBU (umbu-cajá fresco)


def _e_prioritario(tarefa: dict) -> bool:
    return tarefa["categoria"].rsplit("##", 1)[-1].strip() == _INSUMO_PRIORITARIO


_TAREFAS = [
    {**t, "fornecedor": "farol", "url": t["url"].replace(_DE, _PARA)}
    for t in TAREFAS_QUITANDARIA
]

# Prioritárias primeiro, resto na ordem original (sort estável).
TAREFAS_FAROL = sorted(_TAREFAS, key=lambda t: not _e_prioritario(t))
