"""
PASSO 1: converter o PDF do resultado em um arquivo CSV.

Como usar:
    python pdf_para_csv.py "caminho/do/arquivo.pdf"
    python pdf_para_csv.py "arquivo.pdf" resultado.csv     (nome de saída opcional)

Instalação das bibliotecas:
    pip install pdfplumber pandas
"""
import re
import sys

import pandas as pd
import pdfplumber

# Cada linha de aluno no PDF tem este formato:
# POSIÇÃO INSCRIÇÃO CPF NOME VAGA MODALIDADE_INSCRIÇÃO NOTA SITUAÇÃO MODALIDADE_CLASSIFICAÇÃO
# Exemplo:
# 1 30366 ###.###.116-92 JOAO ROCHA 101 - ADMINISTRAÇÃO - CAMPUS ALMENARA - ALMENARA AC 28,00 CLASSIFICADO AC
#
# Usamos uma "expressão regular" (regex) para separar cada pedaço.
# Cada parte entre parênteses ( ) vira uma coluna.
PADRAO_ALUNO = re.compile(
    r"^(\d+)\s+"                         # 1. posição
    r"(\d+)\s+"                          # 2. número da inscrição
    r"(\S+)\s+"                          # 3. CPF (mascarado)
    r"(.+?)\s+"                          # 4. nome (qualquer texto, até achar a vaga)
    r"(\d{3}\s-\s.+?)\s+"                # 5. vaga (começa com 3 dígitos e " - ")
    r"(AC|LI_\w+|LB_\w+)\s+"             # 6. modalidade da inscrição
    r"(\d+,\d+)\s+"                      # 7. nota
    r"(.+?)\s+"                          # 8. situação (CLASSIFICADO, LISTA DE ESPERA...)
    r"(AC|LI_\w+|LB_\w+|-)$"             # 9. modalidade da classificação
)

COLUNAS = [
    "posicao", "inscricao", "cpf", "nome", "vaga",
    "modalidade_inscricao", "nota", "situacao", "modalidade_classificacao",
]


def extrair(caminho_pdf: str) -> pd.DataFrame:
    linhas_validas = []
    linhas_ignoradas = 0

    with pdfplumber.open(caminho_pdf) as pdf:
        total = len(pdf.pages)
        for numero, pagina in enumerate(pdf.pages, start=1):
            texto = pagina.extract_text() or ""
            for linha in texto.split("\n"):
                encontrou = PADRAO_ALUNO.match(linha.strip())
                if encontrou:
                    linhas_validas.append(encontrou.groups())
                elif re.match(r"^\d+\s+\d+\s+#", linha.strip()):
                    # Parece linha de aluno, mas o padrão não reconheceu.
                    linhas_ignoradas += 1
                    print(f"Aviso (página {numero}): linha não reconhecida: {linha}")
            if numero % 20 == 0 or numero == total:
                print(f"Páginas lidas: {numero}/{total}")

    df = pd.DataFrame(linhas_validas, columns=COLUNAS)

    # Converte os tipos: nota "28,00" vira o número 28.0
    df["posicao"] = df["posicao"].astype(int)
    df["inscricao"] = df["inscricao"].astype(int)
    df["nota"] = df["nota"].str.replace(",", ".", regex=False).astype(float)

    # Separa o código e o nome do curso para facilitar os filtros
    df["codigo_vaga"] = df["vaga"].str.extract(r"^(\d{3})")
    df["curso"] = df["vaga"].str.extract(r"^\d{3}\s-\s(.+?)\s-\sCAMPUS")
    df["campus"] = df["vaga"].str.extract(r"CAMPUS\s(.+?)\s-\s")

    print(f"\nAlunos extraídos: {len(df)} | linhas ignoradas: {linhas_ignoradas}")
    return df


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python pdf_para_csv.py arquivo.pdf [saida.csv]")
        sys.exit(1)

    entrada = sys.argv[1]
    saida = sys.argv[2] if len(sys.argv) > 2 else "resultado.csv"

    tabela = extrair(entrada)
    # utf-8-sig faz o Excel abrir os acentos corretamente
    tabela.to_csv(saida, index=False, encoding="utf-8-sig")
    print(f"CSV salvo em: {saida}")
