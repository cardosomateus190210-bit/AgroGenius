"""
ceasa_scraper.py
----------------

Busca cotações de produtos do CEASA Juazeiro/Cariri.

Os dados retornados são normalizados para o formato:

[
    {
        "produto": "MILHO",
        "unidade": "Sc (60kg)",
        "preco_min": 100.00,
        "preco_max": 100.00,
        "preco_medio": 100.00,
        "preco_kg": 1.67,
        "tendencia": "ESTÁVEL",
        "fonte": "CEASA Juazeiro / Cariri",
        "coletado_em": "2026-08-26 14:00:00"
    }
]

IMPORTANTE:
- Use cache para evitar requisições desnecessárias.
- O site pode alterar o layout futuramente.
- Confira os Termos de Uso e robots.txt do site antes de colocar
  o scraper em produção.
"""

import re
import time
import json
import logging
from io import BytesIO
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup


# ============================================================
# CONFIGURAÇÃO
# ============================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

log = logging.getLogger("ceasa_scraper")


HEADERS = {
    "User-Agent": (
        "AgroGeniusBot/1.0 "
        "(coleta de precos publicos; contato@agrogenius.com.br)"
    )
}


CACHE_DIR = Path(__file__).resolve().parents[2] / "cache_precos"
CACHE_DIR.mkdir(exist_ok=True)

# O cache dura 1 hora
CACHE_TTL_SECONDS = 60 * 60


# ============================================================
# FONTES
# ============================================================

CEASA_SOURCES = {

    "cariri": {
        "nome": "CEASA Juazeiro / Cariri",
        "url": "https://www.ceasajuazeiro.com.br/?tela=cotacoes",
    },
    "tiangua": {
        "nome": "CEASA Tianguá",
        "url": "https://files.ceasa-ce.com.br/unsima/boletim_diario/tiangua/hortalicas_tia.pdf",
        "tipo": "pdf",
    },

}


# ============================================================
# MODELO DOS DADOS
# ============================================================

@dataclass
class ItemPreco:
    produto: str

    unidade: Optional[str] = None

    preco_min: Optional[float] = None

    preco_max: Optional[float] = None

    preco_medio: Optional[float] = None

    preco_kg: Optional[float] = None

    tendencia: Optional[str] = None

    fonte: str = ""

    coletado_em: str = ""


# ============================================================
# FUNÇÕES AUXILIARES
# ============================================================

def _parse_preco(texto: Optional[str]) -> Optional[float]:
    """
    Converte valores como:

        R$ 2,10
        R$ 105,00
        2.10
        2,10 kg

    para float.
    """

    if texto is None:
        return None

    texto = str(texto).strip()

    if not texto:
        return None

    # Remove "R$", espaços e outros caracteres.
    numero = re.sub(r"[^\d,.]", "", texto)

    if not numero:
        return None

    # Caso brasileiro:
    # 1.234,56 -> 1234.56
    if "," in numero:
        numero = numero.replace(".", "")
        numero = numero.replace(",", ".")

    # Caso:
    # 1234.56
    else:
        # Mantém o ponto decimal
        numero = numero

    try:
        return float(numero)

    except ValueError:
        return None


def _cache_path(source_key: str) -> Path:
    """
    Retorna o caminho do arquivo de cache.
    """

    return CACHE_DIR / f"{source_key}.json"


def _ler_cache(source_key: str):
    """
    Lê o cache caso ele ainda esteja válido.
    """

    path = _cache_path(source_key)

    if not path.exists():
        return None

    try:
        dados = json.loads(
            path.read_text(encoding="utf-8")
        )

    except (json.JSONDecodeError, OSError):
        return None

    coletado_em_ts = dados.get("coletado_em_ts")

    if coletado_em_ts is None:
        return None

    # Verifica se o cache expirou
    if time.time() - coletado_em_ts > CACHE_TTL_SECONDS:
        return None

    return dados.get("itens", [])


def _salvar_cache(source_key: str, itens: list[dict]):
    """
    Salva os dados coletados em cache.
    """

    path = _cache_path(source_key)

    dados = {
        "coletado_em_ts": time.time(),
        "itens": itens,
    }

    path.write_text(
        json.dumps(
            dados,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )


def _normalizar_nome_coluna(texto: str) -> str:
    """
    Normaliza o nome de uma coluna.

    Exemplo:

        "Valor/KG" -> "valor kg"
        "Produto"  -> "produto"
    """

    texto = texto.strip().lower()

    texto = texto.replace("/", " ")

    texto = re.sub(r"\s+", " ", texto)

    return texto


def _encontrar_tabela(soup: BeautifulSoup):
    """
    Procura automaticamente a tabela que contém as colunas
    de cotação do CEASA.

    Não dependemos de:
        table.tabela-precos
        #tabelaBoletim

    porque o site pode mudar classes/IDs.
    """

    tabelas = soup.find_all("table")

    for tabela in tabelas:

        primeira_linha = tabela.find("tr")

        if primeira_linha is None:
            continue

        celulas = primeira_linha.find_all(
            ["th", "td"]
        )

        cabecalhos = [
            _normalizar_nome_coluna(
                c.get_text(" ", strip=True)
            )
            for c in celulas
        ]

        texto_cabecalho = " | ".join(cabecalhos)

        tem_produto = "produto" in texto_cabecalho

        tem_unidade = "unidade" in texto_cabecalho

        tem_valor_kg = (
            "valor kg" in texto_cabecalho
            or "valor kg" in texto_cabecalho.replace(" ", "")
        )

        if tem_produto and tem_unidade and tem_valor_kg:
            return tabela, cabecalhos

    return None, []


def _mapear_colunas(cabecalhos: list[str]) -> dict:
    """
    Descobre automaticamente em qual posição estão
    Produto, Unidade, Mín, Máx, Médio, Tendência e Valor/KG.
    """

    mapa = {}

    for indice, nome in enumerate(cabecalhos):

        nome = _normalizar_nome_coluna(nome)

        if nome == "produto":
            mapa["produto"] = indice

        elif nome == "unidade":
            mapa["unidade"] = indice

        elif nome in ("mín", "min"):
            mapa["preco_min"] = indice

        elif nome in ("máx", "max"):
            mapa["preco_max"] = indice

        elif nome in ("médio", "medio"):
            mapa["preco_medio"] = indice

        elif "tendência" in nome or "tendencia" in nome:
            mapa["tendencia"] = indice

        elif "valor kg" in nome:
            mapa["preco_kg"] = indice

    return mapa


def _preco_por_kg(preco_medio: Optional[float], unidade: Optional[str]) -> Optional[float]:
    """Converte a média do boletim para kg quando a embalagem informa peso."""
    if preco_medio is None or not unidade:
        return None

    peso = re.search(r"(\d+(?:[,.]\d+)?)\s*KG", unidade.upper())
    if peso:
        return round(preco_medio / float(peso.group(1).replace(",", ".")), 2)

    if re.fullmatch(r"K[GS]", unidade.strip().upper()):
        return preco_medio

    return None


def _extrair_precos_tiangua(conteudo: bytes, fonte: str) -> list[dict]:
    """Normaliza o boletim PDF público da unidade CEASA Tianguá."""
    try:
        from pypdf import PdfReader
    except ImportError as erro:
        raise RuntimeError("Instale a dependência pypdf para consultar a CEASA Tianguá.") from erro

    texto = "\n".join(
        pagina.extract_text() or ""
        for pagina in PdfReader(BytesIO(conteudo)).pages
    )
    resultado = []
    coletado_em = time.strftime("%Y-%m-%d %H:%M:%S")
    situacoes = {"EST": "ESTÁVEL", "FIR": "ALTA", "FRA": "BAIXA", "ENT": "ALTA"}
    valores = re.compile(r"(\d+,\d{2})\s+(\d+,\d{2})\s+(\d+,\d{2})")

    for linha in texto.splitlines():
        preco = valores.search(linha)
        if not preco:
            continue

        cabecalho = linha[:preco.start()].strip()
        situacao = re.search(r"\b(EST|FIR|FRA|ENT)\b", cabecalho)
        if not situacao:
            continue

        produto_unidade = cabecalho[:situacao.start()].strip()
        unidade_match = re.search(r"\b(?:CX\.?\s*\d*(?:KG)?|SC\.?\s*\d*(?:KG)?|K[GS]|PÉ|MOLHO)\b.*$", produto_unidade, re.I)
        if not unidade_match:
            continue

        unidade = unidade_match.group(0).strip()
        produto = produto_unidade[:unidade_match.start()].strip()
        preco_min, preco_medio, preco_max = (_parse_preco(valor) for valor in preco.groups())
        if not produto or preco_medio is None:
            continue

        resultado.append(asdict(ItemPreco(
            produto=produto,
            unidade=unidade,
            preco_min=preco_min,
            preco_max=preco_max,
            preco_medio=preco_medio,
            preco_kg=_preco_por_kg(preco_medio, unidade),
            tendencia=situacoes.get(situacao.group(1), "ESTÁVEL"),
            fonte=fonte,
            coletado_em=coletado_em,
        )))

    return resultado


# ============================================================
# BUSCAR PREÇOS
# ============================================================

def fetch_ceasa_prices(
    source_key: str,
    usar_cache: bool = True
) -> list[dict]:

    """
    Busca os preços de um CEASA.

    Exemplo:

        fetch_ceasa_prices("cariri")
    """

    # --------------------------------------------------------
    # Verifica a fonte
    # --------------------------------------------------------

    if source_key not in CEASA_SOURCES:

        raise ValueError(
            f"Fonte '{source_key}' não configurada. "
            f"Opções: {list(CEASA_SOURCES.keys())}"
        )

    # --------------------------------------------------------
    # Tenta usar cache
    # --------------------------------------------------------

    if usar_cache:

        cache = _ler_cache(source_key)

        if cache is not None:

            log.info(
                "Usando cache para %s",
                source_key
            )

            return cache

    # --------------------------------------------------------
    # Configuração da fonte
    # --------------------------------------------------------

    cfg = CEASA_SOURCES[source_key]

    url = cfg["url"]

    log.info(
        "Buscando preços em: %s",
        url
    )

    # --------------------------------------------------------
    # Requisição
    # --------------------------------------------------------

    try:

        resp = requests.get(
            url,
            headers=HEADERS,
            timeout=20
        )

        resp.raise_for_status()

    except requests.RequestException as erro:

        log.error(
            "Erro ao acessar o CEASA: %s",
            erro
        )

        raise

    if cfg.get("tipo") == "pdf":
        resultado = _extrair_precos_tiangua(resp.content, cfg["nome"])
        if not resultado:
            raise RuntimeError("O boletim da CEASA Tianguá não trouxe cotações utilizáveis.")
        _salvar_cache(source_key, resultado)
        return resultado

    # --------------------------------------------------------
    # HTML
    # --------------------------------------------------------

    soup = BeautifulSoup(
        resp.text,
        "html.parser"
    )

    # --------------------------------------------------------
    # Procura a tabela
    # --------------------------------------------------------

    tabela, cabecalhos = _encontrar_tabela(soup)

    if tabela is None:

        raise RuntimeError(
            "Não foi encontrada a tabela de cotações "
            "do CEASA no HTML recebido. "
            "O site pode ter alterado o layout."
        )

    # --------------------------------------------------------
    # Descobre as colunas
    # --------------------------------------------------------

    mapa = _mapear_colunas(cabecalhos)

    log.info(
        "Colunas encontradas: %s",
        mapa
    )

    if "produto" not in mapa:

        raise RuntimeError(
            "A coluna 'Produto' não foi encontrada."
        )

    # --------------------------------------------------------
    # Linhas da tabela
    # --------------------------------------------------------

    linhas = tabela.find_all("tr")

    itens: list[ItemPreco] = []

    coletado_em = time.strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    # --------------------------------------------------------
    # Processa cada linha
    # --------------------------------------------------------

    for linha in linhas[1:]:

        celulas = linha.find_all(
            ["td", "th"]
        )

        if not celulas:
            continue

        valores = [
            c.get_text(" ", strip=True)
            for c in celulas
        ]

        def pegar_coluna(nome):

            indice = mapa.get(nome)

            if indice is None:
                return None

            if indice >= len(valores):
                return None

            return valores[indice]

        # ----------------------------------------------------
        # Produto
        # ----------------------------------------------------

        produto = pegar_coluna("produto")

        if not produto:
            continue

        # ----------------------------------------------------
        # Outros dados
        # ----------------------------------------------------

        unidade = pegar_coluna("unidade")

        preco_min = _parse_preco(
            pegar_coluna("preco_min")
        )

        preco_max = _parse_preco(
            pegar_coluna("preco_max")
        )

        preco_medio = _parse_preco(
            pegar_coluna("preco_medio")
        )

        preco_kg = _parse_preco(
            pegar_coluna("preco_kg")
        )

        tendencia = pegar_coluna("tendencia")

        if tendencia:

            # Remove emojis que podem aparecer
            tendencia = re.sub(
                r"[^\wÀ-ÿ\s-]",
                "",
                tendencia
            ).strip()

        # ----------------------------------------------------
        # Cria item
        # ----------------------------------------------------

        item = ItemPreco(

            produto=produto,

            unidade=unidade,

            preco_min=preco_min,

            preco_max=preco_max,

            preco_medio=preco_medio,

            preco_kg=preco_kg,

            tendencia=tendencia,

            fonte=cfg["nome"],

            coletado_em=coletado_em,
        )

        itens.append(item)

    # --------------------------------------------------------
    # Converte para JSON
    # --------------------------------------------------------

    resultado = [
        asdict(item)
        for item in itens
    ]

    # --------------------------------------------------------
    # Salva cache
    # --------------------------------------------------------

    _salvar_cache(
        source_key,
        resultado
    )

    log.info(
        "Coletados %d produtos de %s",
        len(resultado),
        cfg["nome"]
    )

    return resultado


# ============================================================
# LISTAR FONTES
# ============================================================

def listar_fontes_disponiveis() -> list[dict]:
    """
    Retorna as fontes disponíveis para o frontend.
    """

    return [
        {
            "chave": chave,
            "nome": config["nome"]
        }

        for chave, config
        in CEASA_SOURCES.items()
    ]


# ============================================================
# EXECUÇÃO DIRETA
# ============================================================

if __name__ == "__main__":

    import sys

    # Exemplo:
    #
    # python ceasa_scraper.py cariri

    chave = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "cariri"
    )

    try:

        precos = fetch_ceasa_prices(
            chave,
            usar_cache=False
        )

        print(
            json.dumps(
                precos,
                ensure_ascii=False,
                indent=2
            )
        )

    except Exception as erro:

        log.error(
            "Falha ao buscar preços: %s",
            erro
        )
