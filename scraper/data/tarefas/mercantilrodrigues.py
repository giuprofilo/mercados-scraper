"""
Tarefas de coleta do Mercantil Rodrigues (loja de Aracaju/SE, retirada na loja).

É o mesmo site do Mercantil Atacado: reaproveita as tarefas dele (derivadas de atacadao_nordeste.py,
com os ajustes de nomes do site), trocando o fornecedor e excluindo os falsos positivos vistos na
coleta real de 02/12/2026.
"""

from data.tarefas.mercantilatacado import TAREFAS_MERCANTILATACADO

# ID FGV -> exclusões extras ("Chicle Fini Melancia", "Limpa Limo Mr Musculo"...).
_EXCLUIR = {
    81: ["-pao"],
    86: ["-extrato", "-granulado", "-yokitos"],
    126: ["-drops", "-chicle", "-goma"],
    186: ["-extrato"],
    215: ["-limpa"],
    232: ["-fettuccine", "-macarrao"],
}

TAREFAS_MERCANTILRODRIGUES = [
    {
        **t,
        "fornecedor": "mercantilrodrigues",
        "palavras_chave": [
            *t["palavras_chave"],
            *_EXCLUIR.get(int(t["categoria"].rsplit("## ", 1)[1]), []),
        ],
    }
    for t in TAREFAS_MERCANTILATACADO
]
