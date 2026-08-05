import io
import re

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from docx import Document
from openpyxl import Workbook
from openpyxl.styles import PatternFill, Border, Side
from st_aggrid import AgGrid, GridOptionsBuilder, JsCode

st.set_page_config(
    layout="wide",
    initial_sidebar_state="collapsed"
)
st.title("Conselho de Classe IFNMG")

# =========================================================
# Interface Lateral (Configurações)
# =========================================================
st.sidebar.header("⚙️ Configurações")
nota_corte = st.sidebar.number_input("Nota de corte", min_value=0, max_value=100, value=60)

st.info("Envie um arquivo .docx com o boletim condensado.")

# =========================================================
# CSS Customizado Geral (Para Tela/Fullscreen)
# =========================================================
st.markdown("""
    <style>
    /* Configuração para o modo Fullscreen expandir 100% da tela */
    .ag-root-wrapper:fullscreen,
    div[data-testid="stCustomComponentV1"]:fullscreen {
        width: 100vw !important;
        height: 100vh !important;
        background-color: #ffffff !important;
        padding: 10px !important;
        box-sizing: border-box !important;
    }
    </style>
""", unsafe_allow_html=True)

# =========================================================
# 1. Extração dos dados do .docx
# =========================================================

def extrair_dados_docx(arquivo_docx):
    try:
        doc = Document(arquivo_docx)
        tables = doc.tables

        if len(tables) == 0:
            return None, "Nenhuma tabela encontrada no arquivo. Verifique se o arquivo contém dados."
        if len(tables) < 2:
            return None, f"Encontradas apenas {len(tables)} tabela(s). O arquivo deve ter pelo menos 2 tabelas."
        if len(tables) % 2 != 0:
            return None, f"Número ímpar de tabelas encontrado ({len(tables)})."

        boletins_filtrados = []
        cabecalho = []

        for i in range(0, len(tables), 2):
            tabela_dados = tables[i]
            tabela_boletim = tables[i + 1]

            nome_aluno = "Desconhecido"
            matricula_aluno = "Desconhecida"

            for row in tabela_dados.rows:
                cell_text = row.cells[0].text.strip()
                if ':' in cell_text:
                    key, value = cell_text.split(':', 1)
                    if key.strip().lower() == 'nome':
                        nome_aluno = value.strip()
                    if key.strip().lower() == 'matricula':
                        matricula_aluno = value.strip()
                elif len(row.cells) >= 2:
                    key = row.cells[0].text.strip().replace(':', '')
                    value = row.cells[1].text.strip()
                    if 'nome' in key.lower():
                        nome_aluno = value
                    if 'matricula' in key.lower():
                        matricula_aluno = value

            idx_estado = None
            for j, row in enumerate(tabela_boletim.rows):
                linha = [cell.text.strip() for cell in row.cells]

                if j == 0:
                    cabecalho = ['Nome', 'Matrícula'] + linha
                    try:
                        idx_estado = linha.index('Estado')
                    except ValueError:
                        idx_estado = None
                    continue

                if idx_estado is not None and linha and len(linha) > idx_estado:
                    estado = linha[idx_estado].upper()
                    if estado != 'CANCELADO':
                        boletins_filtrados.append([nome_aluno, matricula_aluno] + linha)

        if not boletins_filtrados:
            return None, "Nenhum registro válido foi encontrado no arquivo."

        df = pd.DataFrame(boletins_filtrados, columns=cabecalho)
        
        if 'Estado' in df.columns:
            df = df[df['Estado'].notna() & (df['Estado'].str.strip() != '')]
            df = df.reset_index(drop=True)
        
        if len(df) == 0:
            return None, "Nenhum aluno válido encontrado após filtrar registros vazios."
        
        return df, None
    
    except Exception as e:
        return None, f"Erro ao processar o arquivo: {str(e)}"

# =========================================================
# 2. Geração do Excel em memória
# =========================================================

def gerar_excel(df_final, nota_corte, disciplinas_zeradas):
    df_export = df_final.copy()
    output = io.BytesIO()
    wb = Workbook()
    ws = wb.active
    ws.title = 'Desempenho'

    border = Border(left=Side(style="thin"), right=Side(style="thin"),
                     top=Side(style="thin"), bottom=Side(style="thin"))
    red_fill = PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")
    green_fill = PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid")
    yellow_fill = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")

    headers = list(df_export.columns)

    # Escreve o cabeçalho
    for c, name in enumerate(headers, 1):
        ws.cell(row=1, column=c, value=name)

    # Escreve os dados e aplica as formatações
    for row_num, (index, row) in enumerate(df_export.iterrows(), 2):
        for col_num, (header, value) in enumerate(row.items(), 1):
            cell = ws.cell(row=row_num, column=col_num, value=value)
            try:
                val = float(value)
                if header not in ['Disciplinas abaixo da média', 'Média global', 'Situação', 'Comentários']:
                    if header in disciplinas_zeradas:
                        cell.fill = yellow_fill
                    elif val < nota_corte:
                        cell.fill = red_fill
                    else:
                        cell.fill = green_fill
            except:
                pass
            cell.border = border

    # Auto-ajuste de largura das colunas com base no conteúdo
    for col in ws.columns:
        max_len = 0
        col_letter = col[0].column_letter
        for cell in col:
            if cell.value is not None:
                max_len = max(max_len, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max(max_len + 3, 10)

    wb.save(output)
    output.seek(0)
    return output

def formatar_nome_disciplina(nome: str) -> str:
    # Retorna o próprio nome se for menor ou igual a 20 caracteres
    if len(nome) <= 20:
        return nome
        
    palavras = nome.split()
    if len(palavras) <= 1:
        return nome  # Caso seja uma única palavra muito longa
        
    # Conjunto de conectivos/preposições que devem ser ignorados nas iniciais
    conectivos = {"de", "do", "da", "dos", "das", "e", "com", "em", "para"}
    
    primeira_palavra = palavras[0]
    
    # Filtra as palavras seguintes mantendo apenas as que NÃO são conectivos
    iniciais = [
        f"{p[0].upper()}." 
        for p in palavras[1:] 
        if p.lower() not in conectivos
    ]
    
    # Caso só houvesse conectivos após a primeira palavra
    if not iniciais:
        return primeira_palavra
    
    return f"{primeira_palavra} {' '.join(iniciais)}"

def criar_aggrid(df, nota_corte, disciplinas_zeradas, opcoes_situacao, key, height=500):
    MIN_CHARS_HEADER = 3

    cols_validas = [c for c in df.columns if not str(c).startswith('_') and 'auto_unique_id' not in str(c)]
    df_clean = df[cols_validas].copy()

    colunas_fixas = ['Nome', 'Disciplinas abaixo da média', 'Média global', 'Situação', 'Comentários']

    # --- Aplica a formatação em disciplinas com mais de 20 caracteres ---
    novos_nomes_colunas = {}
    disciplinas_zeradas_formatadas = []

    for col in df_clean.columns:
        if col not in colunas_fixas:
            novo_nome = formatar_nome_disciplina(str(col))
            novos_nomes_colunas[col] = novo_nome
            
            # Atualiza o nome na lista de zeradas se ela tiver sofrido alteração
            if col in disciplinas_zeradas:
                disciplinas_zeradas_formatadas.append(novo_nome)
        else:
            if col in disciplinas_zeradas:
                disciplinas_zeradas_formatadas.append(col)

    # Renomeia as colunas no DataFrame limpo
    df_clean.rename(columns=novos_nomes_colunas, inplace=True)
    disciplinas_zeradas = disciplinas_zeradas_formatadas
    # --------------------------------------------------------------------------

    gb = GridOptionsBuilder.from_dataframe(df_clean)
    
    gb.configure_default_column(
        editable=False, 
        resizable=True,
        wrapHeaderText=True,
        autoHeaderHeight=True,
        cellStyle={'textAlign': 'center'},
        suppressMenu=True,
        flex=1
    )

    cell_style_js = JsCode(f"""
    function(params) {{
        let col = params.colDef.field;
        let val = params.value;

        if (col === 'Situação') {{
            if (val === 'Aprovado') {{
                return {{'backgroundColor': '#1e7e34', 'color': '#ffffff', 'fontWeight': 'bold', 'textAlign': 'center'}};
            }} else if (val === 'Aprovado por média global') {{
                return {{'backgroundColor': '#28a745', 'color': '#ffffff', 'fontWeight': 'bold', 'textAlign': 'center'}};
            }} else if (val === 'Reprovado') {{
                return {{'backgroundColor': '#ff0000', 'color': '#ffffff', 'fontWeight': 'bold', 'textAlign': 'center'}};
            }} else if (val === 'Recuperação Bimestral') {{
                return {{'backgroundColor': '#fd7e14', 'color': '#ffffff', 'fontWeight': 'bold', 'textAlign': 'center'}};
            }}
            else if (val === 'Recuperação Semestral') {{
                return {{'backgroundColor': '#d9534f', 'color': '#ffffff', 'fontWeight': 'bold', 'textAlign': 'center'}};
            }}
            else if (val === 'Recuperação Final') {{
                return {{'backgroundColor': '#d9534f', 'color': '#ffffff', 'fontWeight': 'bold', 'textAlign': 'center'}};
            }}
            return {{'textAlign': 'center'}};
        }}

        let zeradas = {disciplinas_zeradas};
        let numVal = parseFloat(val);
        
        if (zeradas.includes(col)) {{
            return {{'backgroundColor': '#fff3cd', 'color': '#856404', 'textAlign': 'center'}};
        }}
        if (!isNaN(numVal)) {{
            if (numVal < {nota_corte}) {{
                return {{'backgroundColor': '#f8d7da', 'color': 'red', 'textAlign': 'center'}};
            }} else {{
                return {{'backgroundColor': '#d4edda', 'color': 'green', 'textAlign': 'center'}};
            }}
        }}
        return {{'textAlign': 'center'}};
    }}
    """)

    on_grid_size_changed = JsCode("""
    function(params) {
        params.api.sizeColumnsToFit();
    }
    """)
    
    for col in df_clean.columns:
        if col == 'Nome':
            gb.configure_column(
                col, 
                minWidth=140, 
                flex=2, 
                cellStyle={'textAlign': 'center'},
                headerClass='header-sem-quebra'
            )
        elif col == 'Situação':
            gb.configure_column(
                col, 
                editable=True, 
                cellEditor='agSelectCellEditor', 
                cellEditorParams={'values': opcoes_situacao},
                cellStyle=cell_style_js,
                minWidth=180,
                flex=2,
                headerClass='header-sem-quebra'
            )
        elif col == 'Comentários':
            gb.configure_column(
                col, 
                editable=True, 
                minWidth=110, 
                flex=2, 
                cellStyle={'textAlign': 'center'},
                headerClass='header-sem-quebra'
            )
        elif col in ['Disciplinas abaixo da média', 'Média global']:
            gb.configure_column(
                col, 
                minWidth=80, 
                flex=1, 
                cellStyle={'textAlign': 'center'}
            )
        elif col not in colunas_fixas:
            gb.configure_column(
                col, 
                cellStyle=cell_style_js, 
                minWidth=28, 
                flex=1,
                headerClass='header-disciplina'
            )

    grid_options = gb.build()
    
    grid_options['onGridReady'] = on_grid_size_changed
    grid_options['onGridSizeChanged'] = on_grid_size_changed

    custom_css = {
        ".ag-header-cell-label": {
            "text-align": "center",
            "justify-content": "center",
            "padding": "0px 2px !important"
        },
        ".header-sem-quebra .ag-header-cell-text": {
            "white-space": "nowrap !important",
            "word-break": "normal !important",
            "width": "max-content !important",
            "max-width": "100% !important"
        },
        ".header-disciplina .ag-header-cell-text": {
            "white-space": "normal !important",
            "overflow-wrap": "break-word !important",
            "word-break": "break-word !important",
            "max-width": f"{MIN_CHARS_HEADER}ch !important",
            "width": "100% !important",
            "text-align": "center"
        }
    }

    return AgGrid(
        df_clean,
        gridOptions=grid_options,
        custom_css=custom_css,
        allow_unsafe_jscode=True,
        fit_columns_on_grid_load=True,
        height=height,
        key=key,
        update_on=["cellValueChanged"]
    )

def criar_botao_fullscreen_js():
    js_code = """
    <style>
        .btn-fullscreen {
            background-color: #0E1117;
            color: white;
            border: 1px solid rgba(250, 250, 250, 0.2);
            border-radius: 8px;
            padding: 8px 16px;
            font-size: 14px;
            font-family: Source Sans Pro, sans-serif;
            cursor: pointer;
            width: 100%;
            transition: background-color 0.3s, border-color 0.3s;
        }
        .btn-fullscreen:hover {
            border-color: #28a745;
            color: #90ee90;
        }
    </style>
    
    <button class="btn-fullscreen" onclick="toggleFullscreen()">🖥️ Fullscreen</button>

    <script>
    function toggleFullscreen() {
        var doc = window.parent.document;
        
        var fsElement = doc.fullscreenElement || doc.webkitFullscreenElement || doc.msFullscreenElement;
        if (fsElement) {
            if (doc.exitFullscreen) doc.exitFullscreen();
            else if (doc.webkitExitFullscreen) doc.webkitExitFullscreen();
            else if (doc.msExitFullscreen) doc.msExitFullscreen();
            return;
        }

        var iframes = doc.querySelectorAll('iframe');
        var targetEl = null;

        for (var i = 0; i < iframes.length; i++) {
            try {
                var iframeDoc = iframes[i].contentDocument || iframes[i].contentWindow.document;
                var grid = iframeDoc.querySelector('.ag-root-wrapper') || iframeDoc.querySelector('.ag-theme-alpine');
                if (grid) {
                    targetEl = grid;
                    break;
                }
            } catch(e) {}
        }

        if (!targetEl) {
            var wrappers = doc.querySelectorAll('div[data-testid="stCustomComponentV1"]');
            if (wrappers.length > 0) targetEl = wrappers[wrappers.length - 1];
        }

        if (targetEl) {
            var requestFS = targetEl.requestFullscreen || targetEl.webkitRequestFullscreen || targetEl.msRequestFullscreen;
            if (requestFS) {
                requestFS.call(targetEl).then(function() {
                    setTimeout(function() {
                        window.dispatchEvent(new Event('resize'));
                    }, 200);
                }).catch(function(err) {
                    console.error("Erro ao entrar em fullscreen: ", err);
                });
            }
        }
    }
    </script>
    """
    components.html(js_code, height=45)

# =========================================================
# 3. Interface do Streamlit
# =========================================================

arquivo_enviado = st.file_uploader(
    "Envie o boletim (apenas um arquivo .docx por vez)",
    type=["docx"],
    accept_multiple_files=False,
)

# --- Controle de Estado e Reset do Arquivo ---
if "ultimo_arquivo" not in st.session_state:
    st.session_state.ultimo_arquivo = None

# Se o usuário clicou no "X" (removeu o arquivo)
if arquivo_enviado is None:
    if "dados_editados" in st.session_state:
        del st.session_state.dados_editados
    st.session_state.ultimo_arquivo = None
    st.warning("Aguardando o envio de um arquivo .docx.")
    st.stop()

# Se um novo arquivo com nome diferente foi enviado
if st.session_state.ultimo_arquivo != arquivo_enviado.name:
    if "dados_editados" in st.session_state:
        del st.session_state.dados_editados
    st.session_state.ultimo_arquivo = arquivo_enviado.name

# ---------------------------------------------

df, erro = extrair_dados_docx(arquivo_enviado)

if erro:
    st.error(erro)
    st.stop()

if "Nota Final" not in df.columns or "Disciplina" not in df.columns:
    st.error("Colunas obrigatórias não encontradas no arquivo.")
    st.stop()

df["Nota Final"] = pd.to_numeric(df["Nota Final"], errors="coerce").fillna(0)

nome_base = arquivo_enviado.name.rsplit('.', 1)[0]
titulo_turma = st.text_input("Nome da turma (usado nos arquivos gerados)", value=nome_base)

# Pivotagem dos dados
pivot = df.pivot_table(index="Nome", columns="Disciplina", values="Nota Final", aggfunc="first").fillna(0)
disciplinas_zeradas = pivot.loc[:, (pivot == 0).all()].columns.tolist()
disciplinas_para_analisar = pivot.drop(columns=disciplinas_zeradas)

pivot['Disciplinas abaixo da média'] = (disciplinas_para_analisar < nota_corte).sum(axis=1)
pivot['Média global'] = pivot.drop(columns=['Disciplinas abaixo da média']).mean(axis=1).round(2)
pivot_sorted = pivot.sort_values(by=["Disciplinas abaixo da média", "Média global"], ascending=[False, True]).reset_index()

# Inicialização do estado das edições
if 'dados_editados' not in st.session_state:
    df_para_editar = pivot_sorted.copy()
    df_para_editar['Situação'] = ''
    df_para_editar['Comentários'] = ''
    
    for idx in df_para_editar.index:
        if df_para_editar.loc[idx, 'Disciplinas abaixo da média'] == 0:
            df_para_editar.loc[idx, 'Situação'] = 'Aprovado'
            
    st.session_state.dados_editados = df_para_editar.copy()

opcoes_situacao = ['', 'Aprovado', 'Aprovado por média global', 'Recuperação Bimestral', 'Recuperação Semestral', 'Recuperação Final', 'Reprovado']

# =========================================================
# TABELA PRINCIPAL (AGGRID)
# =========================================================

c1, c2 = st.columns([0.80, 0.20])
with c1:
    st.subheader(f"📋 {titulo_turma}")
with c2:
    criar_botao_fullscreen_js()

ag_principal = criar_aggrid(
    st.session_state.dados_editados,
    nota_corte,
    disciplinas_zeradas,
    opcoes_situacao,
    key='aggrid_principal',
    height=500
)

if ag_principal['data'] is not None:
    df_retornado = pd.DataFrame(ag_principal['data'])
    
    if 'Situação' in df_retornado.columns:
        st.session_state.dados_editados['Situação'] = df_retornado['Situação'].values
    if 'Comentários' in df_retornado.columns:
        st.session_state.dados_editados['Comentários'] = df_retornado['Comentários'].values

# =========================================================
# 4. Downloads
# =========================================================

st.markdown("---")
st.subheader("📥 Salvar Relatório Final - Conselho de Classe")

cols_limpas = [c for c in st.session_state.dados_editados.columns if not str(c).startswith('_') and 'auto_unique_id' not in str(c)]
df_final_download = st.session_state.dados_editados[cols_limpas]

excel_completo = gerar_excel(df_final_download, nota_corte, disciplinas_zeradas)

nome_arquivo_excel = re.sub(r'[^\w\s-]', '', titulo_turma).strip().replace(' ', '_')

st.download_button(
    label="📊 Baixar Excel",
    data=excel_completo,
    file_name=f"{nome_arquivo_excel}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)
