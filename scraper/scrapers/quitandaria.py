"""
Scraper para a Quitandaria Delivery (quitandaria.com), loja de Pernambuco (Bairro Novo).
Plataforma: ibecom (front Next.js em quitandaria.com + API JSON em api.ibecom.com.br).

Como o site funciona (confirmado contra o site real em 03/12/2026):
- Tanto quitandaria.com quanto api.ibecom.com.br ficam atrás do Cloudflare. Requisição "crua"
  (urllib/requests) à API é bloqueada com `HTTP 429 - error code: 1015` (anti-bot). Por isso a
  coleta roda DENTRO do navegador real (perfil persistente / Chrome do config): a página fica em
  quitandaria.com e a API é chamada via `fetch` no contexto da página (`page.evaluate`), reusando a
  sessão legítima (TLS + cf_clearance). É o mesmo motivo do Atacadão/Mercantil usarem sessão salva.
  Se o Cloudflare pedir desafio no 1º acesso, rodar `python setup_sessao.py` (quitandaria está lá).
- O 1015 é também um RATE-LIMIT por rajada: disparar muitas buscas seguidas (o coletor tem ~91) faz o
  Cloudflare recusar com 429 por ~1 min. Por isso cada requisição tem uma pausa ANTES
  (PAUSA_ENTRE_REQUISICOES_S, que espaça tarefas e páginas) e um bloqueio é RE-TENTADO com espera
  crescente (BACKOFF_S) em vez de descartar a busca — sem isso, itens de 1 resultado só (ex.: o
  umbu-cajá) somem de forma intermitente quando a busca deles cai num 429.
- Região = LOJA, definida pelo header `x-store-id` (NÃO por CEP nem login). A loja padrão é a
  "Quitandaria Delivery" de Bairro Novo/PE (`QUITANDARIA_STORE_ID`, padrão
  670fe90b42fad7e1143381a6). O `config.CEP` é ignorado. Para outra loja/região da rede: descobrir
  o store id dela no site e passar em `QUITANDARIA_STORE_ID` no `.env`. `definir_cep` só abre a home
  (para ter clearance do Cloudflare e ficar na origem certa do fetch).
- Busca: GET https://api.ibecom.com.br/api_ecommerce/v5/search?search=<termo>&page=N&N=30, com o
  header `x-store-id`. Sem auth (a busca não depende de login). Resposta:
  {"data": [...], "pagination": {"page", "total_pages", "total_count"}, "source"}.
  URL da tarefa = a própria URL de busca do site (https://quitandaria.com/pesquisar?search=<termo>);
  o scraper lê o termo do parâmetro `search`.
- Item (data[]): id (estável, p/ dedupe), item_type ("product"), name, slug, image, unit_type
  ("UNI" ou "KG"), increment_value, price_config {price, cross_combos, ...}, min_price_valid,
  stock {has_available_stock, max_purchase_quantity}, can_sell_by_unit.
- Preço: `price_config.price`. Item indisponível (`stock.has_available_stock` falso) é descartado.
- Por peso (`unit_type == "KG"`): `price` é o preço POR KG (o card mostra "R$ X /kg"); grava-se por
  kg com quantidade 1. Demais (`UNI`): quantidade/unidade do nome.
- Promoção/atacado: na amostra varrida da busca v5 o `price_config` só trouxe `price` e um
  `cross_combos` vazio (sem preço riscado nem atacado). Mas o mesmo backend ibecom expõe, quando há,
  `price_discount.promo_price` (preço atual; `price` vira o cheio) e `promo_wholesale {price,
  min_qtd_to_apply}` (atacado) — ver scrapers/supervi.py. O scraper lê os três por segurança: se
  vierem, grava promo/atacado; senão, só o preço final.
- Link do produto: https://quitandaria.com/p/<slug>.
- A busca é aproximada ("cebola" traz salgadinho e amendoim), então o filtro por `palavras_chave` é
  obrigatório. Mesmo filtro estrito do CasaAurora/Mateus Mais (sem acento, palavra inteira, "a+b"
  exige as duas, "-x" exclui). O token "@avulso" (só Mateus Mais) é descartado.
"""

import logging
import os
import random
import time
from typing import Optional
from urllib.parse import parse_qs, urlencode, urlparse

import config as config
from database import Produto
from scrapers.base import BaseScraper
from scrapers.casaaurora import CasaAuroraScraper
from utils.parsers import extrair_marca, extrair_quantidade_e_unidade

logger = logging.getLogger(__name__)

API_SEARCH = "https://api.ibecom.com.br/api_ecommerce/v5/search"
ITENS_POR_PAGINA = 30  # mesmo N que o site usa
MAX_PAGINAS_SEGURANCA = 15
# Pausa aplicada ANTES de cada requisição (espaça também as tarefas entre si, não só as páginas):
# o Cloudflare da API é sensível a rajadas (erro 1015), e o coletor dispara ~91 buscas em sequência.
# Ritmo propositalmente lento (bot ~1x/dia): num IP "limpo" sobra folga; num IP já penalizado, ainda
# dá chance de passar sem reacender o 1015. Dá ~10-15 min de coleta — aceitável.
PAUSA_ENTRE_REQUISICOES_S = (4.0, 8.0)
# Em bloqueio (1015/429/403/503) não desiste: espera e tenta de novo (a penalidade do 1015 pode durar
# bem mais que 1 min quando o IP está "quente", por isso os últimos degraus são longos). Degraus
# alongados (até 5 min no fim, ~12 min somados) para aguentar o rate-limit no meio da rodada e garantir
# que itens de 1 resultado só (ex.: o umbu-cajá) não se percam num 429 — ver data/tarefas/farol.py.
BACKOFF_S = (30, 60, 120, 240, 300)
STATUS_BLOQUEIO = (403, 429, 503)  # Cloudflare / rate-limit
TOKEN_AVULSO = "@avulso"

# fetch da API feito no contexto da página (passa pelo Cloudflare com a sessão real).
_JS_BUSCAR = """
async ({url, storeId}) => {
    try {
        const r = await fetch(url, {
            headers: {'x-store-id': storeId, 'Accept': 'application/json'},
            credentials: 'include',
        });
        if (!r.ok) return {__erro: r.status};
        return await r.json();
    } catch (e) { return {__erro: String(e)}; }
}
"""


class QuitandariaScraper(BaseScraper):
    nome_fornecedor = "quitandaria"

    # Sobrescritos por outras lojas da mesma rede/plataforma (ver scrapers/farol.py).
    BASE_URL = "https://quitandaria.com"
    STORE_ID_ENV = "QUITANDARIA_STORE_ID"
    STORE_ID_PADRAO = "670fe90b42fad7e1143381a6"  # Quitandaria Delivery, Bairro Novo/PE

    @classmethod
    def _store_id(cls) -> str:
        return os.environ.get(cls.STORE_ID_ENV, cls.STORE_ID_PADRAO)

    @staticmethod
    def _termo_da_url(url: str) -> str:
        return (parse_qs(urlparse(url).query).get("search") or [""])[0].strip()

    @classmethod
    def _produto_da_api(cls, item: dict, categoria: str) -> Optional[Produto]:
        nome = (item.get("name") or "").strip()
        if not nome:
            return None
        estoque = item.get("stock") or {}
        if estoque.get("has_available_stock") is False:
            return None

        cfg = item.get("price_config") or {}
        normal = cfg.get("price")
        promo = (cfg.get("price_discount") or {}).get("promo_price")
        preco = promo or normal
        if not preco or float(preco) <= 0:
            return None

        preco_original = desconto = None
        if promo and normal and normal > promo:
            preco_original = round(float(normal), 2)
            desconto = f"-{round((1 - promo / normal) * 100)}%"

        atacado = cfg.get("promo_wholesale") or {}
        preco_atacado = atacado.get("price")
        qtd_minima = atacado.get("min_qtd_to_apply")

        if (item.get("unit_type") or "").upper() == "KG":
            quantidade, unidade = 1.0, "kg"  # `price` já é por kg
        else:
            quantidade, unidade = extrair_quantidade_e_unidade(nome)

        slug = item.get("slug")
        return Produto(
            fornecedor=cls.nome_fornecedor,
            categoria=categoria,
            nome=nome,
            marca=extrair_marca(nome),
            preco=round(float(preco), 2),
            quantidade=quantidade,
            unidade=unidade,
            preco_atacado=float(preco_atacado) if preco_atacado else None,
            qtd_minima_atacado=int(qtd_minima) if qtd_minima else None,
            desconto=desconto,
            preco_original=preco_original,
            url_produto=f"{cls.BASE_URL}/p/{slug}" if slug else None,
        )

    def _buscar_pagina(self, termo: str, pagina: int) -> dict:
        url = f"{API_SEARCH}?{urlencode({'search': termo, 'page': pagina, 'N': ITENS_POR_PAGINA})}"
        return self.page.evaluate(
            _JS_BUSCAR, {"url": url, "storeId": self._store_id()}
        )

    def _buscar_com_retry(self, termo: str, pagina: int) -> dict:
        """Como o _buscar_pagina, mas espera e repete em bloqueio do Cloudflare (1015/429/...)."""
        dados = {}
        for tentativa in range(len(BACKOFF_S) + 1):
            time.sleep(random.uniform(*PAUSA_ENTRE_REQUISICOES_S))
            dados = self._buscar_pagina(termo, pagina)
            erro = dados.get("__erro") if isinstance(dados, dict) else "resposta inesperada"
            if erro is None:
                return dados
            if erro not in STATUS_BLOQUEIO or tentativa == len(BACKOFF_S):
                return dados  # erro que não é bloqueio, ou acabaram as tentativas
            espera = BACKOFF_S[tentativa]
            logger.warning(
                "Quitandaria: bloqueio (%s) em '%s' p%d; aguardando %ds e tentando de novo.",
                erro, termo, pagina, espera,
            )
            time.sleep(espera)
        return dados

    def definir_cep(self, cep: str) -> None:
        """A loja vem do header x-store-id; aqui só garantimos a sessão (Cloudflare) e a origem."""
        loja = self._store_id()
        try:
            self.page.goto(self.BASE_URL + "/", timeout=config.NAV_TIMEOUT_MS)
            self.page.wait_for_load_state("networkidle", timeout=30000)
            logger.info("Quitandaria: sessão aberta (%s, store_id %s).", self.BASE_URL, loja)
        except Exception:
            logger.exception("Quitandaria: falha ao abrir a home (sessão/Cloudflare).")

    def extrair_produtos_da_pagina(
        self, categoria: str, url: str, palavras_chave: Optional[list[str]] = None
    ) -> list[Produto]:
        termo = self._termo_da_url(url)
        logger.info("Coletando '%s' (busca '%s') (Quitandaria)", categoria, termo)
        produtos: list[Produto] = []
        vistos: set[str] = set()
        sem_preco = 0
        achados = 0
        palavras_chave = [p for p in (palavras_chave or []) if p != TOKEN_AVULSO]
        if not termo:
            logger.error("Quitandaria: URL de tarefa sem `search=<termo>`: %s", url)
            return produtos

        # O fetch precisa rodar na origem do site (CORS + Cloudflare).
        if not (self.page.url or "").startswith(self.BASE_URL):
            try:
                self.page.goto(self.BASE_URL + "/", timeout=config.NAV_TIMEOUT_MS)
                self.page.wait_for_load_state("networkidle", timeout=30000)
            except Exception:
                logger.exception("Quitandaria: não consegui voltar à origem para a busca.")
                return produtos

        try:
            pagina, total_paginas = 1, 1
            while pagina <= min(total_paginas, MAX_PAGINAS_SEGURANCA):
                dados = self._buscar_com_retry(termo, pagina)
                erro = dados.get("__erro") if isinstance(dados, dict) else "resposta inesperada"
                if erro is not None:
                    nivel = "bloqueio" if erro in STATUS_BLOQUEIO else "erro"
                    logger.error("Quitandaria: %s na busca '%s' (%s).", nivel, termo, erro)
                    break

                itens = dados.get("data") or []
                achados += len(itens)
                for item in itens:
                    id_item = item.get("id")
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

                total_paginas = int((dados.get("pagination") or {}).get("total_pages") or 1)
                pagina += 1
        except Exception:
            logger.exception("Erro ao processar '%s' (Quitandaria)", categoria)

        logger.info(
            "Quitandaria '%s': %d produtos (busca '%s'; %d achados, %d sem preço/indisponíveis).",
            categoria,
            len(produtos),
            termo,
            achados,
            sem_preco,
        )
        return produtos
