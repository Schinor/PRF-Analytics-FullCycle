import asyncio
import datetime
import glob
import os
import re
import sys
import zipfile
import gdown
from playwright.async_api import async_playwright

from etl.config import RAW_DATA_PATH

DRIVE_ID_RE = re.compile(r"/file/d/([a-zA-Z0-9_-]+)")


def ja_extraido(ano_str, pasta_destino):
    """
    O ZIP é apagado após a extração, então o que indica "já baixado" é o CSV
    do ano na pasta raw. O ano corrente é sempre baixado de novo: o arquivo da
    PRF é parcial e vai sendo atualizado ao longo do ano.
    """
    if ano_str == str(datetime.date.today().year):
        return False
    return bool(glob.glob(os.path.join(pasta_destino, f"*{ano_str}*.csv")))


def extrair_arquivo_zip(caminho_zip, pasta_destino):
    """Extrai o ZIP e o apaga. Retorna True em caso de sucesso."""
    try:
        if not zipfile.is_zipfile(caminho_zip):
            print("   [erro] O arquivo baixado não é um ZIP válido.")
            return False
        print("   [!] Extraindo conteúdo do ZIP...")
        with zipfile.ZipFile(caminho_zip, "r") as zip_ref:
            zip_ref.extractall(pasta_destino)
        print(f"   [ok] Arquivos extraídos em: {pasta_destino}")
        os.remove(caminho_zip)
        return True
    except Exception as e:
        print(f"   [erro] Falha ao extrair: {e}")
        return False


def extrair_drive_id(href):
    if not href:
        return None
    m = DRIVE_ID_RE.search(href)
    return m.group(1) if m else None


def baixar_do_drive(file_id, destino):
    try:
        gdown.download(id=file_id, output=destino, quiet=False)
        return os.path.exists(destino) and os.path.getsize(destino) > 0
    except Exception as e:
        print(f"   [erro] gdown falhou para {file_id}: {e}")
        return False


async def coletar_links(pasta_destino):
    """Só faz scraping — sem baixar nada aqui. Retorna lista de (ano, file_id)."""
    resultados = []
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)  # <-- headless obrigatório no WSL2
        context = await browser.new_context()
        page = await context.new_page()

        print("Acessando a página da PRF...")
        await page.goto(
            "https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-da-prf",
            timeout=60000,
        )

        tabelas = page.locator("table")
        total_tabelas = await tabelas.count()

        for t in range(total_tabelas):
            tabela = tabelas.nth(t)
            texto_tabela = await tabela.inner_text()
            if "Agrupados por ocorrência" not in texto_tabela:
                continue

            linhas = tabela.locator("tbody tr")
            total_linhas = await linhas.count()

            for i in range(total_linhas):
                linha_atual = linhas.nth(i)
                texto_linha = await linha_atual.inner_text()

                if "Agrupados por ocorrência" not in texto_linha:
                    continue

                match_ano = re.search(r"\d{4}", texto_linha)
                ano_str = match_ano.group(0) if match_ano else "desconhecido"
                nome_padrao_zip = f"datatran_{ano_str}_ocorrencia.zip"
                caminho_completo_zip = os.path.join(pasta_destino, nome_padrao_zip)

                if ja_extraido(ano_str, pasta_destino):
                    print(f"Ignorando {ano_str}: CSV já existe em {pasta_destino}.")
                    continue

                link_locator = linha_atual.locator("a:has-text('Baixar')").first
                href = await link_locator.get_attribute("href")
                file_id = extrair_drive_id(href)

                if not file_id:
                    print(f"   [erro] Não consegui extrair o ID do Drive em {ano_str}. href={href}")
                    continue

                resultados.append((ano_str, file_id, caminho_completo_zip))

        await browser.close()
    return resultados


async def main() -> int:
    """Retorna a quantidade de anos que falharam (0 = tudo certo)."""
    pasta_destino = RAW_DATA_PATH
    os.makedirs(pasta_destino, exist_ok=True)
    print(f"Diretório de saída: {pasta_destino}")

    links = await coletar_links(pasta_destino)
    print(f"\n{len(links)} arquivo(s) pendente(s) para download.\n")

    falhas = []
    for ano_str, file_id, caminho_completo_zip in links:
        print(f"--- Baixando dados de {ano_str} (id={file_id}) ---")
        if not baixar_do_drive(file_id, caminho_completo_zip):
            print(f"   [erro] Falha ao baixar {ano_str}")
            falhas.append(ano_str)
            continue
        print(f"Download salvo: {os.path.basename(caminho_completo_zip)}")
        if not extrair_arquivo_zip(caminho_completo_zip, pasta_destino):
            falhas.append(ano_str)

    if falhas:
        print(f"\nProcesso finalizado COM FALHAS em: {', '.join(falhas)}")
    else:
        print("\nProcesso Finalizado!")
    return len(falhas)


if __name__ == "__main__":
    sys.exit(1 if asyncio.run(main()) else 0)