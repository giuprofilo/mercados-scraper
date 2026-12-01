"""
Tarefas de coleta do Mateus Mais (mateusmais.com.br), loja Mix Mateus José Walter (Fortaleza/CE),
a partir dos insumos da planilha FNDE Nordeste
(lista compartilhada em data/insumos_nordeste.py, 74 insumos).

Uma tarefa por insumo e por termo de busca. Como o bot não sabe qual insumo procurou, a
`categoria` da tarefa leva o ID FGV no formato do dropdown da planilha: "FRUTA ## 39". O
`planilha_fgv.py` usa esse ID para ligar o produto ao insumo certo (sem adivinhar pelo nome).

Cada tarefa tem a URL de busca do próprio site (`/produtos/all?query=<termo>&market_ids=<loja>`)
e `palavras_chave` no filtro estrito do scraper: sem acento, palavra inteira, "a+b" exige as
duas, "-x" exclui. A busca do site é aproximada ("banana" traz barra de cereal), então o filtro
é o que decide. Hortifrúti exclui "bandeja" (a planilha manda não coletar bandeja) e
processados (polpa, suco, doce, conserva...). Variedades ficam (manga PALMER, maçã FUJI, banana
PRATA, abóbora CABOTIAN, limão TAHITI, laranja PÊRA/LIMA...), como nas rodadas anteriores.

Sem produto no Mix José Walter em 16/11/2026 (loja só tem a versão processada ou outra variedade):
acerola, alface lisa (só hidropônica/americana/crespa/roxa), cajá-manga, caju, chicória, feijão
guandu, goiaba, laranja lima/pêra (só "Laranja" genérica), maçã fuji (só nacional/importada/verde),
manteiga sem sal (só com sal), salsa fresca, tangerina poncã (só morgote), umbu, xerém de milho e
acém moído (só "carne moída 1ª/2º"). Variedade/espécie não é relaxada (regra das rodadas anteriores).

Outra loja/região = trocar `_LOJA` (ver docstring de scrapers/mateusmais.py).
"""

from urllib.parse import quote

from data.insumos_nordeste import INSUMOS  # lista compartilhada dos mercados do Nordeste

_LOJA = "8d5dfbd5-2150-43ee-b408-329c576550ea"  # Mix Mateus José Walter (Fortaleza/CE)
_BUSCA = "https://mateusmais.com.br/produtos/all?query="

TAREFAS_MATEUSMAIS = [
    {
        "fornecedor": "mateusmais",
        "categoria": f"{categoria} ## {id_fgv}",
        "url": f"{_BUSCA}{quote(termo)}&market_ids={_LOJA}",
        # a planilha manda não coletar bandeja em todos os insumos, menos no óleo (id 44)
        "palavras_chave": palavras_chave
        if id_fgv == 44 or "-bandeja" in palavras_chave
        else [*palavras_chave, "-bandeja"],
    }
    for id_fgv, categoria, termos, palavras_chave in INSUMOS
    for termo in termos
]
