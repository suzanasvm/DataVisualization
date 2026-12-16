"""
Visualização do resultado final no Streamlit.

Como usar:
    pip install streamlit pandas plotly
    streamlit run app.py

O app lê o arquivo "resultado.csv" (gerado pelo pdf_para_csv.py).
Se ele não estiver na pasta, você pode enviar o CSV pela barra lateral.

Organização da página:
    1. Você escolhe um campus (ou "Todos os campi").
    2. Aba "Panorama": resumo do campus e comparativo entre os cursos.
    3. Uma aba para cada curso do campus, com a lista de candidatos.
    4. Os gráficos só aparecem quando a chave "Mostrar gráficos" é ligada.
"""
import os

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Resultado Final IFNMG", layout="wide")

# Tabelas grandes: libera o limite de células que o pandas aceita estilizar
try:
    pd.set_option("styler.render.max_elements", 10**8)
except Exception:
    pass

# ----------------------------------------------------------------------
# Textos fixos
# ----------------------------------------------------------------------
LEGENDA = {
    "LI_EP": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas, independentemente de renda.",
    "LI_PPI": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas, independentemente de renda, que se autodeclarem pretos, pardos ou indígenas.",
    "LI_PCD": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas, independentemente de renda, que sejam pessoas com deficiência.",
    "LI_Q": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas, independentemente de renda, que se autodeclarem quilombolas.",
    "LB_EP": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas com renda familiar bruta igual ou inferior a 1 salário mínimo per capita.",
    "LB_PPI": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas com renda familiar bruta igual ou inferior a 1 salário mínimo per capita, que se autodeclarem pretos, pardos ou indígenas.",
    "LB_PCD": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas com renda familiar bruta igual ou inferior a 1 salário mínimo per capita, que se autodeclarem pretos, pardos ou indígenas que sejam pessoas com deficiência.",
    "LB_Q": "Candidatos que tenham cursado integralmente o ensino fundamental em escolas públicas com renda familiar bruta igual ou inferior a 1 salário mínimo per capita, que se autodeclarem quilombolas.",
    "AC": "Ampla concorrência: as demais vagas serão destinadas aos candidatos que não se enquadrarem em nenhum dos grupos acima ou que não optarem pelas vagas reservadas.",
}

# Nomes bonitos para as colunas da tabela
COLUNAS_TABELA = {
    "posicao": "Posição",
    "inscricao": "Inscrição",
    "cpf": "CPF",
    "nome": "Nome",
    "vaga": "Vaga",
    "modalidade_inscricao": "Modalidade inscrição",
    "nota": "Nota",
    "situacao": "Situação",
    "modalidade_classificacao": "Modalidade classificação",
}

COR_PCD = "#FFE600"  # amarelo


# ----------------------------------------------------------------------
# Funções auxiliares
# ----------------------------------------------------------------------
@st.cache_data
def carregar(origem) -> pd.DataFrame:
    df = pd.read_csv(origem, encoding="utf-8-sig")

    # Garante que as colunas auxiliares estejam preenchidas
    df["campus"] = df["campus"].fillna("Não identificado")
    df["curso"] = df["curso"].fillna(df["vaga"])
    df["codigo_vaga"] = df["codigo_vaga"].fillna("").astype(str)
    # Rótulo curto de cada vaga, usado nas abas e nos gráficos
    df["rotulo"] = (df["codigo_vaga"] + " " + df["curso"]).str.strip()

    # Marca quem é PCD, tanto na inscrição quanto na classificação
    df["pcd"] = (
        df["modalidade_inscricao"].astype(str).str.contains("PCD")
        | df["modalidade_classificacao"].astype(str).str.contains("PCD")
    )
    return df


def pintar_pcd(linha):
    """Recebe uma linha da tabela e devolve o estilo dela.
    Se for PCD, pinta a linha inteira de amarelo."""
    eh_pcd = (
        "PCD" in str(linha["Modalidade inscrição"])
        or "PCD" in str(linha["Modalidade classificação"])
    )
    if eh_pcd:
        return [f"background-color: {COR_PCD}; color: #000000"] * len(linha)
    return [""] * len(linha)


def ordenar(dados: pd.DataFrame) -> pd.DataFrame:
    """Maior nota primeiro. Em caso de empate, vale a posição do PDF."""
    return dados.sort_values(["nota", "posicao"], ascending=[False, True])


def ordem_por_mediana(dados: pd.DataFrame, coluna: str) -> list:
    """Lista os grupos da maior para a menor mediana de nota (usada nos gráficos)."""
    return dados.groupby(coluna)["nota"].median().sort_values(ascending=False).index.tolist()


def mostrar_tabela(dados: pd.DataFrame):
    tabela = ordenar(dados)[list(COLUNAS_TABELA)].rename(columns=COLUNAS_TABELA)
    estilo = tabela.style.apply(pintar_pcd, axis=1).format({"Nota": "{:.2f}"})
    st.dataframe(estilo, use_container_width=True, hide_index=True)


def resumo_por(dados: pd.DataFrame, coluna: str) -> pd.DataFrame:
    """Tabela-resumo: candidatos, nota média, mínima, máxima e PCD por grupo."""
    r = (
        dados.groupby(coluna)
        .agg(
            candidatos=("nome", "count"),
            nota_media=("nota", "mean"),
            nota_minima=("nota", "min"),
            nota_maxima=("nota", "max"),
            pcd=("pcd", "sum"),
        )
        .reset_index()
    )
    r = r.sort_values(["nota_media", "candidatos"], ascending=False)
    r[["nota_media", "nota_minima", "nota_maxima"]] = r[
        ["nota_media", "nota_minima", "nota_maxima"]
    ].round(2)
    return r


def mostrar_resumo(r: pd.DataFrame, coluna: str, titulo_coluna: str):
    st.dataframe(
        r.rename(
            columns={
                coluna: titulo_coluna,
                "candidatos": "Candidatos",
                "nota_media": "Nota média",
                "nota_minima": "Nota mínima",
                "nota_maxima": "Nota máxima",
                "pcd": "PCD",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


def indicadores(dados: pd.DataFrame):
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Candidatos", len(dados))
    c2.metric("Cursos", dados["vaga"].nunique())
    c3.metric("Nota média", f"{dados['nota'].mean():.2f}")
    c4.metric("Nota mínima", f"{dados['nota'].min():.2f}")
    c5.metric("PCD", int(dados["pcd"].sum()))


def grafico_comparativo_notas(r: pd.DataFrame, coluna: str, titulo: str, chave: str):
    """Barras agrupadas com nota mínima, média e máxima de cada grupo."""
    longo = r.melt(
        id_vars=coluna,
        value_vars=["nota_minima", "nota_media", "nota_maxima"],
        var_name="Medida",
        value_name="Nota",
    )
    longo["Medida"] = longo["Medida"].map(
        {"nota_minima": "Mínima", "nota_media": "Média", "nota_maxima": "Máxima"}
    )
    fig = px.bar(
        longo, x=coluna, y="Nota", color="Medida", barmode="group",
        title=titulo, labels={coluna: ""}, text_auto=".1f",
        category_orders={coluna: r[coluna].tolist()},
    )
    fig.update_layout(xaxis_tickangle=-25)
    st.plotly_chart(fig, use_container_width=True, key=chave)


def distribuicao_cotas(dados: pd.DataFrame) -> pd.DataFrame:
    """Conta quantos candidatos há em cada cota e calcula o percentual.

    Dois olhares:
    - Pela INSCRIÇÃO: em qual cota a pessoa se inscreveu (todos os candidatos).
    - Pela CLASSIFICAÇÃO: em qual cota a pessoa foi classificada
      (só quem tem classificação, ou seja, o campo não é "-").
    """
    classificados = dados[dados["modalidade_classificacao"].astype(str) != "-"]

    # Ordem: primeiro as siglas da legenda, depois qualquer sigla extra
    ordem = list(LEGENDA.keys())
    extras = set(dados["modalidade_inscricao"]) | set(classificados["modalidade_classificacao"])
    ordem += sorted(m for m in extras if m not in ordem)

    insc = dados["modalidade_inscricao"].value_counts().reindex(ordem, fill_value=0)
    clas = classificados["modalidade_classificacao"].value_counts().reindex(ordem, fill_value=0)

    tabela = pd.DataFrame(
        {
            "Cota": ordem,
            "Inscritos": insc.values,
            "% das inscrições": (insc.values / max(len(dados), 1) * 100).round(1),
            "Classificados": clas.values,
            "% dos classificados": (clas.values / max(len(classificados), 1) * 100).round(1),
        }
    )
    return tabela.sort_values(
        ["% das inscrições", "% dos classificados"], ascending=False
    ).reset_index(drop=True)


def mostrar_cotas(dados: pd.DataFrame, titulo: str, chave: str):
    """Tabela (e gráfico, se a chave estiver ligada) com o percentual de cada cota."""
    st.subheader(titulo)
    tabela = distribuicao_cotas(dados)
    st.dataframe(
        tabela,
        use_container_width=True,
        hide_index=True,
        column_config={
            "% das inscrições": st.column_config.NumberColumn(format="%.1f%%"),
            "% dos classificados": st.column_config.NumberColumn(format="%.1f%%"),
        },
    )
    st.caption(
        "% das inscrições: parte de cada cota entre todos os candidatos listados. "
        "% dos classificados: parte de cada cota entre quem tem classificação."
    )
    if mostrar_graficos:
        longo = tabela.melt(
            id_vars="Cota",
            value_vars=["% das inscrições", "% dos classificados"],
            var_name="Percentual de",
            value_name="%",
        )
        fig = px.bar(
            longo, x="Cota", y="%", color="Percentual de", barmode="group",
            title="Percentual de cada cota", text_auto=".1f",
            category_orders={"Cota": tabela["Cota"].tolist()},
        )
        st.plotly_chart(fig, use_container_width=True, key=f"cotas_{chave}")


def destaque_pcd(dados: pd.DataFrame, grupo: str, nome_grupo: str, chave: str):
    """Bloco em destaque com os candidatos PCD.
    grupo: coluna usada para dividir (campus ou curso)."""
    st.markdown(
        f'<div style="background-color:{COR_PCD}; color:#000000; padding:8px 14px; '
        f'border-radius:6px; font-weight:600; margin-top:12px;">'
        f"Destaque: candidatos PCD</div>",
        unsafe_allow_html=True,
    )
    pcd = dados[dados["pcd"]]
    c1, c2 = st.columns(2)
    c1.metric("Candidatos PCD", len(pcd))
    c2.metric("% do total", f"{len(pcd) / len(dados) * 100:.1f}%" if len(dados) else "0%")

    if pcd.empty:
        st.info("Nenhum candidato PCD com os filtros atuais.")
        return

    # Quantos PCD existem em cada campus (ou curso)
    por_grupo = (
        dados.groupby(grupo)
        .agg(total=("nome", "count"), pcd=("pcd", "sum"))
        .reset_index()
    )
    por_grupo["percentual"] = (por_grupo["pcd"] / por_grupo["total"] * 100).round(1)
    por_grupo = por_grupo[por_grupo["pcd"] > 0].sort_values(
        ["pcd", "percentual"], ascending=False
    )
    st.dataframe(
        por_grupo.rename(
            columns={grupo: nome_grupo, "total": "Candidatos", "pcd": "PCD",
                     "percentual": "% de PCD"}
        ),
        use_container_width=True,
        hide_index=True,
        column_config={"% de PCD": st.column_config.NumberColumn(format="%.1f%%")},
    )

    st.markdown("**Lista dos candidatos PCD**")
    mostrar_tabela(pcd)


# ----------------------------------------------------------------------
# Carregamento dos dados
# ----------------------------------------------------------------------
st.title("Resultado Final: IFNMG, Edital 1645")

arquivo_enviado = st.sidebar.file_uploader("Enviar outro CSV (opcional)", type="csv")

if arquivo_enviado is not None:
    df = carregar(arquivo_enviado)
elif os.path.exists("resultado.csv"):
    df = carregar("resultado.csv")
else:
    st.error("Arquivo resultado.csv não encontrado. Rode antes: python pdf_para_csv.py seu_arquivo.pdf")
    st.stop()

# ----------------------------------------------------------------------
# Filtros gerais (barra lateral)
# ----------------------------------------------------------------------
st.sidebar.header("Filtros")

situacoes = sorted(df["situacao"].unique())
padrao_situacao = ["CLASSIFICADO"] if "CLASSIFICADO" in situacoes else situacoes
sel_situacao = st.sidebar.multiselect("Situação", situacoes, default=padrao_situacao)

sel_mod_insc = st.sidebar.multiselect(
    "Modalidade da inscrição", sorted(df["modalidade_inscricao"].unique())
)
sel_mod_class = st.sidebar.multiselect(
    "Modalidade da classificação", sorted(df["modalidade_classificacao"].unique())
)

nota_min, nota_max = float(df["nota"].min()), float(df["nota"].max())
if nota_min == nota_max:
    sel_nota = (nota_min, nota_max)
else:
    sel_nota = st.sidebar.slider("Faixa de nota", nota_min, nota_max, (nota_min, nota_max))

busca = st.sidebar.text_input("Buscar por nome")

# Regra: filtro vazio significa "sem filtro" (mostra tudo)
f = df.copy()
if sel_situacao:
    f = f[f["situacao"].isin(sel_situacao)]
if sel_mod_insc:
    f = f[f["modalidade_inscricao"].isin(sel_mod_insc)]
if sel_mod_class:
    f = f[f["modalidade_classificacao"].isin(sel_mod_class)]
f = f[f["nota"].between(sel_nota[0], sel_nota[1])]
if busca:
    f = f[f["nome"].str.contains(busca, case=False, na=False)]

if f.empty:
    st.warning("Nenhum candidato encontrado com esses filtros.")
    st.stop()

# ----------------------------------------------------------------------
# Escolha do campus e chave dos gráficos
# ----------------------------------------------------------------------
col_campus, col_chave = st.columns([3, 1])

TODOS = "Todos os campi"
campi = [TODOS] + sorted(f["campus"].unique())
campus_escolhido = col_campus.selectbox("Campus", campi)

# st.toggle existe nas versões mais novas; se não existir, usa checkbox.
# value=False deixa a chave DESLIGADA por padrão.
chave_graficos = getattr(st, "toggle", st.checkbox)
mostrar_graficos = chave_graficos("Mostrar gráficos", value=False)

st.caption(
    "Linhas em amarelo: candidatos PCD (modalidade de inscrição ou de classificação com PCD)."
)

# ----------------------------------------------------------------------
# Visão "Todos os campi"
# ----------------------------------------------------------------------
if campus_escolhido == TODOS:
    aba_pan, aba_lista = st.tabs(["Panorama dos campi", "Lista completa"])

    with aba_pan:
        indicadores(f)
        st.subheader("Resumo por campus")
        r_campus = resumo_por(f, "campus")
        mostrar_resumo(r_campus, "campus", "Campus")

        destaque_pcd(f, "campus", "Campus", "todos")
        mostrar_cotas(f, "Percentual de cada cota (todos os campi)", "todos")

        if mostrar_graficos:
            st.subheader("Gráficos")
            grafico_comparativo_notas(
                r_campus, "campus", "Nota mínima, média e máxima por campus", "g_todos_campus"
            )
            fig = px.box(
                f, x="campus", y="nota", points="all", hover_data=["nome", "rotulo"],
                title="Distribuição das notas por campus",
                labels={"campus": "", "nota": "Nota"},
                category_orders={"campus": ordem_por_mediana(f, "campus")},
            )
            st.plotly_chart(fig, use_container_width=True, key="g_todos_box")

    with aba_lista:
        mostrar_tabela(f)
        st.download_button(
            "Baixar lista filtrada (CSV)",
            ordenar(f).to_csv(index=False).encode("utf-8-sig"),
            file_name="lista_filtrada.csv",
            mime="text/csv",
            key="dl_todos",
        )

# ----------------------------------------------------------------------
# Visão de um campus: panorama + uma aba por curso
# ----------------------------------------------------------------------
else:
    dc = f[f["campus"] == campus_escolhido]
    # Abas na ordem da maior para a menor nota média
    cursos = dc.groupby("rotulo")["nota"].mean().sort_values(ascending=False).index.tolist()

    abas = st.tabs(["Panorama do campus"] + cursos)

    # ---- Aba 1: panorama do campus ----
    with abas[0]:
        st.subheader(f"Campus {campus_escolhido}")
        indicadores(dc)

        st.markdown("**Comparativo entre os cursos do campus**")
        r_cursos = resumo_por(dc, "rotulo")
        mostrar_resumo(r_cursos, "rotulo", "Curso")

        destaque_pcd(dc, "rotulo", "Curso", f"{campus_escolhido}")
        mostrar_cotas(dc, f"Percentual de cada cota no campus {campus_escolhido}", f"{campus_escolhido}")

        if mostrar_graficos:
            st.markdown("**Gráficos do campus**")
            grafico_comparativo_notas(
                r_cursos, "rotulo",
                "Nota mínima, média e máxima por curso", f"g_{campus_escolhido}_barras",
            )

            fig = px.box(
                dc, x="rotulo", y="nota", points="all", hover_data=["nome"],
                title="Distribuição das notas por curso",
                labels={"rotulo": "", "nota": "Nota"},
                category_orders={"rotulo": ordem_por_mediana(dc, "rotulo")},
            )
            fig.update_layout(xaxis_tickangle=-25)
            st.plotly_chart(fig, use_container_width=True, key=f"g_{campus_escolhido}_box")

            media_mod = (
                dc.groupby(["rotulo", "modalidade_inscricao"])["nota"]
                .mean().round(2).reset_index()
            )
            fig = px.bar(
                media_mod, x="modalidade_inscricao", y="nota", color="rotulo",
                barmode="group", title="Nota média por modalidade de inscrição, em cada curso",
                category_orders={
                    "modalidade_inscricao": (
                        dc.groupby("modalidade_inscricao")["nota"].mean()
                        .sort_values(ascending=False).index.tolist()
                    ),
                    "rotulo": r_cursos["rotulo"].tolist(),
                },
                labels={"modalidade_inscricao": "Modalidade da inscrição",
                        "nota": "Nota média", "rotulo": "Curso"},
            )
            st.plotly_chart(fig, use_container_width=True, key=f"g_{campus_escolhido}_mod")

        st.download_button(
            "Baixar lista do campus (CSV)",
            ordenar(dc).to_csv(index=False).encode("utf-8-sig"),
            file_name=f"campus_{campus_escolhido}.csv",
            mime="text/csv",
            key=f"dl_{campus_escolhido}",
        )

    # ---- Demais abas: um curso em cada ----
    for aba, curso in zip(abas[1:], cursos):
        with aba:
            dcurso = dc[dc["rotulo"] == curso]
            st.subheader(curso)
            indicadores(dcurso)
            mostrar_cotas(dcurso, "Percentual de cada cota neste curso", f"{campus_escolhido}_{curso}")
            st.subheader("Lista de candidatos")
            mostrar_tabela(dcurso)

            if mostrar_graficos:
                g1, g2 = st.columns(2)
                fig = px.histogram(
                    dcurso, x="nota", color="modalidade_inscricao", nbins=15,
                    title="Quantidade de candidatos por nota",
                    labels={"nota": "Nota", "modalidade_inscricao": "Modalidade"},
                )
                g1.plotly_chart(fig, use_container_width=True, key=f"h_{campus_escolhido}_{curso}")

                fig = px.box(
                    dcurso, x="modalidade_inscricao", y="nota", points="all",
                    hover_data=["nome"], title="Notas por modalidade de inscrição",
                    labels={"modalidade_inscricao": "Modalidade", "nota": "Nota"},
                    category_orders={
                        "modalidade_inscricao": ordem_por_mediana(dcurso, "modalidade_inscricao")
                    },
                )
                g2.plotly_chart(fig, use_container_width=True, key=f"b_{campus_escolhido}_{curso}")

# ----------------------------------------------------------------------
# Legenda
# ----------------------------------------------------------------------
st.divider()
st.subheader("Legenda")
for sigla, descricao in LEGENDA.items():
    st.markdown(f"**{sigla}**: {descricao}")
