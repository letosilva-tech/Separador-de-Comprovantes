
import io
import re
import zipfile
import unicodedata

import streamlit as st
from pypdf import PdfReader, PdfWriter


# ==========================================================
# CONFIGURAÇÃO DA APLICAÇÃO
# ==========================================================

st.set_page_config(
    page_title="Separador de Comprovantes",
    page_icon="📄",
    layout="wide"
)

st.title("📄 Separador de Comprovantes")

st.markdown(
    """
    Sistema para separar automaticamente comprovantes bancários
    de documentos PDF.

    Você pode enviar um ou vários arquivos de uma só vez.
    """
)


# ==========================================================
# NORMALIZAÇÃO DE TEXTO
# ==========================================================

def normalizar_texto(texto):

    if not texto:
        return ""

    texto = unicodedata.normalize("NFD", texto)

    texto = "".join(
        caractere
        for caractere in texto
        if unicodedata.category(caractere) != "Mn"
    )

    texto = texto.upper()

    texto = re.sub(r"\s+", " ", texto)

    return texto.strip()


# ==========================================================
# REGRAS DE IDENTIFICAÇÃO DOS COMPROVANTES
# ==========================================================

PADROES_COMPROVANTES = {

    "PIX": [
        r"\bCOMPROVANTE\s+DE\s+PIX\b",
        r"\bCOMPROVANTE\s+PIX\b",
        r"\bPIX\s+ENVIADO\b",
        r"\bPIX\s+RECEBIDO\b",
        r"\bTRANSFERENCIA\s+VIA\s+PIX\b",
        r"\bPAGAMENTO\s+VIA\s+PIX\b",
        r"\bID\s+DA\s+TRANSACAO\b",
        r"\bE2E\s*ID\b",
        r"\bEND\s*TO\s*END\b",
    ],

    "TRANSFERENCIA": [
        r"\bCOMPROVANTE\s+DE\s+TRANSFERENCIA\b",
        r"\bTRANSFERENCIA\s+REALIZADA\b",
        r"\bTRANSFERENCIA\s+EFETUADA\b",
        r"\bTED\s+REALIZADA\b",
        r"\bDOC\s+REALIZADO\b",
        r"\bDADOS\s+DA\s+TRANSFERENCIA\b",
        r"\bCONTA\s+DE\s+ORIGEM\b",
        r"\bCONTA\s+DE\s+DESTINO\b",
    ],

    "PAGAMENTO": [
        r"\bCOMPROVANTE\s+DE\s+PAGAMENTO\b",
        r"\bPAGAMENTO\s+REALIZADO\b",
        r"\bPAGAMENTO\s+EFETUADO\b",
        r"\bPAGAMENTO\s+CONFIRMADO\b",
        r"\bLINHA\s+DIGITAVEL\b",
        r"\bCODIGO\s+DE\s+BARRAS\b",
        r"\bAUTENTICACAO\s+BANCARIA\b",
        r"\bVALOR\s+PAGO\b",
    ],

    "TRANSACAO_BANCARIA": [
        r"\bCOMPROVANTE\s+BANCARIO\b",
        r"\bCOMPROVANTE\s+DE\s+TRANSACAO\b",
        r"\bTRANSACAO\s+REALIZADA\b",
        r"\bTRANSACAO\s+EFETUADA\b",
        r"\bOPERACAO\s+REALIZADA\b",
        r"\bAUTENTICACAO\b",
    ],
}


def identificar_comprovante(texto):

    texto = normalizar_texto(texto)

    if not texto:
        return None

    for categoria, padroes in PADROES_COMPROVANTES.items():

        for padrao in padroes:

            if re.search(padrao, texto):

                return categoria

    return None


# ==========================================================
# OCR PARA DOCUMENTOS DIGITALIZADOS
# ==========================================================

def extrair_texto_ocr(pdf_bytes, numero_pagina):

    try:

        import fitz
        import pytesseract
        from PIL import Image

        documento = fitz.open(
            stream=pdf_bytes,
            filetype="pdf"
        )

        pagina = documento.load_page(numero_pagina)

        imagem = pagina.get_pixmap(
            matrix=fitz.Matrix(2, 2),
            alpha=False
        )

        imagem_pil = Image.open(
            io.BytesIO(imagem.tobytes("png"))
        )

        texto = pytesseract.image_to_string(
            imagem_pil,
            lang="por"
        )

        documento.close()

        return texto, None

    except ImportError:

        return "", (
            "Bibliotecas de OCR não instaladas. "
            "Verifique pymupdf, pillow e pytesseract."
        )

    except Exception as erro:

        return "", str(erro)


# ==========================================================
# PROCESSAR UM ARQUIVO PDF
# ==========================================================

def processar_pdf(arquivo, usar_ocr=False):

    pdf_bytes = arquivo.getvalue()

    leitor = PdfReader(
        io.BytesIO(pdf_bytes)
    )

    escritor_comprovantes = PdfWriter()

    escritor_sem_comprovantes = PdfWriter()

    comprovantes = []

    sem_comprovantes = []

    diagnosticos = []

    total_paginas = len(leitor.pages)

    for indice, pagina in enumerate(leitor.pages):

        numero_pagina = indice + 1

        try:

            texto = pagina.extract_text() or ""

        except Exception as erro:

            texto = ""

            diagnosticos.append({
                "Página": numero_pagina,
                "Resultado": "Erro na extração",
                "Detalhe": str(erro)
            })

        # Identificação pelo texto extraído
        categoria = identificar_comprovante(texto)

        # Se não identificar, tenta OCR
        if not categoria and usar_ocr:

            texto_ocr, erro_ocr = extrair_texto_ocr(
                pdf_bytes,
                indice
            )

            if texto_ocr:

                categoria = identificar_comprovante(
                    texto_ocr
                )

            if erro_ocr:

                diagnosticos.append({
                    "Página": numero_pagina,
                    "Resultado": "OCR não executado",
                    "Detalhe": erro_ocr
                })

        # Separar a página
        if categoria:

            escritor_comprovantes.add_page(pagina)

            comprovantes.append({
                "Página": numero_pagina,
                "Categoria": categoria
            })

        else:

            escritor_sem_comprovantes.add_page(pagina)

            sem_comprovantes.append({
                "Página": numero_pagina,
                "Texto extraído": (
                    normalizar_texto(texto)[:250]
                    if texto
                    else "Nenhum texto identificado"
                )
            })

    # Gerar PDF dos comprovantes
    pdf_comprovantes = io.BytesIO()

    if comprovantes:

        escritor_comprovantes.write(
            pdf_comprovantes
        )

    # Gerar PDF sem comprovantes
    pdf_sem_comprovantes = io.BytesIO()

    if sem_comprovantes:

        escritor_sem_comprovantes.write(
            pdf_sem_comprovantes
        )

    return {

        "total": total_paginas,

        "comprovantes": comprovantes,

        "sem_comprovantes": sem_comprovantes,

        "diagnosticos": diagnosticos,

        "pdf_comprovantes": pdf_comprovantes.getvalue(),

        "pdf_sem_comprovantes": pdf_sem_comprovantes.getvalue()
    }


# ==========================================================
# TRATAR NOMES DOS ARQUIVOS
# ==========================================================

def limpar_nome_arquivo(nome):

    nome = nome.rsplit(".", 1)[0]

    nome = unicodedata.normalize("NFD", nome)

    nome = "".join(
        caractere
        for caractere in nome
        if unicodedata.category(caractere) != "Mn"
    )

    nome = re.sub(
        r"[^A-Za-z0-9_-]",
        "_",
        nome
    )

    return nome.strip("_") or "arquivo"


# ==========================================================
# INTERFACE DE UPLOAD
# ==========================================================

st.divider()

st.subheader("📂 Selecionar arquivos")

arquivos = st.file_uploader(
    "Selecione um ou vários arquivos PDF",
    type=["pdf"],
    accept_multiple_files=True
)

usar_ocr = st.checkbox(
    "Ativar OCR para PDFs digitalizados",
    value=False,
    help=(
        "Tenta reconhecer comprovantes em páginas "
        "que não possuem texto extraível."
    )
)

if usar_ocr:

    st.info(
        "O OCR precisa do Tesseract instalado no ambiente "
        "e do idioma português disponível."
    )


# ==========================================================
# EXECUÇÃO DO PROCESSAMENTO
# ==========================================================

if arquivos:

    st.success(
        f"{len(arquivos)} arquivo(s) selecionado(s)."
    )

    if st.button(
        "🔍 SEPARAR COMPROVANTES",
        type="primary",
        use_container_width=True
    ):

        zip_final = io.BytesIO()

        total_paginas = 0

        total_comprovantes = 0

        total_sem = 0

        resumo = []

        detalhes = []

        erros_arquivos = []

        nomes_utilizados = set()

        progresso = st.progress(0)

        status = st.empty()

        try:

            with zipfile.ZipFile(
                zip_final,
                "w",
                zipfile.ZIP_DEFLATED
            ) as zipf:

                # Criar somente duas pastas principais
                zipf.writestr(
                    "COMPROVANTES/",
                    ""
                )

                zipf.writestr(
                    "SEM_COMPROVANTES/",
                    ""
                )

                for indice, arquivo in enumerate(arquivos):

                    status.write(
                        f"Processando {indice + 1} de "
                        f"{len(arquivos)}: {arquivo.name}"
                    )

                    try:

                        resultado = processar_pdf(
                            arquivo,
                            usar_ocr
                        )

                        nome_base = limpar_nome_arquivo(
                            arquivo.name
                        )

                        # Evitar nomes repetidos
                        nome_saida = nome_base

                        contador = 2

                        while nome_saida.lower() in nomes_utilizados:

                            nome_saida = (
                                f"{nome_base}_{contador}"
                            )

                            contador += 1

                        nomes_utilizados.add(
                            nome_saida.lower()
                        )

                        # Guardar comprovantes
                        if resultado["comprovantes"]:

                            zipf.writestr(
                                f"COMPROVANTES/{nome_saida}.pdf",
                                resultado["pdf_comprovantes"]
                            )

                        # Guardar páginas sem comprovantes
                        if resultado["sem_comprovantes"]:

                            zipf.writestr(
                                f"SEM_COMPROVANTES/{nome_saida}.pdf",
                                resultado["pdf_sem_comprovantes"]
                            )

                        qtd_comprovantes = len(
                            resultado["comprovantes"]
                        )

                        qtd_sem = len(
                            resultado["sem_comprovantes"]
                        )

                        total_paginas += resultado["total"]

                        total_comprovantes += qtd_comprovantes

                        total_sem += qtd_sem

                        # Resumo individual
                        resumo.append({

                            "Arquivo": arquivo.name,

                            "Total de páginas": resultado["total"],

                            "Comprovantes": qtd_comprovantes,

                            "Sem comprovantes": qtd_sem

                        })

                        # Detalhes dos comprovantes
                        for item in resultado["comprovantes"]:

                            detalhes.append({

                                "Arquivo": arquivo.name,

                                "Página": item["Página"],

                                "Categoria": item["Categoria"],

                                "Resultado": "Identificado"

                            })

                        # Detalhes das páginas não identificadas
                        for item in resultado["sem_comprovantes"]:

                            detalhes.append({

                                "Arquivo": arquivo.name,

                                "Página": item["Página"],

                                "Categoria": "-",

                                "Resultado": "Não identificado"

                            })

                        # Diagnósticos
                        for item in resultado["diagnosticos"]:

                            erros_arquivos.append({

                                "Arquivo": arquivo.name,

                                **item

                            })

                    except Exception as erro:

                        erros_arquivos.append({

                            "Arquivo": arquivo.name,

                            "Página": "-",

                            "Resultado": "Erro no processamento",

                            "Detalhe": str(erro)

                        })

                    progresso.progress(
                        (indice + 1) / len(arquivos)
                    )

            zip_final.seek(0)

            status.success(
                "Processamento concluído!"
            )

            # ==================================================
            # INDICADORES
            # ==================================================

            st.divider()

            st.subheader("📊 Resultado geral")

            col1, col2, col3, col4 = st.columns(4)

            col1.metric(
                "Arquivos selecionados",
                len(arquivos)
            )

            col2.metric(
                "Total de páginas",
                total_paginas
            )

            col3.metric(
                "Comprovantes",
                total_comprovantes
            )

            col4.metric(
                "Sem comprovantes",
                total_sem
            )

            # ==================================================
            # RESUMO POR ARQUIVO
            # ==================================================

            st.divider()

            st.subheader("📁 Resumo por arquivo")

            if resumo:

                st.dataframe(
                    resumo,
                    use_container_width=True,
                    hide_index=True
                )

            # ==================================================
            # DETALHAMENTO
            # ==================================================

            st.divider()

            st.subheader("🔎 Detalhamento das páginas")

            if detalhes:

                st.dataframe(
                    detalhes,
                    use_container_width=True,
                    hide_index=True
                )

            # ==================================================
            # DIAGNÓSTICOS
            # ==================================================

            if erros_arquivos:

                st.divider()

                with st.expander(
                    "⚠️ Diagnóstico e erros"
                ):

                    st.dataframe(
                        erros_arquivos,
                        use_container_width=True,
                        hide_index=True
                    )

            # ==================================================
            # DOWNLOAD DO ZIP
            # ==================================================

            st.divider()

            st.subheader("📦 Download dos resultados")

            st.write(
                "Todos os arquivos estão organizados em duas "
                "pastas gerais. Os nomes originais são preservados, "
                "com sufixos apenas quando existem nomes repetidos."
            )

            st.download_button(
                label="📥 BAIXAR ZIP COM TODOS OS RESULTADOS",
                data=zip_final.getvalue(),
                file_name="comprovantes_separados.zip",
                mime="application/zip",
                type="primary",
                use_container_width=True
            )

        except Exception as erro:

            st.error(
                f"Erro durante o processamento: {erro}"
            )

            st.exception(erro)

else:

    st.info(
        "Selecione pelo menos um arquivo PDF para começar."
    )


# ==========================================================
# RODAPÉ
# ==========================================================

st.divider()

st.caption(
    "Separador de Comprovantes | Processamento de PDFs"
)
