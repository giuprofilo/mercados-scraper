"""
Scraper para o Mercantil Atacado (mercantilatacado.com.br), lojas de Sergipe e Bahia.
Plataforma: VTEX IO (store-framework, React com SSR).

Como o site funciona (confirmado contra o site real em 25/11/2026):
- Região = CEP de entrega. Sem região a busca devolve "nenhum resultado". Modal "Como deseja receber
  suas compras?" -> "Entrega em casa" -> campo `Digite seu CEP` -> botão `Verificar`. O CEP define o
  vendedor/loja (cookie `vtex_segment.regionId` = base64("SW#<seller>")): 49015-000 (Aracaju) =
  `mercantilatacadob806`; 40460-000 (Salvador, loja Av. Jequitaia) = `b801`; 44001-000 (Feira de
  Santana) = `b802`. Depois de definido, o cabeçalho mostra "Receber em casa: <CEP>".
- `definir_cep` ignora o `config.CEP` (é de outra região) e usa `MERCANTIL_CEP` do `.env`
  (padrão 49015-000, Aracaju). Para coletar Salvador: `MERCANTIL_CEP=40460-000`. Pula o modal se o
  perfil persistente já estiver nesse CEP. Exige Chrome real (`config.NAVEGADOR_CANAL = "chrome"`);
  com o Chromium do Playwright o `Verificar` ficou girando (a API de sessão devolvia 502).
- A API pública `/api/catalog_system/pub/products/search` IGNORA a região (preço do vendedor `1`,
  diferente do regional): não usar.
- Busca: `https://www.mercantilatacado.com.br/<termo>?_q=<termo>&map=ft&page=N` (24 por página,
  `hideUnavailableItems`: indisponíveis nem aparecem). `/s?q=` NÃO filtra (devolve o catálogo todo).
- Dados dos produtos: Apollo cache em `<template data-varname="__STATE__"><script>` (JSON):
  `ROOT_QUERY.productSearch(...)` -> `products` (ordem da página) e `recordsFiltered` (total);
  cada `Product:sp-<id>` -> `items(...)` -> `sellers` -> `commertialOffer.Price` e
  `priceRange.sellingPrice/listPrice.lowPrice`. Já vem com o preço da região.
- Por peso (`measurementUnit == "kg"`, `unitMultiplier` = peso aproximado da peça): `Price` é o preço
  por kg (o card mostra "180g aprox.•R$ 1,99/kg" e o valor da peça em destaque, que NÃO é o preço
  do kg). Grava-se o preço por kg com quantidade 1 kg.
- Atacado ("R$ 4,35 a partir da 3ª un.") só existe no DOM, `div[class*=WholesaleInfo]` do card; os
  cards ficam sem renderizar até rolar a página (8 de 24 de início), por isso a rolagem antes do parse.
  Card = `div[class*=galleryItem]` com `data-af-product-id` (= `productId` do estado).
- Promoção: `listPrice` > `sellingPrice` -> preço cheio + desconto.
- Link: `https://www.mercantilatacado.com.br/<linkText>/p`.
- Filtro de nomes: o estrito do Casa Aurora (`CasaAuroraScraper._nome_confere`).
"""

import json
import logging
import math
import os
import re
from typing import Optional

from bs4 import BeautifulSoup

import config as config
from database import Produto
from scrapers.base import BaseScraper
from scrapers.casaaurora import CasaAuroraScraper
from utils.parsers import extrair_marca, extrair_quantidade_e_unidade

logger = logging.getLogger(__name__)

BASE_URL = "https://www.mercantilatacado.com.br"
CEP_PADRAO = "49015-000"  # Aracaju/SE (vendedor b806)
ITENS_POR_PAGINA = 24
MAX_PAGINAS_SEGURANCA = 10
MAX_ROLAGENS = 15

_RE_ESTADO = re.compile(
    r'<template data-type="json" data-varname="__STATE__">\s*<script>(.*?)</script>',
    re.S,
)
_RE_ATACADO = re.compile(r"R\$\s*([\d.]+,\d{2})\s*a partir da\s*(\d+)")


class MercantilAtacadoScraper(BaseScraper):
    nome_fornecedor = "mercantilatacado"

    SEL_CARD_PRODUTO = "div[class*='galleryItem']"
    SEL_ATACADO = "[class*='WholesaleInfo']"
    SEL_CABECALHO_CEP = "text=Receber em casa"

    # ------------------------------------------------------------------ região
    @staticmethod
    def _cep_alvo() -> str:
        return os.environ.get("MERCANTIL_CEP", CEP_PADRAO)

    def _cep_do_cabecalho(self) -> Optional[str]:
        try:
            texto = self.page.locator("header, body").first.inner_text(timeout=5000)
        except Exception:
            return None
        m = re.search(r"Receber em casa:\s*(\d{5}-?\d{3})", texto)
        return m.group(1) if m else None

    def _abrir_modal_de_entrega(self) -> None:
        # Com região já definida (entrega ou retirada) o cabeçalho troca o convite por "Alterar".
        alterar = self.page.get_by_text("Alterar", exact=True).locator("visible=true")
        if alterar.count():
            alterar.first.click(timeout=8000)
        else:
            self.page.get_by_text("Como deseja receber suas compras?").first.click(
                timeout=10000
            )
        self.page.wait_for_timeout(1200)

    def definir_cep(self, cep: str) -> None:
        alvo = self._cep_alvo()
        alvo_digitos = re.sub(r"\D", "", alvo)
        try:
            self.page.goto(BASE_URL + "/", timeout=config.NAV_TIMEOUT_MS)
            self.page.wait_for_load_state("networkidle", timeout=30000)
            atual = self._cep_do_cabecalho()
            if atual and re.sub(r"\D", "", atual) == alvo_digitos:
                logger.info("Mercantil Atacado: região já definida (CEP %s).", atual)
                return

            try:
                self.page.get_by_text("Rejeitar todos", exact=True).first.click(
                    timeout=3000
                )
            except Exception:
                pass

            self._abrir_modal_de_entrega()
            self.page.get_by_text("Entrega em casa").first.click(timeout=8000)
            self.page.wait_for_timeout(2000)
            self.page.get_by_placeholder("Digite seu CEP").fill(alvo)
            self.page.get_by_text("Verificar", exact=True).first.click()
            self.page.wait_for_timeout(6000)

            self.page.goto(BASE_URL + "/", timeout=config.NAV_TIMEOUT_MS)
            self.page.wait_for_load_state("networkidle", timeout=30000)
            confirmado = self._cep_do_cabecalho()
            if confirmado and re.sub(r"\D", "", confirmado) == alvo_digitos:
                logger.info("Mercantil Atacado: CEP definido: %s.", confirmado)
            else:
                logger.error(
                    "Mercantil Atacado: não consegui confirmar o CEP %s (cabeçalho: %s). "
                    "Sem região o site não lista produtos.",
                    alvo,
                    confirmado,
                )
        except Exception:
            logger.exception("Mercantil Atacado: falha ao definir o CEP %s.", alvo)

    # ------------------------------------------------------------------ dados
    @staticmethod
    def _ler_estado(html: str) -> dict:
        m = _RE_ESTADO.search(html)
        return json.loads(m.group(1)) if m else {}

    @staticmethod
    def _ref(estado: dict, valor):
        """Segue uma referência `{"type": "id", "id": ...}` do cache Apollo."""
        if isinstance(valor, dict) and valor.get("type") == "id":
            return estado.get(valor["id"], {})
        return valor

    def _busca_do_estado(self, estado: dict) -> tuple[list[str], int]:
        """(ids `Product:sp-N` da página na ordem do site, total de resultados)."""
        raiz = estado.get("ROOT_QUERY", {})
        for chave, valor in raiz.items():
            if not chave.startswith("productSearch("):
                continue
            busca = self._ref(estado, valor)
            ids = [
                p["id"]
                for p in busca.get("products", [])
                if isinstance(p, dict) and p.get("id")
            ]
            return ids, int(busca.get("recordsFiltered") or 0)
        return [], 0

    def _dados_do_produto(self, estado: dict, chave: str) -> Optional[dict]:
        produto = estado.get(chave)
        if not produto:
            return None
        itens = next(
            (v for k, v in produto.items() if k.startswith("items(") and v), None
        )
        if not itens:
            return None
        item = self._ref(estado, itens[0])
        vendedores = item.get("sellers") or []
        if not vendedores:
            return None
        vendedor = self._ref(estado, vendedores[0])
        oferta = self._ref(estado, vendedor.get("commertialOffer"))
        faixa = self._ref(estado, produto.get("priceRange"))
        venda = self._ref(estado, faixa.get("sellingPrice")) if faixa else {}
        cheio = self._ref(estado, faixa.get("listPrice")) if faixa else {}
        preco = venda.get("lowPrice") or oferta.get("Price")
        if not preco or float(preco) <= 0 or not oferta.get("AvailableQuantity"):
            return None
        return {
            "id": str(produto.get("productId")),
            "nome": produto.get("productName"),
            "link": produto.get("link"),
            "preco": round(float(preco), 2),
            "preco_cheio": round(float(cheio.get("lowPrice") or 0), 2),
            "por_peso": (item.get("measurementUnit") or "").lower() == "kg",
        }

    @staticmethod
    def _atacado_dos_cards(soup: BeautifulSoup) -> dict[str, tuple[float, int]]:
        """productId -> (preço atacado, quantidade mínima), lido do DOM do card."""
        resultado = {}
        for card in soup.select(MercantilAtacadoScraper.SEL_CARD_PRODUTO):
            pid = card.get("data-af-product-id")
            bloco = card.select_one(MercantilAtacadoScraper.SEL_ATACADO)
            if not pid or not bloco:
                continue
            m = _RE_ATACADO.search(bloco.get_text("", strip=True))
            if m:
                resultado[pid] = (
                    float(m.group(1).replace(".", "").replace(",", ".")),
                    int(m.group(2)),
                )
        return resultado

    def _rolar_ate_renderizar(self) -> None:
        anterior = -1
        for _ in range(MAX_ROLAGENS):
            atual = self.page.locator(self.SEL_CARD_PRODUTO).count()
            if atual == anterior:
                break
            anterior = atual
            self.page.mouse.wheel(0, 1500)
            self.page.wait_for_timeout(600)

    def _tirar_print(self, produto_id: str, nome: str) -> Optional[str]:
        if not getattr(config, "SALVAR_PRINTS_ITENS", False):
            return None
        try:
            os.makedirs(config.PRINTS_DIR, exist_ok=True)
            seguro = re.sub(r'[\\/*?:"<>|]', "", nome).replace(" ", "_")[:60]
            caminho = os.path.join(
                config.PRINTS_DIR, f"mercantilatacado_{produto_id}_{seguro}.png"
            )
            card = self.page.locator(
                f"{self.SEL_CARD_PRODUTO}[data-af-product-id='{produto_id}']"
            ).first
            card.evaluate(
                "el => el.scrollIntoView({block: 'center', inline: 'center'})"
            )
            self.page.wait_for_timeout(100)
            card.screenshot(path=caminho)
            return caminho
        except Exception as e:
            logger.warning("Falha ao tirar print de '%s': %s", nome, e)
            return None

    def _salvar_debug_pagina_vazia(self, categoria: str) -> None:
        try:
            os.makedirs(os.path.join(config.BASE_DIR, "logs"), exist_ok=True)
            nome = categoria.replace(" ", "_").replace(",", "").replace("/", "-")
            caminho = os.path.join(config.BASE_DIR, "logs", f"debug_vazio_{nome}.html")
            with open(caminho, "w", encoding="utf-8") as f:
                f.write(self.page.content())
            logger.warning("0 produtos em '%s'. HTML salvo em %s", categoria, caminho)
        except Exception:
            logger.exception("Falha ao salvar o HTML de debug de '%s'.", categoria)

    # ------------------------------------------------------------------ coleta
    def extrair_produtos_da_pagina(
        self, categoria: str, url: str, palavras_chave: Optional[list[str]] = None
    ) -> list[Produto]:
        logger.info("Coletando categoria '%s' -> %s", categoria, url)
        produtos: list[Produto] = []
        vistos: set[str] = set()
        sem_preco = 0
        achados_na_busca = 0

        try:
            for pagina in range(1, MAX_PAGINAS_SEGURANCA + 1):
                separador = "&" if "?" in url else "?"
                url_pagina = f"{url}{separador}page={pagina}" if pagina > 1 else url
                self.page.goto(url_pagina, timeout=config.NAV_TIMEOUT_MS)
                self.page.wait_for_load_state("networkidle", timeout=30000)
                self.page.wait_for_timeout(1500)
                self._rolar_ate_renderizar()

                html = self.page.content()
                estado = self._ler_estado(html)
                chaves, total = self._busca_do_estado(estado)
                if not chaves:
                    break
                achados_na_busca += len(chaves)
                atacado = self._atacado_dos_cards(BeautifulSoup(html, "html.parser"))

                for chave in chaves:
                    dados = self._dados_do_produto(estado, chave)
                    if not dados or not dados["nome"]:
                        sem_preco += 1
                        continue
                    if dados["id"] in vistos:
                        continue
                    vistos.add(dados["id"])
                    nome = dados["nome"]
                    if palavras_chave and not CasaAuroraScraper._nome_confere(
                        nome, palavras_chave
                    ):
                        continue

                    preco = dados["preco"]
                    cheio = dados["preco_cheio"]
                    original = cheio if cheio > preco else None
                    desconto = (
                        f"-{round((1 - preco / original) * 100)}%" if original else None
                    )
                    if dados["por_peso"]:
                        quantidade, unidade = 1.0, "kg"
                    else:
                        quantidade, unidade = extrair_quantidade_e_unidade(nome)
                    preco_atacado, qtd_minima = atacado.get(dados["id"], (None, None))
                    if preco_atacado is not None and preco_atacado >= preco:
                        preco_atacado, qtd_minima = None, None

                    link = dados["link"] or ""
                    produtos.append(
                        Produto(
                            fornecedor=self.nome_fornecedor,
                            categoria=categoria,
                            nome=nome,
                            marca=extrair_marca(nome),
                            preco=preco,
                            quantidade=quantidade,
                            unidade=unidade,
                            preco_atacado=preco_atacado,
                            qtd_minima_atacado=qtd_minima,
                            desconto=desconto,
                            preco_original=original,
                            url_produto=link
                            if link.startswith("http")
                            else f"{BASE_URL}{link}",
                            imagem_print=self._tirar_print(dados["id"], nome),
                        )
                    )

                if pagina >= math.ceil(total / ITENS_POR_PAGINA):
                    break
        except Exception:
            logger.exception("Erro ao processar categoria '%s' (Mercantil Atacado)", categoria)

        logger.info(
            "Mercantil Atacado '%s': %d extraídos de %d na busca, %d sem preço/indisponíveis.",
            categoria,
            len(produtos),
            achados_na_busca,
            sem_preco,
        )
        if not produtos and achados_na_busca == 0:
            self._salvar_debug_pagina_vazia(categoria)
        return produtos
