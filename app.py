
import io
import re
import zipfile
import unicodedata

import streamlit as st
from pypdf import PdfReader, PdfWriter


# =========================================================
# CONFIGURAÇÕES
# =========================================================

st.set_page_config(
    page_title="Separador de Comprovantes",
    page_icon="📄",
    layout="wide"
)

st.title("📄 Separador de Comprovantes")
st.write(
    "Envie um ou vários PDFs para identificar e separar "
    "comprovantes bancários automaticamente."
)


# =========================================================
# NORMALIZAÇÃO DE TEXTO
# =========================================================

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


# =========================================================
# PADRÕES DE IDENTIFICAÇÃO
# =========================================================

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


# =========================================================
# OCR
# =========================================================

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
            "Instale pymupdf, pillow e pytesseract."
        )

    except Exception as erro:

        return "", str(erro)


# =========================================================
# PROCESSAMENTO DE UM PDF
# =========================================================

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

        categoria = identificar_comprovante(texto)

        # Tenta OCR quando a página não foi identificada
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

    # Gerar PDF das páginas sem comprovantes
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


# =========================================================
# FUNÇÃO PARA NOMEAR ARQUIVOS
# =========================================================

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


# =========================================================
# INTERFACE PRINCIPAL
# =========================================================

st.subheader("Seleção dos arquivos")

arquivos = st.file_uploader(
    "Selecione um ou vários arquivos PDF",
    type=["pdf"],
    accept_multiple_files=True
)

usar_ocr = st.checkbox(
    "Ativar OCR para PDFs digitalizados",
    value=False,
    help=(
        "Tenta reconhecer textos em páginas que não foram "
        "identificadas pela extração convencional."
    )
)

if usar_ocr:

    st.info(
        "O OCR requer Tesseract instalado no computador, "
        "com o idioma português disponível, além das "
        "bibliotecas Python correspondentes."
    )


# =========================================================
# EXECUÇÃO
# =========================================================

if arquivos:

    st.info(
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

        progresso = st.progress(0)
        status = st.empty()

        try:

            with zipfile.ZipFile(
                zip_final,
                "w",
                zipfile.ZIP_DEFLATED
            ) as zipf:

                nomes_utilizados = set()

                for indice, arquivo in enumerate(arquivos):

                    status.write(
                        f"Processando arquivo {indice + 1} "
                        f"de {len(arquivos)}: {arquivo.name}"
                    )

                    try:

                        resultado = processar_pdf(
                            arquivo,
                            usar_ocr
                        )

                        nome_base = limpar_nome_arquivo(
                            arquivo.name
                        )

                        # Evita sobrescrever pastas com nomes iguais
                        nome_pasta = nome_base
                        contador = 2

                        while nome_pasta.lower() in nomes_utilizados:

                            nome_pasta = (
                                f"{nome_base}_{contador}"
                            )

                            contador += 1

                        nomes_utilizados.add(
                            nome_pasta.lower()
                        )

                        # Pasta de comprovantes
                        if resultado["comprovantes"]:

                            zipf.writestr(
                                f"{nome_pasta}/COMPROVANTES/comprovantes.pdf",
                                resultado["pdf_comprovantes"]
                            )

                        # Pasta sem comprovantes
                        if resultado["sem_comprovantes"]:

                            zipf.writestr(
                                f"{nome_pasta}/SEM_COMPROVANTES/sem_comprovantes.pdf",
                                resultado["pdf_sem_comprovantes"]
                            )

                        # Resumo do arquivo
                        quantidade_comprovantes = len(
                            resultado["comprovantes"]
                        )

                        quantidade_sem = len(
                            resultado["sem_comprovantes"]
                        )

                        total_paginas += resultado["total"]

                        total_comprovantes += quantidade_comprovantes

                        total_sem += quantidade_sem

                        resumo.append({

                            "Arquivo": arquivo.name,

                            "Páginas": resultado["total"],

                            "Comprovantes": quantidade_comprovantes,

                            "Sem comprovantes": quantidade_sem

                        })

                        for item in resultado["comprovantes"]:

                            detalhes.append({

                                "Arquivo": arquivo.name,

                                "Página": item["Página"],

                                "Categoria": item["Categoria"],

                                "Resultado": "Comprovante identificado"

                            })

                        for item in resultado["sem_comprovantes"]:

                            detalhes.append({

                                "Arquivo": arquivo.name,

                                "Página": item["Página"],

                                "Categoria": "-",

                                "Resultado": "Não identificado"

                            })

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

            # =================================================
            # INDICADORES
            # =================================================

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
                "Não identificados",
                total_sem
            )

            # =================================================
            # RESUMO POR ARQUIVO
            # =================================================

            st.divider()

            st.subheader("📁 Resumo por arquivo")

            if resumo:

                st.dataframe(
                    resumo,
                    use_container_width=True,
                    hide_index=True
                )

            # =================================================
            # DETALHAMENTO
            # =================================================

            st.divider()

            st.subheader("🔎 Detalhamento das páginas")

            if detalhes:

                st.dataframe(
                    detalhes,
                    use_container_width=True,
                    hide_index=True
                )

            # =================================================
            # DIAGNÓSTICO
            # =================================================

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

            # =================================================
            # DOWNLOAD
            # =================================================

            st.divider()

            st.subheader("📦 Baixar arquivos separados")

            st.write(
                "O ZIP contém uma pasta para cada PDF enviado, "
                "com os comprovantes e as páginas não identificadas."
            )

            st.download_button(
                label="📥 BAIXAR TODOS OS RESULTADOS EM ZIP",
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


# =========================================================
# RODAPÉ
# =========================================================

st.divider()

st.caption(
    "Separador de Comprovantes | Processamento de PDFs"
)
