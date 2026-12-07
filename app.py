
import io
import re
import zipfile
import unicodedata

import streamlit as st
from pypdf import PdfReader, PdfWriter


# =========================================================
# CONFIGURAÇÃO DA PÁGINA
# =========================================================

st.set_page_config(
    page_title="Separador de Comprovantes",
    page_icon="📄",
    layout="wide"
)

st.title("📄 Separador de Comprovantes")
st.write(
    "Envie um PDF para separar automaticamente as páginas "
    "que contêm comprovantes bancários."
)


# =========================================================
# NORMALIZAÇÃO DO TEXTO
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
# REGRAS DE IDENTIFICAÇÃO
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
# OCR OPCIONAL
# =========================================================

def extrair_texto_ocr(pdf_bytes, numero_pagina):
    """
    Executa OCR em uma página do PDF.
    Requer:
        pip install pymupdf pillow pytesseract
    E o programa Tesseract OCR instalado no sistema.
    """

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
# PROCESSAMENTO DO PDF
# =========================================================

def processar_pdf(arquivo, usar_ocr=False):

    pdf_bytes = arquivo.getvalue()

    leitor = PdfReader(io.BytesIO(pdf_bytes))

    escritor_comprovantes = PdfWriter()
    escritor_sem_comprovantes = PdfWriter()

    comprovantes = []
    sem_comprovantes = []

    diagnosticos = []

    total_paginas = len(leitor.pages)

    barra_progresso = st.progress(0)
    status = st.empty()

    for indice, pagina in enumerate(leitor.pages):

        numero_pagina = indice + 1

        status.write(
            f"Analisando página {numero_pagina} de {total_paginas}..."
        )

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

        # Se não encontrou texto reconhecível, tenta OCR
        if not categoria and usar_ocr:

            texto_ocr, erro_ocr = extrair_texto_ocr(
                pdf_bytes,
                indice
            )

            if texto_ocr:
                categoria = identificar_comprovante(
                    texto_ocr
                )

            elif erro_ocr:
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

        barra_progresso.progress(
            (indice + 1) / total_paginas
        )

    status.success("Análise concluída!")

    # Criar PDFs em memória
    pdf_comprovantes = io.BytesIO()
    pdf_sem_comprovantes = io.BytesIO()

    if comprovantes:
        escritor_comprovantes.write(pdf_comprovantes)

    if sem_comprovantes:
        escritor_sem_comprovantes.write(pdf_sem_comprovantes)

    pdf_comprovantes.seek(0)
    pdf_sem_comprovantes.seek(0)

    # Criar ZIP
    arquivo_zip = io.BytesIO()

    with zipfile.ZipFile(
        arquivo_zip,
        "w",
        zipfile.ZIP_DEFLATED
    ) as zipf:

        if comprovantes:
            zipf.writestr(
                "COMPROVANTES/comprovantes.pdf",
                pdf_comprovantes.getvalue()
            )

        if sem_comprovantes:
            zipf.writestr(
                "SEM_COMPROVANTES/sem_comprovantes.pdf",
                pdf_sem_comprovantes.getvalue()
            )

    arquivo_zip.seek(0)

    return {
        "total": total_paginas,
        "comprovantes": comprovantes,
        "sem_comprovantes": sem_comprovantes,
        "diagnosticos": diagnosticos,
        "pdf_comprovantes": pdf_comprovantes.getvalue(),
        "pdf_sem_comprovantes": pdf_sem_comprovantes.getvalue(),
        "zip": arquivo_zip.getvalue()
    }


# =========================================================
# INTERFACE
# =========================================================

arquivo = st.file_uploader(
    "Selecione o arquivo PDF",
    type=["pdf"]
)

usar_ocr = st.checkbox(
    "Ativar OCR para tentar identificar comprovantes digitalizados",
    value=False,
    help=(
        "Use esta opção quando o PDF for composto por imagens "
        "ou quando não houver texto extraível."
    )
)


if arquivo:

    st.info(
        f"Arquivo selecionado: {arquivo.name}"
    )

    if st.button(
        "🔍 Separar comprovantes",
        type="primary",
        use_container_width=True
    ):

        try:

            with st.spinner("Processando arquivo..."):

                resultado = processar_pdf(
                    arquivo,
                    usar_ocr
                )

            st.success("PDF processado com sucesso!")

            # Estatísticas
            total = resultado["total"]
            total_comprovantes = len(
                resultado["comprovantes"]
            )
            total_sem = len(
                resultado["sem_comprovantes"]
            )

            col1, col2, col3 = st.columns(3)

            col1.metric(
                "Total de páginas",
                total
            )

            col2.metric(
                "Comprovantes identificados",
                total_comprovantes
            )

            col3.metric(
                "Sem comprovantes identificados",
                total_sem
            )

            st.divider()

            # Resultado dos comprovantes
            st.subheader("✅ Comprovantes identificados")

            if resultado["comprovantes"]:

                st.dataframe(
                    resultado["comprovantes"],
                    use_container_width=True,
                    hide_index=True
                )

                st.download_button(
                    label="📥 Baixar PDF de comprovantes",
                    data=resultado["pdf_comprovantes"],
                    file_name="comprovantes.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )

            else:

                st.warning(
                    "Nenhum comprovante foi identificado."
                )

            st.divider()

            # Resultado das páginas não identificadas
            st.subheader("📄 Páginas sem comprovantes identificados")

            if resultado["sem_comprovantes"]:

                st.dataframe(
                    resultado["sem_comprovantes"],
                    use_container_width=True,
                    hide_index=True
                )

                st.download_button(
                    label="📥 Baixar PDF sem comprovantes",
                    data=resultado["pdf_sem_comprovantes"],
                    file_name="sem_comprovantes.pdf",
                    mime="application/pdf",
                    use_container_width=True
                )

            else:

                st.success(
                    "Todas as páginas foram identificadas como comprovantes."
                )

            st.divider()

            # Diagnóstico
            if resultado["diagnosticos"]:

                with st.expander(
                    "⚠️ Diagnóstico do processamento"
                ):

                    st.dataframe(
                        resultado["diagnosticos"],
                        use_container_width=True,
                        hide_index=True
                    )

            # Download geral
            st.divider()

            st.subheader("📦 Download completo")

            st.download_button(
                label="📥 Baixar ZIP com os PDFs separados",
                data=resultado["zip"],
                file_name="comprovantes_separados.zip",
                mime="application/zip",
                type="primary",
                use_container_width=True
            )

        except Exception as erro:

            st.error(
                f"Erro ao processar o PDF: {erro}"
            )

            st.exception(erro)
