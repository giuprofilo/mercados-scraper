"""
Scraper para o Mercantil Rodrigues, loja de Aracaju/SE, com retirada na loja.

Como o site funciona (confirmado contra o site real em 02/12/2026):
- mercantilrodrigues.com.br redireciona para mercantilatacado.com.br: é o mesmo site VTEX do
  `mercantilatacado` (busca, `__STATE__`, atacado e paginação: ver scrapers/mercantilatacado.py).
  A única diferença daqui é a região: retirada na loja em vez de entrega por CEP.
- Modal "Como deseja receber suas compras?" -> "Retire em Loja" -> nome da loja -> "Confirmar".
  Depois o cabeçalho mostra "Retirar em loja: <loja>". Lojas: "Mercantil Aracaju" (vendedor b806),
  "Mercantil Feira de Santana - Kalilândia", "Mercantil Lauro de Freitas",
  "Mercantil Salvador - Calçada", "Mercantil Salvador - San Martin".
- Loja = `MERCANTIL_LOJA` no `.env` (padrão "Mercantil Aracaju"); o `config.CEP` é ignorado.
"""

import logging
import os

import config as config
from scrapers.mercantilatacado import BASE_URL, MercantilAtacadoScraper

logger = logging.getLogger(__name__)

LOJA_PADRAO = "Mercantil Aracaju"


class MercantilRodriguesScraper(MercantilAtacadoScraper):
    nome_fornecedor = "mercantilrodrigues"

    def _loja_confirmada(self, loja: str) -> bool:
        texto = self.page.locator("body").inner_text(timeout=5000)
        return f"Retirar em loja: {loja}" in " ".join(texto.split())

    def definir_cep(self, cep: str) -> None:
        loja = os.environ.get("MERCANTIL_LOJA", LOJA_PADRAO)
        try:
            self.page.goto(BASE_URL + "/", timeout=config.NAV_TIMEOUT_MS)
            self.page.wait_for_load_state("networkidle", timeout=30000)
            if self._loja_confirmada(loja):
                logger.info("Mercantil Rodrigues: retirada já definida em %s.", loja)
                return

            try:
                self.page.get_by_text("Rejeitar todos", exact=True).first.click(
                    timeout=3000
                )
            except Exception:
                pass

            self._abrir_modal_de_entrega()
            self.page.get_by_text("Retire em Loja").locator("visible=true").last.click(
                timeout=8000
            )
            self.page.get_by_text(loja, exact=True).locator("visible=true").first.click(
                timeout=10000
            )
            self.page.get_by_text("Confirmar", exact=True).locator(
                "visible=true"
            ).first.click(timeout=8000)
            self.page.wait_for_timeout(6000)

            self.page.goto(BASE_URL + "/", timeout=config.NAV_TIMEOUT_MS)
            self.page.wait_for_load_state("networkidle", timeout=30000)
            if self._loja_confirmada(loja):
                logger.info("Mercantil Rodrigues: retirada definida em %s.", loja)
            else:
                logger.error(
                    "Mercantil Rodrigues: não consegui confirmar a retirada em %s.", loja
                )
        except Exception:
            logger.exception("Mercantil Rodrigues: falha ao selecionar a loja %s.", loja)
