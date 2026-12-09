"""
Scraper para a Delivery Farol (farol.quitandaria.com), loja da rede Quitandaria em Maceió/AL
(Farol; CEP de referência 57086-037).

É o MESMO site/plataforma da Quitandaria (ibecom; ver scrapers/quitandaria.py para todo o
funcionamento: API `api.ibecom.com.br/api_ecommerce/v5/search`, header `x-store-id`, Cloudflare/1015
→ coleta via `fetch` no navegador real, pausa+retry, preço por kg, filtro estrito, etc.). A única
diferença é a loja/região: outra origem e outro `x-store-id`.

- origem (BASE_URL): https://farol.quitandaria.com (o fetch roda nessa origem por CORS/Cloudflare).
- loja: header `x-store-id` = `FAROL_STORE_ID` (padrão 67a266bb727f64f8ed2f6bfe, Delivery Farol/AL).
- O umbu-cajá fresco ("Umbu Caja - 500 gramas") existe nessa loja e é pego pela busca "umbu caja"
  do insumo 104; a "Polpa De Umbu Caja" que também aparece é barrada pelo filtro ("-polpa").
"""

from scrapers.quitandaria import QuitandariaScraper


class FarolScraper(QuitandariaScraper):
    nome_fornecedor = "farol"

    BASE_URL = "https://farol.quitandaria.com"
    STORE_ID_ENV = "FAROL_STORE_ID"
    STORE_ID_PADRAO = "67a266bb727f64f8ed2f6bfe"  # Delivery Farol, Maceió/AL
