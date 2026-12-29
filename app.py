
import io
import re
import zipfile
import unicodedata

import streamlit as st
from pypdf import PdfReader, PdfWriter

# ==========================================================
# CONFIGURAÇÃO DO LIMITE DE UPLOAD
# ==========================================================

st.set_option("server.maxUploadSize", 5000)

# ==========================================================
# CONFIGURAÇÃO DA APLICAÇÃO
# ==========================================================

st.set_page_config(
    page_title="Separador de Comprovantes e Notas Fiscais",
    page_icon="📄",
    layout="wide"
)

st.title("📄 Separador de Comprovantes e Notas Fiscais")

st.markdown(
    """
    Sistema para separar automaticamente comprovantes bancários,
    notas fiscais e outros documentos PDF.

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
# REGRAS DE IDENTIFICAÇÃO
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


PADROES_NOTAS_FISCAIS = {

    "NF_E": [
        r"\bDANFE\b",
        r"\bNOTA\s+FISCAL\s+ELETRONICA\b",
        r"\bNOTA\s+FISCAL\s+DE\s+PRODUTO\b",
        r"\bNF[\s-]*E\b",
        r"\bCHAVE\s+DE\s+ACESSO\b",
        r"\bPROTOCOLO\s+DE\s+AUTORIZACAO\s+DE\s+USO\b",
    ],

    "NFS_E": [
        r"\bNOTA\s+FISCAL\s+DE\s+SERVICOS?\b",
        r"\bNOTA\s+FISCAL\s+DE\s+SERVICOS?\s+ELETRONICA\b",
        r"\bNFS[\s-]*E\b",
        r"\bDOCUMENTO\s+AUXILIAR\s+DA\s+NOTA\s+FISCAL\s+DE\s+SERVICOS?\b",
        r"\bCODIGO\s+DE\s+VERIFICACAO\b",
        r"\bVALOR\s+DOS\s+SERVICOS\b",
    ],

    "NOTA_FISCAL": [
        r"\bNOTA\s+FISCAL\b",
        r"\bDADOS\s+DA\s+NOTA\s+FISCAL\b",
        r"\bEMISSAO\s+DA\s+NOTA\s+FISCAL\b",
        r"\bNUMERO\s+DA\s+NOTA\s+FISCAL\b",
    ],
}


# ==========================================================
# IDENTIFICAÇÃO DOS DOCUMENTOS
# ==========================================================

def identificar_documento(texto):

    texto = normalizar_texto(texto)

    if not texto:
        return "OUTROS", None

    # Primeiro verifica comprovantes
    for categoria, padroes in PADROES_COMPROVANTES.items():

        for padrao in padroes:

            if re.search(padrao, texto):
                return "COMPROVANTES", categoria

    # Depois verifica notas fiscais
    for categoria, padroes in PADROES_NOTAS_FISCAIS.items():

        for padrao in padroes:

            if re.search(padrao, texto):
                return "NOTAS_FISCAIS", categoria

    return "OUTROS", None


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

    escritores = {
        "COMPROVANTES": PdfWriter(),
        "NOTAS_FISCAIS": PdfWriter(),
        "OUTROS": PdfWriter()
    }

    resultados = {
        "COMPROVANTES": [],
        "NOTAS_FISCAIS": [],
        "OUTROS": []
    }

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
        destino, categoria = identificar_documento(texto)

        # Se não identificar, tenta OCR
        if destino == "OUTROS" and usar_ocr:

            texto_ocr, erro_ocr = extrair_texto_ocr(
                pdf_bytes,
                indice
            )

            if texto_ocr:

                destino, categoria = identificar_documento(
                    texto_ocr
                )

            if erro_ocr:

                diagnosticos.append({
                    "Página": numero_pagina,
                    "Resultado": "OCR não executado",
                    "Detalhe": erro_ocr
                })

        # Adiciona a página na categoria correspondente
        escritores[destino].add_page(pagina)

        resultados[destino].append({

            "Página": numero_pagina,

            "Categoria": categoria or "OUTROS",

            "Texto extraído": (
                normalizar_texto(texto)[:250]
                if texto
                else "Nenhum texto identificado"
            )

        })

    # Gerar os PDFs separados
    arquivos_pdf = {}

    for categoria, escritor in escritores.items():

        buffer = io.BytesIO()

        if resultados[categoria]:

            escritor.write(buffer)

        arquivos_pdf[categoria] = buffer.getvalue()

    return {

        "total": total_paginas,

        "resultados": resultados,

        "diagnosticos": diagnosticos,

        "arquivos_pdf": arquivos_pdf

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
        "Tenta reconhecer comprovantes e notas fiscais "
        "em páginas que não possuem texto extraível."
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
        "🔍 SEPARAR DOCUMENTOS",
        type="primary",
        use_container_width=True
    ):

        zip_final = io.BytesIO()

        total_paginas = 0

        total_comprovantes = 0

        total_notas = 0

        total_outros = 0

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

                # Criar as três pastas principais
                for pasta in [
                    "COMPROVANTES",
                    "NOTAS_FISCAIS",
                    "OUTROS"
                ]:

                    zipf.writestr(
                        f"{pasta}/",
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

                        # Quantidades por categoria
                        qtd_comprovantes = len(
                            resultado["resultados"]["COMPROVANTES"]
                        )

                        qtd_notas = len(
                            resultado["resultados"]["NOTAS_FISCAIS"]
                        )

                        qtd_outros = len(
                            resultado["resultados"]["OUTROS"]
                        )

                        # Salvar PDFs nas respectivas pastas
                        for pasta in [
                            "COMPROVANTES",
                            "NOTAS_FISCAIS",
                            "OUTROS"
                        ]:

                            if resultado["resultados"][pasta]:

                                zipf.writestr(
                                    f"{pasta}/{nome_saida}.pdf",
                                    resultado["arquivos_pdf"][pasta]
                                )

                        # Atualizar indicadores
                        total_paginas += resultado["total"]

                        total_comprovantes += qtd_comprovantes

                        total_notas += qtd_notas

                        total_outros += qtd_outros

                        # Resumo individual
                        resumo.append({

                            "Arquivo": arquivo.name,

                            "Total de páginas": resultado["total"],

                            "Comprovantes": qtd_comprovantes,

                            "Notas fiscais": qtd_notas,

                            "Outros": qtd_outros

                        })

                        # Detalhamento das páginas
                        for pasta, itens in resultado["resultados"].items():

                            for item in itens:

                                detalhes.append({

                                    "Arquivo": arquivo.name,

                                    "Página": item["Página"],

                                    "Tipo": pasta,

                                    "Categoria": item["Categoria"],

                                    "Resultado": (
                                        "Identificado"
                                        if pasta != "OUTROS"
                                        else "Não identificado"
                                    )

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

            col1, col2, col3, col4, col5 = st.columns(5)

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
                "Notas fiscais",
                total_notas
            )

            col5.metric(
                "Outros",
                total_outros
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
                "Os documentos foram separados em três pastas: "
                "COMPROVANTES, NOTAS_FISCAIS e OUTROS. "
                "Os nomes originais são preservados, com sufixos "
                "apenas quando existem nomes repetidos."
            )

            st.download_button(
                label="📥 BAIXAR ZIP COM TODOS OS RESULTADOS",
                data=zip_final.getvalue(),
                file_name="documentos_separados.zip",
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
    "Separador de Comprovantes e Notas Fiscais | "
    "Processamento de PDFs"
)

st.markdown("**Desenvolvido por Leto Milton**")
