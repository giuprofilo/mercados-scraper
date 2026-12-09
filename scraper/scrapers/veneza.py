"""
Scraper para a Distribuidora Veneza (distribuidoraveneza.com.br), distribuidora/importadora de
alimentos (feijões, grãos, farináceos, castanhas, açúcares, temperos; vende em pacote 5kg e saca
25/30kg). Loja de SP; atende o Brasil.

Plataforma: Webstore (lojaswebstore.com.br / plataformawebstore.com.br), front próprio + API-proxy no
mesmo domínio. Fica atrás do Cloudflare, mas (ao contrário do ibecom da Quitandaria) responde a
requisição "crua": `curl`/urllib na home deu 200, então a coleta é 100% via API, SEM navegador.

Como o site funciona (confirmado contra o site real em 03/12/2026):
- Busca: GET https://distribuidoraveneza.com.br/api/proxy/product/list?lv_id=24534&source=search&
  q=<termo>&page=N (24 por página). `lv_id` = a loja (VENEZA_LV_ID, padrão 24534). Sem login.
  Resposta: {result, total_records, records_per_page, current_page, records:[...], ...}.
  A URL da tarefa é a busca do site (https://distribuidoraveneza.com.br/busca?s=<termo>); o scraper
  lê o termo do parâmetro `s`.
- Item (records[]): id (estável, p/ dedupe), sku, name ("Feijão Andu Baiano - 30Kg - Saca"), slug,
  url ("/feijao-andu-baiano-30kg-saca"), available/can_purchase/stock (disponibilidade),
  manufacturer{name}, prices{visible, on_request, regular, promotional, pix_discount, ...},
  quantity{min, package}.
- Preço: `prices.regular`. Se `prices.promotional` < regular, é promoção (regular = cheio). Item com
  `prices.visible` falso ou `on_request` verdadeiro (preço sob consulta) é descartado, assim como
  indisponível (`available`/`can_purchase` falso). O `pix_discount` (3%) é ignorado (não é o de
  prateleira), igual à regra do Gimba.
- Quantidade/unidade: do NOME (o peso vem no nome: "30Kg", "5Kg", "500g"); não há venda por peso
  (preço por kg) aqui — é sempre a embalagem fechada.
- Link do produto: https://distribuidoraveneza.com.br + url (ou /<slug>).
- A busca é aproximada → filtro estrito de `palavras_chave` (como Casa Aurora/Mateus Mais: sem acento,
  palavra inteira, "a+b" exige as duas, "-x" exclui). Token "@avulso" (só Mateus Mais) é descartado.
- Catálogo é de secos: muitos insumos do Nordeste (hortifrúti, carne fresca) não existem aqui e saem
  0 produtos — normal. O Feijão Andu (guandu, insumo 307) existe: busca "andu".
"""

import json
import logging
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

from database import Produto
from scrapers.base import BaseScraper
from scrapers.casaaurora import CasaAuroraScraper
from setup_sessao import USER_AGENT
from utils.parsers import extrair_marca, extrair_quantidade_e_unidade

logger = logging.getLogger(__name__)

BASE_URL = "https://distribuidoraveneza.com.br"
API_URL = f"{BASE_URL}/api/proxy/product/list"
LV_ID_PADRAO = "24534"  # loja Distribuidora Veneza
ITENS_POR_PAGINA = 24
MAX_PAGINAS_SEGURANCA = 30
PAUSA_ENTRE_PAGINAS_S = (0.6, 1.6)
STATUS_BLOQUEIO = (403, 429, 503)
TOKEN_AVULSO = "@avulso"


class VenezaScraper(BaseScraper):
    nome_fornecedor = "veneza"

    @staticmethod
    def _lv_id() -> str:
        return os.environ.get("VENEZA_LV_ID", LV_ID_PADRAO)

    @staticmethod
    def _termo_da_url(url: str) -> str:
        return (urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("s") or [""])[0].strip()

    @staticmethod
    def _produto_da_api(item: dict, categoria: str) -> Optional[Produto]:
        nome = (item.get("name") or "").strip()
        if not nome:
            return None
        if item.get("available") is False or item.get("can_purchase") is False:
            return None

        precos = item.get("prices") or {}
        if precos.get("visible") is False or precos.get("on_request") is True:
            return None  # preço sob consulta
        regular = precos.get("regular")
        promo = precos.get("promotional")
        preco = promo or regular
        if not preco or float(preco) <= 0:
            return None

        preco_original = desconto = None
        if promo and regular and regular > promo:
            preco_original = round(float(regular), 2)
            desconto = f"-{round((1 - promo / regular) * 100)}%"

        quantidade, unidade = extrair_quantidade_e_unidade(nome)
        fabricante = (item.get("manufacturer") or {}).get("name")
        caminho = item.get("url") or (f"/{item['slug']}" if item.get("slug") else None)
        return Produto(
            fornecedor=VenezaScraper.nome_fornecedor,
            categoria=categoria,
            nome=nome,
            marca=fabricante or extrair_marca(nome),
            preco=round(float(preco), 2),
            quantidade=quantidade,
            unidade=unidade,
            desconto=desconto,
            preco_original=preco_original,
            url_produto=f"{BASE_URL}{caminho}" if caminho else None,
        )

    @staticmethod
    def _buscar_pagina(termo: str, pagina: int) -> dict:
        query = urllib.parse.urlencode(
            {"lv_id": VenezaScraper._lv_id(), "source": "search", "q": termo, "page": pagina}
        )
        headers = {
            "Accept": "application/json",
            "Accept-Language": "pt-BR,pt;q=0.9,en-US;q=0.8,en;q=0.7",
            "Origin": BASE_URL,
            "Referer": f"{BASE_URL}/busca?s={urllib.parse.quote(termo)}",
            "User-Agent": USER_AGENT,
        }
        req = urllib.request.Request(f"{API_URL}?{query}", headers=headers)
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)

    def definir_cep(self, cep: str) -> None:
        logger.info("Veneza: loja no lv_id da API (%s); sem CEP/login — nada a definir.", self._lv_id())

    def extrair_produtos_da_pagina(
        self, categoria: str, url: str, palavras_chave: Optional[list[str]] = None
    ) -> list[Produto]:
        termo = self._termo_da_url(url)
        logger.info("Coletando '%s' (busca '%s') (Veneza)", categoria, termo)
        produtos: list[Produto] = []
        vistos: set[str] = set()
        sem_preco = 0
        achados = 0
        palavras_chave = [p for p in (palavras_chave or []) if p != TOKEN_AVULSO]
        if not termo:
            logger.error("Veneza: URL de tarefa sem `s=<termo>`: %s", url)
            return produtos

        try:
            pagina, total_paginas = 1, 1
            while pagina <= min(total_paginas, MAX_PAGINAS_SEGURANCA):
                try:
                    dados = self._buscar_pagina(termo, pagina)
                except urllib.error.HTTPError as e:
                    nivel = "bloqueio" if e.code in STATUS_BLOQUEIO else "erro"
                    logger.error("Veneza: HTTP %d (%s) em '%s'.", e.code, nivel, termo)
                    break
                except (urllib.error.URLError, TimeoutError, ValueError) as e:
                    logger.error("Veneza: falha em '%s': %s", termo, e)
                    break

                registros = dados.get("records") or []
                achados += len(registros)
                for item in registros:
                    id_item = str(item.get("id") or item.get("sku") or "")
                    if id_item in vistos:
                        continue
                    vistos.add(id_item)
                    produto = self._produto_da_api(item, categoria)
                    if produto is None:
                        sem_preco += 1
                        continue
                    if palavras_chave and not CasaAuroraScraper._nome_confere(
                        produto.nome, palavras_chave
                    ):
                        continue
                    produtos.append(produto)

                total = int(dados.get("total_records") or 0)
                por_pagina = int(dados.get("records_per_page") or ITENS_POR_PAGINA)
                total_paginas = max(1, -(-total // por_pagina))  # ceil
                pagina += 1
                if pagina <= min(total_paginas, MAX_PAGINAS_SEGURANCA):
                    time.sleep(random.uniform(*PAUSA_ENTRE_PAGINAS_S))
        except Exception:
            logger.exception("Erro ao processar '%s' (Veneza)", categoria)

        logger.info(
            "Veneza '%s': %d produtos (busca '%s'; %d achados, %d sem preço/indisponíveis).",
            categoria, len(produtos), termo, achados, sem_preco,
        )
        return produtos
