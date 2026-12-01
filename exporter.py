import os
from datetime import datetime
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.pdfgen import canvas

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_number(num_pages)
            super().showPage()
        super().save()

    def draw_page_number(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#7F8C8D"))
        self.drawString(2 * cm, 1 * cm, "Lojas Nordestina — Relatório de Clientes Elegíveis para Convites")
        page_text = f"Página {self._pageNumber} de {page_count}"
        self.drawRightString(A4[0] - 2 * cm, 1 * cm, page_text)
        self.restoreState()

def exportar_excel(aprovados, reprovados, resumo, caminho_arquivo):
    """
    Gera uma planilha Excel (.xlsx) contendo estritamente as colunas solicitadas
    para a Mala Direta no Word:
    - NOME
    - APELIDO
    - CONTATO
    - CIDADE
    - BAIRRO
    - ENDEREÇO
    - PONTO_DE_REFERENCIA
    """
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    
    cor_verde_header = "27AE60"
    font_header = Font(name="Segoe UI", size=11, bold=True, color="FFFFFF")
    font_corpo = Font(name="Segoe UI", size=10)
    
    border_fina = Border(
        left=Side(style='thin', color='E0E0E0'),
        right=Side(style='thin', color='E0E0E0'),
        top=Side(style='thin', color='E0E0E0'),
        bottom=Side(style='thin', color='E0E0E0')
    )
    fill_zebra = PatternFill(start_color="F9FAFB", end_color="F9FAFB", fill_type="solid")
    
    # ==========================================
    # 1. ABA: APROVADOS (MALA DIRETA WORD)
    # ==========================================
    ws_aprov = wb.create_sheet(title="Aprovados - Mala Direta")
    
    # Exatamente as colunas para mala direta e auditoria
    headers_aprov = [
        "CODIGO", "NOME", "SEXO", "APELIDO", "CONTATO", "CIDADE", "BAIRRO", "ENDEREÇO", "PONTO_DE_REFERENCIA"
    ]
    ws_aprov.append(headers_aprov)
    
    for col_idx, _ in enumerate(headers_aprov, 1):
        cell = ws_aprov.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = PatternFill(start_color=cor_verde_header, end_color=cor_verde_header, fill_type="solid")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    
    # Ordenar aprovados em ordem alfabética de A a Z
    aprovados_ordenados = sorted(
        aprovados, 
        key=lambda x: str(x.get("nome", "")).upper()
    )
    
    for row_idx, item in enumerate(aprovados_ordenados, 2):
        row_data = [
            item.get("codigo", ""),
            item.get("nome", ""),
            item.get("sexo", "-"),
            item.get("apelido", ""),
            item.get("fone", ""),
            item.get("cidade", ""),
            item.get("bairro", ""),
            item.get("endereco", ""),
            item.get("referencia", "")
        ]
        ws_aprov.append(row_data)
        
        is_zebra = (row_idx % 2 == 0)
        for col_idx in range(1, len(row_data) + 1):
            cell = ws_aprov.cell(row=row_idx, column=col_idx)
            cell.font = font_corpo
            cell.border = border_fina
            if is_zebra:
                cell.fill = fill_zebra
            if col_idx in [1, 3, 5, 6]:  # Código, Sexo, Contato e Cidade centralizados
                cell.alignment = Alignment(horizontal="center", vertical="center")
            else:
                cell.alignment = Alignment(horizontal="left", vertical="center")

    # ==========================================
    # 2. ABA: REPROVADOS (AUDITORIA)
    # ==========================================
    ws_reprov = wb.create_sheet(title="Reprovados - Auditoria")
    headers_reprov = [
        "CODIGO", "NOME", "MOTIVO_REPROVACAO", "CONTATO", "CIDADE", "BAIRRO", "ENDEREÇO"
    ]
    ws_reprov.append(headers_reprov)
    
    cor_vermelho_header = "C0392B"
    for col_idx, _ in enumerate(headers_reprov, 1):
        cell = ws_reprov.cell(row=1, column=col_idx)
        cell.font = font_header
        cell.fill = PatternFill(start_color=cor_vermelho_header, end_color=cor_vermelho_header, fill_type="solid")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        
    for row_idx, item in enumerate(reprovados, 2):
        row_data = [
            item.get("codigo", ""),
            item.get("nome", ""),
            item.get("motivos", ""),
            item.get("fone", ""),
            item.get("cidade", ""),
            item.get("bairro", ""),
            item.get("endereco", "")
        ]
        ws_reprov.append(row_data)
        
        is_zebra = (row_idx % 2 == 0)
        for col_idx in range(1, len(row_data) + 1):
            cell = ws_reprov.cell(row=row_idx, column=col_idx)
            cell.font = font_corpo
            cell.border = border_fina
            if is_zebra:
                cell.fill = fill_zebra
            if col_idx == 2:
                cell.font = Font(name="Segoe UI", size=10, bold=True, color="991B1B")

    # Auto-ajustar largura de colunas
    for ws in [ws_aprov, ws_reprov]:
        ws.row_dimensions[1].height = 26
        for col in ws.columns:
            max_len = 0
            col_letter = get_column_letter(col[0].column)
            for cell in col:
                val = str(cell.value or '')
                if len(val) > max_len:
                    max_len = len(val)
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 15), 55)
            
    wb.save(caminho_arquivo)
    return True

def exportar_pdf(aprovados, reprovados, resumo, caminho_arquivo, filial_nome="TODAS", cidade_nome="TODAS"):
    """
    Gera relatório em PDF para conferência executiva e logística de entrega com checkbox [ ].
    """
    doc = SimpleDocTemplate(
        caminho_arquivo,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.8 * cm,
        bottomMargin=1.8 * cm
    )
    
    styles = getSampleStyleSheet()
    
    style_titulo = ParagraphStyle(
        'TituloDoc',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=16,
        leading=20,
        textColor=colors.HexColor('#27AE60'),
        alignment=1
    )
    style_subtitulo = ParagraphStyle(
        'SubTituloDoc',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=colors.HexColor('#6B7280'),
        alignment=1
    )
    style_secao = ParagraphStyle(
        'SecaoDoc',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=15,
        textColor=colors.HexColor('#1E3A8A'),
        spaceBefore=10,
        spaceAfter=5
    )
    style_tabela = ParagraphStyle(
        'TextoTabela',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#1F2937')
    )
    style_tabela_bold = ParagraphStyle(
        'TextoTabelaBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor('#111827')
    )
    
    elements = []
    
    # Cabeçalho
    elements.append(Paragraph("LOJAS NORDESTINA", style_titulo))
    elements.append(Paragraph("RELATÓRIO DE CLIENTES ELEGÍVEIS PARA CONVITES DE CAMPANHA", ParagraphStyle('Sub', parent=style_titulo, fontSize=11, leading=15, textColor=colors.HexColor('#1E3A8A'))))
    elements.append(Paragraph(f"Filtro: Filial {filial_nome} | Cidade: {cidade_nome} | Emissão: {datetime.now().strftime('%d/%m/%Y às %H:%M')}", style_subtitulo))
    elements.append(Spacer(1, 10))
    
    # Cards de Resumo Executivo
    total_an = resumo.get('total_analisado', 0)
    total_ap = resumo.get('aprovados', 0)
    total_rp = resumo.get('reprovados', 0)
    pct_ap = resumo.get('percentual_aprovacao', 0.0)
    resp_my = resumo.get('com_respaldo_mysoft', 0)
    
    kpi_data = [
        [
            Paragraph(f"<b>Total Analisado</b><br/><font size='12' color='#1F2937'><b>{total_an}</b></font>", style_tabela),
            Paragraph(f"<b>Aprovados</b><br/><font size='12' color='#27AE60'><b>{total_ap}</b></font>", style_tabela),
            Paragraph(f"<b>Reprovados</b><br/><font size='12' color='#C0392B'><b>{total_rp}</b></font>", style_tabela),
            Paragraph(f"<b>Taxa Aprovação</b><br/><font size='12' color='#2980B9'><b>{pct_ap}%</b></font>", style_tabela),
            Paragraph(f"<b>Respaldo Legado</b><br/><font size='12' color='#8E44AD'><b>{resp_my}</b></font>", style_tabela),
        ]
    ]
    t_kpi = Table(kpi_data, colWidths=[3.5 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm])
    t_kpi.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F8FAFC')),
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#E2E8F0')),
        ('INNERGRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E2E8F0')),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(t_kpi)
    elements.append(Spacer(1, 12))
    
    # Agrupamento de Aprovados por Bairro para entrega
    elements.append(Paragraph("LISTAGEM DE ENTREGA POR BAIRRO / POVOADO (MALA DIRETA)", style_secao))
    elements.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#27AE60'), spaceAfter=8))
    
    grupos_bairro = {}
    for a in aprovados:
        bai = a.get("bairro") or "BAIRRO NÃO INFORMADO"
        grupos_bairro.setdefault(bai, []).append(a)
        
    for bairro_nome, lista in sorted(grupos_bairro.items()):
        elements.append(Paragraph(f"📍 <b>Bairro / Setor: {bairro_nome}</b> ({len(lista)} convites)", ParagraphStyle('BairroTit', fontName='Helvetica-Bold', fontSize=10, textColor=colors.HexColor('#1E3A8A'), spaceBefore=8, spaceAfter=4)))
        
        tabela_dados = [
            ["Entr.", "Nome do Cliente", "Sexo", "Apelido", "Endereço / Povoado", "Ponto de Referência", "Contato"]
        ]
        
        for c in sorted(lista, key=lambda x: str(x.get("nome", "")).upper()):
            tabela_dados.append([
                "[  ]",
                Paragraph(c.get("nome", ""), style_tabela_bold),
                Paragraph(c.get("sexo", "-"), style_tabela),
                Paragraph(c.get("apelido", ""), style_tabela),
                Paragraph(c.get("endereco", ""), style_tabela),
                Paragraph(c.get("referencia", ""), style_tabela),
                Paragraph(c.get("fone", ""), style_tabela)
            ])
            
        t_bairro = Table(tabela_dados, colWidths=[1.1 * cm, 4.6 * cm, 1.1 * cm, 2.6 * cm, 4.0 * cm, 2.9 * cm, 2.0 * cm])
        t_bairro.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#27AE60')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 4),
            ('TOPPADDING', (0, 0), (-1, 0), 4),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#E5E7EB')),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F9FAFB')]),
            ('TOPPADDING', (0, 1), (-1, -1), 3),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 3),
        ]))
        elements.append(t_bairro)
        elements.append(Spacer(1, 6))
        
    doc.build(elements, canvasmaker=NumberedCanvas)
    return True
