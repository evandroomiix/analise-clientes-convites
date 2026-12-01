import os
import sys
import threading
import subprocess
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import customtkinter as ctk
from PIL import Image

from config import (
    resource_path, DB_CONFIG, SQLITE_MYSOFT_PATH, DEFAULT_RULES, FILIAIS_MAP
)
from db_manager import (
    testar_conexoes, obter_cidades_e_bairros, buscar_candidatos_banco, 
    buscar_candidatos_arquivo, analisar_lote_clientes
)
from exporter import exportar_excel, exportar_pdf

# Configurações de Aparência
ctk.set_appearance_mode("Light")
ctk.set_default_color_theme("green")

COR_VERDE_NORDESTINA = ("#166534", "#34D399")
COR_VERDE_HOVER = ("#15803D", "#10B981")
COR_CANCELAR = "#DC2626"
COR_CANCELAR_HOVER = "#B91C1C"

PASTA_CONVITES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CONVITES_EXPORTADOS")
os.makedirs(PASTA_CONVITES, exist_ok=True)

class AppAnaliseClientes(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        # Janela principal
        self.title("Lojas Nordestina — Análise Inteligente de Clientes para Campanhas")
        self.geometry("1280x780")
        self.minsize(1050, 650)
        
        # Forçar Maximização persistente
        self.after(100, self._forcar_maximizacao)
        self.after(400, self._forcar_maximizacao)
            
        # Ícone
        ico_file = resource_path("app_icon.ico")
        if os.path.exists(ico_file):
            try:
                self.iconbitmap(ico_file)
            except Exception:
                pass
                
        # Estado dos dados
        self.candidatos_carregados = []
        self.aprovados = []
        self.reprovados = []
        self.resumo = {}
        self.totais_cidades = {}
        self.arquivo_selecionado = ""
        self.is_analisando = False
        self.cancelar_solicitado = False
        
        # Construir Interface
        self.construir_ui()
        
        # Inicializar conexões em thread separada
        threading.Thread(target=self.carregar_dados_iniciais, daemon=True).start()

    def _forcar_maximizacao(self):
        try:
            self.state("zoomed")
        except Exception:
            pass

    def construir_ui(self):
        self.main_container = ctk.CTkFrame(self, corner_radius=0)
        self.main_container.pack(fill="both", expand=True)
        
        # 1. HEADER
        self.criar_header()
        
        # 2. CORPO (FILTROS + RESULTADOS)
        self.content_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.content_frame.pack(fill="both", expand=True, padx=15, pady=(5, 10))
        
        self.criar_painel_filtros()
        self.criar_painel_resultados()
        
        # 3. RODAPÉ DE CRÉDITOS
        self.criar_rodape()

    def criar_header(self):
        self.header_frame = ctk.CTkFrame(self.main_container, height=85, corner_radius=0, fg_color=("#FFFFFF", "#0D1B15"), border_width=1, border_color=("#E2E8F0", "#1F3A2E"))
        self.header_frame.pack(fill="x", padx=0, pady=(0, 10))
        self.header_frame.pack_propagate(False)
        
        inner_header = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        inner_header.pack(fill="both", expand=True, padx=20, pady=8)
        
        logo_path = resource_path("logo_header.png")
        if os.path.exists(logo_path):
            try:
                pil_img = Image.open(logo_path)
                w, h = pil_img.size
                ratio = 52.0 / h
                new_w = int(w * ratio)
                self.logo_img = ctk.CTkImage(pil_img, size=(new_w, 52))
                lbl_logo = ctk.CTkLabel(inner_header, image=self.logo_img, text="")
                lbl_logo.pack(side="left", padx=(0, 15))
            except Exception:
                pass
                
        tit_box = ctk.CTkFrame(inner_header, fg_color="transparent")
        tit_box.pack(side="left", fill="y")
        
        lbl_titulo = ctk.CTkLabel(
            tit_box, 
            text="ANÁLISE DE ELEGIBILIDADE DE CLIENTES", 
            font=ctk.CTkFont(family="Segoe UI", size=18, weight="bold"),
            text_color=COR_VERDE_NORDESTINA
        )
        lbl_titulo.pack(anchor="w")
        
        lbl_sub = ctk.CTkLabel(
            tit_box, 
            text="Cruzamento em Tempo Real: iCompany + Respaldo Histórico MySoft | Mala Direta e Convites", 
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#64748B"
        )
        lbl_sub.pack(anchor="w")
        
        lbl_autor = ctk.CTkLabel(
            tit_box, 
            text="Desenvolvido por Evandro Magno", 
            font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            text_color="#3B82F6"
        )
        lbl_autor.pack(anchor="w")
        
        right_box = ctk.CTkFrame(inner_header, fg_color="transparent")
        right_box.pack(side="right", fill="y", padx=5)
        
        self.switch_tema = ctk.CTkSwitch(
            right_box,
            text="Modo Escuro",
            command=self.alternar_tema,
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            progress_color=COR_VERDE_NORDESTINA
        )
        self.switch_tema.pack(side="top", anchor="e", pady=(0, 6))
        
        status_box = ctk.CTkFrame(right_box, fg_color="transparent")
        status_box.pack(side="bottom", anchor="e")
        
        self.badge_icomp = ctk.CTkLabel(
            status_box,
            text="● iCompany (Servidor Central) [CONECTANDO...]",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#D97706",
            fg_color="#FEF3C7",
            corner_radius=6,
            padx=10,
            pady=4
        )
        self.badge_icomp.pack(side="left", padx=4)
        
        self.badge_mysoft = ctk.CTkLabel(
            status_box,
            text="● MySoft (Base Histórica) [VERIFICANDO...]",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#D97706",
            fg_color="#FEF3C7",
            corner_radius=6,
            padx=4,
            pady=4
        )
        self.badge_mysoft.pack(side="left", padx=4)

    def alternar_tema(self):
        if self.switch_tema.get():
            ctk.set_appearance_mode("Dark")
            self.switch_tema.configure(text="Modo Claro")
            self._aplicar_estilo_tabelas(modo_escuro=True)
            self.kpi_total.configure(text_color="#F0FDF4")
        else:
            ctk.set_appearance_mode("Light")
            self.switch_tema.configure(text="Modo Escuro")
            self._aplicar_estilo_tabelas(modo_escuro=False)
            self.kpi_total.configure(text_color="#0F172A")

    def _aplicar_estilo_tabelas(self, modo_escuro=False):
        style = ttk.Style()
        if modo_escuro:
            bg_tree = "#0D1B15"
            fg_tree = "#F0FDF4"
            bg_head = "#13261E"
            fg_head = "#34D399"
            field_bg = "#0D1B15"
            select_bg = "#1F3A2E"
            select_fg = "#34D399"
        else:
            bg_tree = "#FFFFFF"
            fg_tree = "#0F172A"
            bg_head = "#DCFCE7"
            fg_head = "#166534"
            field_bg = "#FFFFFF"
            select_bg = "#DCFCE7"
            select_fg = "#166534"
            
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=bg_tree,
            foreground=fg_tree,
            fieldbackground=field_bg,
            rowheight=26,
            font=("Segoe UI", 9),
            borderwidth=0,
        )
        style.map("Treeview", background=[("selected", select_bg)], foreground=[("selected", select_fg)])
        style.configure(
            "Treeview.Heading",
            background=bg_head,
            foreground=fg_head,
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padding=(5, 5)
        )

    def criar_painel_filtros(self):
        self.painel_filtros = ctk.CTkScrollableFrame(
            self.content_frame, 
            width=345, 
            corner_radius=12
        )
        self.painel_filtros.pack(side="left", fill="y", padx=(0, 10), pady=0)
        
        lbl_filtros_tit = ctk.CTkLabel(
            self.painel_filtros, 
            text="⚙️ Origem e Parâmetros", 
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold")
        )
        lbl_filtros_tit.pack(anchor="w", padx=15, pady=(15, 10))
        
        lbl_origem = ctk.CTkLabel(
            self.painel_filtros, 
            text="Origem dos Clientes:", 
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold")
        )
        lbl_origem.pack(anchor="w", padx=15, pady=(5, 3))
        
        self.origem_var = ctk.StringVar(value="banco")
        self.seg_origem = ctk.CTkSegmentedButton(
            self.painel_filtros,
            values=["Puxar do Banco", "Importar Arquivo"],
            variable=self.origem_var,
            command=self.alternar_origem,
            selected_color=COR_VERDE_NORDESTINA,
            selected_hover_color=COR_VERDE_HOVER
        )
        self.seg_origem.pack(fill="x", padx=15, pady=(0, 10))
        
        # --- SEÇÃO A: FILTROS DO BANCO ---
        self.frame_filtro_banco = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        self.frame_filtro_banco.pack(fill="x", padx=0, pady=0)
        
        # Filial
        ctk.CTkLabel(self.frame_filtro_banco, text="Filial:", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold")).pack(anchor="w", padx=15, pady=(2, 2))
        filiais_display = [f["nome"] for f in FILIAIS_MAP]
        self.combo_filial = ctk.CTkComboBox(
            self.frame_filtro_banco, 
            values=filiais_display, 
            command=self.ao_mudar_filial,
            height=32
        )
        self.combo_filial.set("00 - VIANA (MATRIZ)")
        self.combo_filial.pack(fill="x", padx=15, pady=(0, 6))
        
        # Cidade
        ctk.CTkLabel(self.frame_filtro_banco, text="Cidade:", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold")).pack(anchor="w", padx=15, pady=(2, 2))
        self.combo_cidade = ctk.CTkComboBox(
            self.frame_filtro_banco, 
            values=["VIANA", "TODAS AS CIDADES"], 
            command=self.ao_mudar_cidade,
            height=32
        )
        self.combo_cidade.set("VIANA")
        self.combo_cidade.pack(fill="x", padx=15, pady=(0, 4))
        
        # Badge de Total de Clientes na Cidade
        self.lbl_total_cidade = ctk.CTkLabel(
            self.frame_filtro_banco,
            text="📍 Carregando total na cidade...",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#2563EB",
            fg_color=("#EFF6FF", "#1E293B"),
            corner_radius=6,
            padx=10,
            pady=4
        )
        self.lbl_total_cidade.pack(fill="x", padx=15, pady=(0, 8))
        
        # Bairro / Povoado
        ctk.CTkLabel(self.frame_filtro_banco, text="Bairro ou Povoado (Opcional):", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold")).pack(anchor="w", padx=15, pady=(2, 2))
        self.combo_bairro = ctk.CTkComboBox(
            self.frame_filtro_banco, 
            values=["TODOS OS BAIRROS / POVOADOS"], 
            height=32
        )
        self.combo_bairro.set("TODOS OS BAIRROS / POVOADOS")
        self.combo_bairro.pack(fill="x", padx=15, pady=(0, 6))
        
        # Limite
        ctk.CTkLabel(self.frame_filtro_banco, text="Limite de Clientes para Analisar:", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold")).pack(anchor="w", padx=15, pady=(2, 2))
        self.combo_limite = ctk.CTkComboBox(
            self.frame_filtro_banco, 
            values=["1.000 clientes", "2.000 clientes", "5.000 clientes", "10.000 clientes", "Sem Limite (Todos)"],
            height=32
        )
        self.combo_limite.set("2.000 clientes")
        self.combo_limite.pack(fill="x", padx=15, pady=(0, 10))

        # --- SEÇÃO B: IMPORTAR ARQUIVO ---
        self.frame_importar = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        
        self.btn_escolher_arq = ctk.CTkButton(
            self.frame_importar,
            text="📁 Selecionar Arquivo (CSV / Excel)",
            fg_color="#3B82F6",
            hover_color="#2563EB",
            command=self.selecionar_arquivo,
            height=36
        )
        self.btn_escolher_arq.pack(fill="x", padx=15, pady=(5, 5))
        
        self.lbl_nome_arq = ctk.CTkLabel(
            self.frame_importar,
            text="Nenhum arquivo selecionado",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#64748B",
            wraplength=290
        )
        self.lbl_nome_arq.pack(anchor="w", padx=15, pady=(0, 10))
        
        # Divisor
        ctk.CTkFrame(self.painel_filtros, height=1, fg_color="#E2E8F0").pack(fill="x", padx=15, pady=8)
        
        # --- REGRAS DE CRIVO ---
        f_topo_regras = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        f_topo_regras.pack(fill="x", padx=15, pady=(5, 8))
        
        lbl_regras = ctk.CTkLabel(
            f_topo_regras, 
            text="🎯 Regras de Crivo", 
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold")
        )
        lbl_regras.pack(side="left")
        
        btn_reset_padrao = ctk.CTkButton(
            f_topo_regras,
            text="↺ Padrão",
            width=65,
            height=24,
            font=ctk.CTkFont(size=10, weight="bold"),
            fg_color="#64748B",
            hover_color="#475569",
            command=self.restaurar_regras_padrao
        )
        btn_reset_padrao.pack(side="right")
        
        # 1. Idade Máxima
        f_regra_idade = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        f_regra_idade.pack(fill="x", padx=15, pady=3)
        ctk.CTkLabel(f_regra_idade, text="Idade Máxima Permitida:", font=ctk.CTkFont(size=11)).pack(side="left")
        self.entry_idade_max = ctk.CTkEntry(f_regra_idade, width=65, height=28, justify="center")
        self.entry_idade_max.insert(0, str(DEFAULT_RULES["MAX_IDADE"]))
        self.entry_idade_max.pack(side="right")
        
        # 2. Tolerância / Carência dias de débito
        f_regra_car = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        f_regra_car.pack(fill="x", padx=15, pady=3)
        ctk.CTkLabel(f_regra_car, text="Carência Débito Vencido (dias):", font=ctk.CTkFont(size=11)).pack(side="left")
        self.entry_carencia = ctk.CTkEntry(f_regra_car, width=65, height=28, justify="center")
        self.entry_carencia.insert(0, str(DEFAULT_RULES["CARENCIA_DIAS_DEBITO"]))
        self.entry_carencia.pack(side="right")
        
        # 3. Mínimo de Compras (iCompany + MySoft)
        f_regra_min_comp = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        f_regra_min_comp.pack(fill="x", padx=15, pady=3)
        ctk.CTkLabel(f_regra_min_comp, text="Mínimo de Compras (Qtd):", font=ctk.CTkFont(size=11)).pack(side="left")
        self.entry_min_compras = ctk.CTkEntry(f_regra_min_comp, width=65, height=28, justify="center")
        self.entry_min_compras.insert(0, str(DEFAULT_RULES["MIN_COMPRAS"]))
        self.entry_min_compras.pack(side="right")
        
        # 4. Média Máxima de Atraso
        f_regra_atr = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        f_regra_atr.pack(fill="x", padx=15, pady=3)
        ctk.CTkLabel(f_regra_atr, text="Média Máx. Atraso (dias):", font=ctk.CTkFont(size=11)).pack(side="left")
        self.entry_max_atr = ctk.CTkEntry(f_regra_atr, width=65, height=28, justify="center")
        self.entry_max_atr.insert(0, str(int(DEFAULT_RULES["MAX_MEDIA_ATRASO"])))
        self.entry_max_atr.pack(side="right")
        
        # Divisor
        ctk.CTkFrame(self.painel_filtros, height=1, fg_color="#E2E8F0").pack(fill="x", padx=15, pady=12)
        
        # BOTÕES DE AÇÃO: INICIAR E PARAR
        f_botoes_acao = ctk.CTkFrame(self.painel_filtros, fg_color="transparent")
        f_botoes_acao.pack(fill="x", padx=15, pady=(5, 8))
        
        self.btn_iniciar = ctk.CTkButton(
            f_botoes_acao,
            text="▶ INICIAR ANÁLISE",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=COR_VERDE_NORDESTINA,
            hover_color=COR_VERDE_HOVER,
            command=self.iniciar_analise,
            height=42,
            corner_radius=8
        )
        self.btn_iniciar.pack(side="left", fill="x", expand=True, padx=(0, 5))
        
        self.btn_parar = ctk.CTkButton(
            f_botoes_acao,
            text="⏹ PARAR",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=COR_CANCELAR,
            hover_color=COR_CANCELAR_HOVER,
            command=self.parar_analise,
            height=42,
            width=85,
            corner_radius=8,
            state="disabled"
        )
        self.btn_parar.pack(side="right")
        
        # Barra de Progresso
        self.progress_bar = ctk.CTkProgressBar(self.painel_filtros, height=8, corner_radius=4, progress_color=COR_VERDE_NORDESTINA)
        self.progress_bar.set(0.0)
        self.progress_bar.pack(fill="x", padx=15, pady=(5, 5))
        
        self.lbl_status_progresso = ctk.CTkLabel(
            self.painel_filtros,
            text="Pronto para iniciar.",
            font=ctk.CTkFont(family="Segoe UI", size=11),
            text_color="#64748B"
        )
        self.lbl_status_progresso.pack(anchor="w", padx=15, pady=(0, 15))

    def restaurar_regras_padrao(self):
        self.entry_idade_max.delete(0, "end")
        self.entry_idade_max.insert(0, str(DEFAULT_RULES["MAX_IDADE"]))
        
        self.entry_carencia.delete(0, "end")
        self.entry_carencia.insert(0, str(DEFAULT_RULES["CARENCIA_DIAS_DEBITO"]))
        
        self.entry_min_compras.delete(0, "end")
        self.entry_min_compras.insert(0, str(DEFAULT_RULES["MIN_COMPRAS"]))
        
        self.entry_max_atr.delete(0, "end")
        self.entry_max_atr.insert(0, str(int(DEFAULT_RULES["MAX_MEDIA_ATRASO"])))

    def criar_painel_resultados(self):
        self.painel_resultados = ctk.CTkFrame(self.content_frame, fg_color="transparent")
        self.painel_resultados.pack(side="left", fill="both", expand=True)
        
        # 1. CARDS DE INDICADORES (KPIs)
        self.criar_cards_kpis()
        
        # 2. TABVIEW (APROVADOS / REPROVADOS)
        self.tabview = ctk.CTkTabview(self.painel_resultados, corner_radius=12)
        self.tabview.pack(fill="both", expand=True, pady=(8, 10))
        
        self.tab_aprovados = self.tabview.add("Clientes Aprovados para Convite")
        self.tab_reprovados = self.tabview.add("Clientes Reprovados (Auditoria)")
        
        self.construir_tabela_aprovados()
        self.construir_tabela_reprovados()
        self._aplicar_estilo_tabelas(modo_escuro=False)
        
        # 3. BARRA INFERIOR DE EXPORTAÇÃO
        self.criar_barra_exportacao()

    def criar_cards_kpis(self):
        cards_frame = ctk.CTkFrame(self.painel_resultados, fg_color="transparent")
        cards_frame.pack(fill="x", pady=(0, 4))
        
        for i in range(5):
            cards_frame.grid_columnconfigure(i, weight=1)
            
        self.kpi_total = self.criar_card_individual(cards_frame, 0, "Total Analisado", "0", ("#1E293B", "#F8FAFC"))
        self.kpi_aprovados = self.criar_card_individual(cards_frame, 1, "Aprovados (Convites)", "0", COR_VERDE_NORDESTINA)
        self.kpi_reprovados = self.criar_card_individual(cards_frame, 2, "Reprovados", "0", "#C0392B")
        self.kpi_taxa = self.criar_card_individual(cards_frame, 3, "Taxa de Aprovação", "0.0%", "#2980B9")
        self.kpi_mysoft = self.criar_card_individual(cards_frame, 4, "Respaldo MySoft", "0", "#8E44AD")

    def criar_card_individual(self, parent, col, titulo, valor_inicial, cor_texto):
        f = ctk.CTkFrame(parent, corner_radius=10, border_width=1, border_color=("#CBD5E1", "#334155"))
        f.grid(row=0, column=col, padx=4, sticky="nsew")
        
        lbl_tit = ctk.CTkLabel(f, text=titulo, font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color="#64748B")
        lbl_tit.pack(anchor="w", padx=12, pady=(8, 2))
        
        lbl_val = ctk.CTkLabel(f, text=valor_inicial, font=ctk.CTkFont(family="Segoe UI", size=20, weight="bold"), text_color=cor_texto)
        lbl_val.pack(anchor="w", padx=12, pady=(0, 8))
        return lbl_val

    def construir_tabela_aprovados(self):
        top_bar = ctk.CTkFrame(self.tab_aprovados, fg_color="transparent")
        top_bar.pack(fill="x", padx=10, pady=(5, 6))
        
        ctk.CTkLabel(top_bar, text="🔍 Buscar Aprovado:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 5))
        self.entry_busca_aprov = ctk.CTkEntry(top_bar, placeholder_text="Nome, bairro, povoado ou endereço...", width=320, height=30)
        self.entry_busca_aprov.pack(side="left", padx=5)
        self.entry_busca_aprov.bind("<KeyRelease>", self.filtrar_tabela_aprovados)
        
        self.lbl_contador_aprov = ctk.CTkLabel(top_bar, text="0 clientes listados (A-Z)", text_color="#64748B", font=ctk.CTkFont(size=11))
        self.lbl_contador_aprov.pack(side="right", padx=10)
        
        tree_frame = ctk.CTkFrame(self.tab_aprovados, fg_color="transparent")
        tree_frame.pack(fill="both", expand=True, padx=10, pady=(0, 5))
        
        # Colunas com Código e Sexo
        colunas = ("codigo", "nome", "sexo", "bairro", "endereco", "cidade", "referencia", "fone", "idade", "compras", "media_atr", "mysoft")
        self.tree_aprov = ttk.Treeview(tree_frame, columns=colunas, show="headings", selectmode="browse")
        
        self.tree_aprov.heading("codigo", text="Código", anchor="center")
        self.tree_aprov.heading("nome", text="Nome do Cliente (A-Z)", anchor="w")
        self.tree_aprov.heading("sexo", text="Sexo", anchor="center")
        self.tree_aprov.heading("bairro", text="Bairro / Setor", anchor="w")
        self.tree_aprov.heading("endereco", text="Endereço / Povoado", anchor="w")
        self.tree_aprov.heading("cidade", text="Cidade", anchor="center")
        self.tree_aprov.heading("referencia", text="Ponto Ref. / Apelido", anchor="w")
        self.tree_aprov.heading("fone", text="Telefone / Contato", anchor="center")
        self.tree_aprov.heading("idade", text="Idade", anchor="center")
        self.tree_aprov.heading("compras", text="Compras", anchor="center")
        self.tree_aprov.heading("media_atr", text="Média Atr.", anchor="center")
        self.tree_aprov.heading("mysoft", text="Respaldo MySoft", anchor="center")
        
        self.tree_aprov.column("codigo", width=75, minwidth=60, anchor="center")
        self.tree_aprov.column("nome", width=220, minwidth=180, anchor="w")
        self.tree_aprov.column("sexo", width=45, minwidth=40, anchor="center")
        self.tree_aprov.column("bairro", width=140, minwidth=110, anchor="w")
        self.tree_aprov.column("endereco", width=200, minwidth=150, anchor="w")
        self.tree_aprov.column("cidade", width=100, minwidth=80, anchor="center")
        self.tree_aprov.column("referencia", width=160, minwidth=120, anchor="w")
        self.tree_aprov.column("fone", width=120, minwidth=90, anchor="center")
        self.tree_aprov.column("idade", width=55, minwidth=45, anchor="center")
        self.tree_aprov.column("compras", width=65, minwidth=55, anchor="center")
        self.tree_aprov.column("media_atr", width=75, minwidth=65, anchor="center")
        self.tree_aprov.column("mysoft", width=95, minwidth=85, anchor="center")
        
        sb_y = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree_aprov.yview)
        sb_x = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree_aprov.xview)
        self.tree_aprov.configure(yscrollcommand=sb_y.set, xscrollcommand=sb_x.set)
        
        self.tree_aprov.pack(side="left", fill="both", expand=True)
        sb_y.pack(side="right", fill="y")
        sb_x.pack(side="bottom", fill="x")

    def construir_tabela_reprovados(self):
        top_bar = ctk.CTkFrame(self.tab_reprovados, fg_color="transparent")
        top_bar.pack(fill="x", padx=10, pady=(5, 6))
        
        ctk.CTkLabel(top_bar, text="🔍 Buscar Reprovado:", font=ctk.CTkFont(weight="bold")).pack(side="left", padx=(0, 5))
        self.entry_busca_reprov = ctk.CTkEntry(top_bar, placeholder_text="Nome, cidade ou motivo...", width=320, height=30)
        self.entry_busca_reprov.pack(side="left", padx=5)
        self.entry_busca_reprov.bind("<KeyRelease>", self.filtrar_tabela_reprovados)
        
        self.lbl_contador_reprov = ctk.CTkLabel(top_bar, text="0 clientes listados (A-Z)", text_color="#64748B", font=ctk.CTkFont(size=11))
        self.lbl_contador_reprov.pack(side="right", padx=10)
        
        tree_frame = ctk.CTkFrame(self.tab_reprovados, fg_color="transparent")
        tree_frame.pack(fill="both", expand=True, padx=10, pady=(0, 5))
        
        # Colunas com Código e Sexo
        colunas = ("codigo", "nome", "sexo", "motivo", "debito", "idade", "compras", "media_atr", "bairro", "cidade")
        self.tree_reprov = ttk.Treeview(tree_frame, columns=colunas, show="headings", selectmode="browse")
        
        self.tree_reprov.heading("codigo", text="Código", anchor="center")
        self.tree_reprov.heading("nome", text="Nome do Cliente (A-Z)", anchor="w")
        self.tree_reprov.heading("sexo", text="Sexo", anchor="center")
        self.tree_reprov.heading("motivo", text="Motivo da Reprovação", anchor="w")
        self.tree_reprov.heading("debito", text="Débito Vencido", anchor="center")
        self.tree_reprov.heading("idade", text="Idade", anchor="center")
        self.tree_reprov.heading("compras", text="Compras", anchor="center")
        self.tree_reprov.heading("media_atr", text="Média Atr.", anchor="center")
        self.tree_reprov.heading("bairro", text="Bairro / Povoado", anchor="w")
        self.tree_reprov.heading("cidade", text="Cidade", anchor="center")
        
        self.tree_reprov.column("codigo", width=75, minwidth=60, anchor="center")
        self.tree_reprov.column("nome", width=220, minwidth=180, anchor="w")
        self.tree_reprov.column("sexo", width=45, minwidth=40, anchor="center")
        self.tree_reprov.column("motivo", width=340, minwidth=250, anchor="w")
        self.tree_reprov.column("debito", width=110, minwidth=90, anchor="center")
        self.tree_reprov.column("idade", width=55, minwidth=45, anchor="center")
        self.tree_reprov.column("compras", width=65, minwidth=55, anchor="center")
        self.tree_reprov.column("media_atr", width=75, minwidth=65, anchor="center")
        self.tree_reprov.column("bairro", width=140, minwidth=110, anchor="w")
        self.tree_reprov.column("cidade", width=100, minwidth=80, anchor="center")
        
        sb_y = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree_reprov.yview)
        sb_x = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree_reprov.xview)
        self.tree_reprov.configure(yscrollcommand=sb_y.set, xscrollcommand=sb_x.set)
        
        self.tree_reprov.pack(side="left", fill="both", expand=True)
        sb_y.pack(side="right", fill="y")
        sb_x.pack(side="bottom", fill="x")

    def criar_barra_exportacao(self):
        f_export = ctk.CTkFrame(self.painel_resultados, height=52, corner_radius=10)
        f_export.pack(fill="x", pady=(0, 0))
        f_export.pack_propagate(False)
        
        inner = ctk.CTkFrame(f_export, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=15, pady=8)
        
        lbl_info = ctk.CTkLabel(
            inner, 
            text="Formatos de Saída:", 
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color="#64748B"
        )
        lbl_info.pack(side="left", padx=(0, 15))
        
        self.btn_exportar_excel = ctk.CTkButton(
            inner,
            text="Exportar Planilha Excel (Mala Direta Word)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color=("#166534", "#34D399"),
            hover_color=("#15803D", "#10B981"),
            text_color=("#FFFFFF", "#052E16"),
            command=self.acao_exportar_excel,
            height=34
        )
        self.btn_exportar_excel.pack(side="left", padx=6)
        
        self.btn_exportar_pdf = ctk.CTkButton(
            inner,
            text="Gerar Relatório em PDF (Lista de Entrega)",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            fg_color="#D97706",
            hover_color="#B45309",
            command=self.acao_exportar_pdf,
            height=34
        )
        self.btn_exportar_pdf.pack(side="left", padx=6)
        
        # Botão renomeado para "Pasta dos Convites"
        self.btn_abrir_pasta = ctk.CTkButton(
            inner,
            text="Pasta dos Convites",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            fg_color=("#64748B", "#13261E"),
            hover_color=("#475569", "#1F3A2E"),
            command=self.acao_abrir_pasta,
            height=34,
            width=140
        )
        self.btn_abrir_pasta.pack(side="right", padx=6)

    def criar_rodape(self):
        f_rodape = ctk.CTkFrame(self.main_container, height=26, corner_radius=0, fg_color="transparent")
        f_rodape.pack(fill="x", padx=20, pady=(0, 6))
        
        ctk.CTkLabel(
            f_rodape, 
            text="Lojas Nordestina © 2026 — Todos os direitos reservados", 
            font=ctk.CTkFont(size=10),
            text_color="#94A3B8"
        ).pack(side="left")
        
        ctk.CTkLabel(
            f_rodape, 
            text="Desenvolvido por Evandro Magno", 
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color="#64748B"
        ).pack(side="right")

    # ========================================================
    # LÓGICA DE EVENTOS
    # ========================================================
    def alternar_origem(self, valor):
        if valor == "Puxar do Banco":
            self.frame_importar.pack_forget()
            self.frame_filtro_banco.pack(fill="x", padx=0, pady=0, before=self.btn_iniciar.master.winfo_children()[0].master.winfo_children()[3])
        else:
            self.frame_filtro_banco.pack_forget()
            self.frame_importar.pack(fill="x", padx=0, pady=0, before=self.btn_iniciar.master.winfo_children()[0].master.winfo_children()[3])

    def carregar_dados_iniciais(self):
        status = testar_conexoes()
        if status["icompany"]:
            self.badge_icomp.configure(
                text="● iCompany (Servidor Central) [ONLINE]",
                text_color="#15803D",
                fg_color="#DCFCE7"
            )
        else:
            self.badge_icomp.configure(
                text="● iCompany: ERRO CONEXÃO",
                text_color="#B91C1C",
                fg_color="#FEE2E2"
            )
            
        bases_ativas = []
        if status.get("mysoft"): bases_ativas.append("MySoft")
        if status.get("cic"): bases_ativas.append("CIC")
        
        if bases_ativas:
            self.badge_mysoft.configure(
                text=f"● Legado ({' + '.join(bases_ativas)}) [ATIVO]",
                text_color="#15803D",
                fg_color="#DCFCE7"
            )
        else:
            self.badge_mysoft.configure(
                text="● Legado: Bases Inativas",
                text_color="#B91C1C",
                fg_color="#FEE2E2"
            )
            
        cidades, totais_cid, bairros = obter_cidades_e_bairros("00")
        self.totais_cidades = totais_cid
        
        if cidades:
            self.combo_cidade.configure(values=["TODAS AS CIDADES"] + cidades)
            if "VIANA" in cidades:
                self.combo_cidade.set("VIANA")
                total_viana = totais_cid.get("VIANA", 0)
                self.lbl_total_cidade.configure(text=f"📍 Total em Viana: {total_viana:,} clientes cadastrados".replace(",", "."))
        if bairros:
            self.combo_bairro.configure(values=["TODOS OS BAIRROS / POVOADOS"] + bairros)

    def ao_mudar_filial(self, valor_escolhido):
        cod = valor_escolhido.split(" - ")[0].strip()
        cidades, totais_cid, bairros = obter_cidades_e_bairros(cod)
        self.totais_cidades = totais_cid
        
        if cidades:
            self.combo_cidade.configure(values=["TODAS AS CIDADES"] + cidades)
            self.combo_cidade.set(cidades[0])
            total_prim = totais_cid.get(cidades[0], 0)
            self.lbl_total_cidade.configure(text=f"📍 Total em {cidades[0]}: {total_prim:,} clientes cadastrados".replace(",", "."))
        if bairros:
            self.combo_bairro.configure(values=["TODOS OS BAIRROS / POVOADOS"] + bairros)
            self.combo_bairro.set("TODOS OS BAIRROS / POVOADOS")

    def ao_mudar_cidade(self, valor_escolhido):
        if valor_escolhido == "TODAS AS CIDADES":
            total_geral = sum(self.totais_cidades.values())
            self.lbl_total_cidade.configure(text=f"📍 Total geral: {total_geral:,} clientes cadastrados".replace(",", "."))
        else:
            total_cid = self.totais_cidades.get(valor_escolhido, 0)
            self.lbl_total_cidade.configure(text=f"📍 Total em {valor_escolhido}: {total_cid:,} clientes cadastrados".replace(",", "."))

    def selecionar_arquivo(self):
        caminho = filedialog.askopenfilename(
            title="Selecione o arquivo de clientes para análise",
            filetypes=[("Arquivos Suportados", "*.csv;*.xlsx;*.xls"), ("CSV (*.csv)", "*.csv"), ("Excel (*.xlsx)", "*.xlsx")]
        )
        if caminho:
            self.arquivo_selecionado = caminho
            nome = os.path.basename(caminho)
            self.lbl_nome_arq.configure(text=f"Arquivo: {nome}", text_color="#1E293B")

    def parar_analise(self):
        if self.is_analisando:
            self.cancelar_solicitado = True
            self.lbl_status_progresso.configure(text="Cancelando... Interrompendo no próximo bloco.")
            self.btn_parar.configure(state="disabled", text="PARANDO...")

    def iniciar_analise(self):
        if self.is_analisando:
            return
            
        try:
            max_idade = int(self.entry_idade_max.get().strip())
            carencia = int(self.entry_carencia.get().strip())
            min_comp = int(self.entry_min_compras.get().strip())
            max_atr = float(self.entry_max_atr.get().strip())
        except ValueError:
            messagebox.showwarning("Aviso", "Verifique os valores numéricos dos parâmetros de crivo!")
            return
            
        regras = {
            "MAX_IDADE": max_idade,
            "CARENCIA_DIAS_DEBITO": carencia,
            "MIN_COMPRAS": min_comp,
            "MAX_MEDIA_ATRASO": max_atr,
            "MAX_TAXA_ATRASO_GRAVE": 35.0
        }
        
        self.is_analisando = True
        self.cancelar_solicitado = False
        self.btn_iniciar.configure(state="disabled", text="⏳ ANALISANDO...")
        self.btn_parar.configure(state="normal", text="⏹ PARAR")
        self.progress_bar.set(0.05)
        self.lbl_status_progresso.configure(text="Carregando clientes candidatos...")
        
        threading.Thread(target=self._executar_analise_thread, args=(regras,), daemon=True).start()

    def _executar_analise_thread(self, regras):
        try:
            origem = self.origem_var.get()
            if origem == "Importar Arquivo":
                if not self.arquivo_selecionado:
                    self.after(0, lambda: messagebox.showwarning("Aviso", "Por favor, selecione um arquivo CSV ou Excel primeiro!"))
                    self.after(0, self._finalizar_analise_ui)
                    return
                candidatos = buscar_candidatos_arquivo(self.arquivo_selecionado)
            else:
                filial_sel = self.combo_filial.get().split(" - ")[0].strip()
                cidade_sel = self.combo_cidade.get().strip()
                bairro_sel = self.combo_bairro.get().strip()
                
                limite_str = self.combo_limite.get()
                limit = None
                if "1.000" in limite_str: limit = 1000
                elif "2.000" in limite_str: limit = 2000
                elif "5.000" in limite_str: limit = 5000
                elif "10.000" in limite_str: limit = 10000
                
                candidatos = buscar_candidatos_banco(
                    filial=filial_sel,
                    cidade=cidade_sel,
                    bairro=bairro_sel if bairro_sel != "TODOS OS BAIRROS / POVOADOS" else None,
                    limit=limit
                )
                
            if not candidatos:
                self.after(0, lambda: messagebox.showinfo("Informação", "Nenhum cliente encontrado com os filtros selecionados."))
                self.after(0, self._finalizar_analise_ui)
                return
                
            def progresso_cb(proc, total, n_aprov, n_reprov):
                pct = proc / total
                texto = f"Analisando: {proc}/{total} clientes ({n_aprov} aprovados, {n_reprov} reprovados)..."
                self.after(0, lambda: (self.progress_bar.set(pct), self.lbl_status_progresso.configure(text=texto)))
                
            def checar_cancelar():
                return self.cancelar_solicitado
                
            aprovados, reprovados, resumo = analisar_lote_clientes(
                candidatos, 
                regras=regras, 
                callback_progresso=progresso_cb,
                checar_cancelamento=checar_cancelar
            )
            
            self.aprovados = aprovados
            self.reprovados = reprovados
            self.resumo = resumo
            
            self.after(0, self._atualizar_tabelas_e_kpis)
            
        except Exception as e:
            err_msg = str(e)
            self.after(0, lambda: messagebox.showerror("Erro na Análise", f"Ocorreu um erro durante a análise:\n{err_msg}"))
        finally:
            self.after(0, self._finalizar_analise_ui)

    def _finalizar_analise_ui(self):
        self.is_analisando = False
        self.btn_iniciar.configure(state="normal", text="▶ INICIAR ANÁLISE")
        self.btn_parar.configure(state="disabled", text="⏹ PARAR")
        self.progress_bar.set(1.0 if not self.cancelar_solicitado else self.progress_bar.get())
        if self.cancelar_solicitado:
            self.lbl_status_progresso.configure(text="Análise interrompida pelo usuário.")
        else:
            self.lbl_status_progresso.configure(text="Análise concluída com sucesso!")

    def _atualizar_tabelas_e_kpis(self):
        self.kpi_total.configure(text=str(self.resumo.get("total_analisado", 0)))
        self.kpi_aprovados.configure(text=str(self.resumo.get("aprovados", 0)))
        self.kpi_reprovados.configure(text=str(self.resumo.get("reprovados", 0)))
        self.kpi_taxa.configure(text=f"{self.resumo.get('percentual_aprovacao', 0.0)}%")
        self.kpi_mysoft.configure(text=str(self.resumo.get("com_respaldo_mysoft", 0)))
        
        # 1. TABELA APROVADOS (ORDEM ALFABÉTICA A-Z)
        for item in self.tree_aprov.get_children():
            self.tree_aprov.delete(item)
            
        aprov_alfabetico = sorted(self.aprovados, key=lambda x: str(x.get("nome", "")).upper())
        for c in aprov_alfabetico:
            ref_txt = c.get("referencia", "") or c.get("apelido", "")
            end_display = c.get("endereco", "")
            if end_display in [',', '.', '-', ';']:
                end_display = ""
                
            self.tree_aprov.insert("", "end", values=(
                c.get("codigo", ""),
                c.get("nome", ""),
                c.get("sexo", "-"),
                c.get("bairro", "NÃO INFORMADO"),
                end_display,
                c.get("cidade", ""),
                ref_txt,
                c.get("fone", ""),
                c.get("idade", "-"),
                c.get("total_compras", 0),
                f"{c.get('media_atraso_dias', 0.0):.1f}d",
                c.get("respaldo_mysoft", "NÃO")
            ))
        self.lbl_contador_aprov.configure(text=f"{len(self.aprovados)} clientes aprovados listados (A-Z)")
        
        # 2. TABELA REPROVADOS (ORDEM ALFABÉTICA A-Z)
        for item in self.tree_reprov.get_children():
            self.tree_reprov.delete(item)
            
        reprov_alfabetico = sorted(self.reprovados, key=lambda x: str(x.get("nome", "")).upper())
        for c in reprov_alfabetico:
            deb_str = f"R$ {c.get('debito_vencido', 0.0):,.2f}" if c.get('debito_vencido', 0.0) > 0 else "-"
            self.tree_reprov.insert("", "end", values=(
                c.get("codigo", ""),
                c.get("nome", ""),
                c.get("sexo", "-"),
                c.get("motivos", ""),
                deb_str,
                c.get("idade", "-"),
                c.get("total_compras", 0),
                f"{c.get('media_atraso_dias', 0.0):.1f}d",
                c.get("bairro", "NÃO INFORMADO"),
                c.get("cidade", "")
            ))
        self.lbl_contador_reprov.configure(text=f"{len(self.reprovados)} clientes reprovados listados (A-Z)")

    def filtrar_tabela_aprovados(self, event=None):
        termo = self.entry_busca_aprov.get().strip().lower()
        for item in self.tree_aprov.get_children():
            self.tree_aprov.delete(item)
            
        aprov_alfabetico = sorted(self.aprovados, key=lambda x: str(x.get("nome", "")).upper())
        count = 0
        for c in aprov_alfabetico:
            cod = str(c.get("codigo", "")).lower()
            nome = str(c.get("nome", "")).lower()
            bairro = str(c.get("bairro", "")).lower()
            end = str(c.get("endereco", "")).lower()
            ref = str(c.get("referencia", "")).lower()
            
            if termo in cod or termo in nome or termo in bairro or termo in end or termo in ref:
                count += 1
                ref_txt = c.get("referencia", "") or c.get("apelido", "")
                end_display = c.get("endereco", "")
                if end_display in [',', '.', '-', ';']:
                    end_display = ""
                    
                self.tree_aprov.insert("", "end", values=(
                    c.get("codigo", ""),
                    c.get("nome", ""),
                    c.get("sexo", "-"),
                    c.get("bairro", "NÃO INFORMADO"),
                    end_display,
                    c.get("cidade", ""),
                    ref_txt,
                    c.get("fone", ""),
                    c.get("idade", "-"),
                    c.get("total_compras", 0),
                    f"{c.get('media_atraso_dias', 0.0):.1f}d",
                    c.get("respaldo_mysoft", "NÃO")
                ))
        self.lbl_contador_aprov.configure(text=f"{count} clientes listados (A-Z)")

    def filtrar_tabela_reprovados(self, event=None):
        termo = self.entry_busca_reprov.get().strip().lower()
        for item in self.tree_reprov.get_children():
            self.tree_reprov.delete(item)
            
        reprov_alfabetico = sorted(self.reprovados, key=lambda x: str(x.get("nome", "")).upper())
        count = 0
        for c in reprov_alfabetico:
            cod = str(c.get("codigo", "")).lower()
            nome = str(c.get("nome", "")).lower()
            motivo = str(c.get("motivos", "")).lower()
            bairro = str(c.get("bairro", "")).lower()
            cid = str(c.get("cidade", "")).lower()
            
            if termo in cod or termo in nome or termo in motivo or termo in bairro or termo in cid:
                count += 1
                deb_str = f"R$ {c.get('debito_vencido', 0.0):,.2f}" if c.get('debito_vencido', 0.0) > 0 else "-"
                self.tree_reprov.insert("", "end", values=(
                    c.get("codigo", ""),
                    c.get("nome", ""),
                    c.get("sexo", "-"),
                    c.get("motivos", ""),
                    deb_str,
                    c.get("idade", "-"),
                    c.get("total_compras", 0),
                    f"{c.get('media_atraso_dias', 0.0):.1f}d",
                    c.get("bairro", "NÃO INFORMADO"),
                    c.get("cidade", "")
                ))
        self.lbl_contador_reprov.configure(text=f"{count} clientes listados (A-Z)")

    def acao_exportar_excel(self):
        if not self.aprovados and not self.reprovados:
            messagebox.showwarning("Aviso", "Não há resultados para exportar. Execute a análise primeiro!")
            return
            
        data_str = datetime.now().strftime("%Y%m%d_%H%M")
        cidade_nome = self.combo_cidade.get().strip().replace(" ", "_")
        nome_sugerido = f"Convites_Mala_Direta_{cidade_nome}_{data_str}.xlsx"
        
        caminho = filedialog.asksaveasfilename(
            title="Salvar Planilha de Mala Direta em Excel",
            initialdir=PASTA_CONVITES,
            initialfile=nome_sugerido,
            defaultextension=".xlsx",
            filetypes=[("Planilha Excel (*.xlsx)", "*.xlsx")]
        )
        if caminho:
            try:
                exportar_excel(self.aprovados, self.reprovados, self.resumo, caminho)
                if messagebox.askyesno("Sucesso!", f"Planilha de Mala Direta gerada com sucesso!\n\nArquivo:\n{caminho}\n\nDeseja abrir o arquivo agora?"):
                    os.startfile(caminho)
            except Exception as e:
                messagebox.showerror("Erro na Exportação", f"Falha ao salvar a planilha:\n{e}")

    def acao_exportar_pdf(self):
        if not self.aprovados:
            messagebox.showwarning("Aviso", "Não há clientes aprovados para gerar o relatório de entrega!")
            return
            
        data_str = datetime.now().strftime("%Y%m%d_%H%M")
        cidade_nome = self.combo_cidade.get().strip().replace(" ", "_")
        nome_sugerido = f"Relatorio_Entrega_Convites_{cidade_nome}_{data_str}.pdf"
        
        caminho = filedialog.asksaveasfilename(
            title="Salvar Relatório de Entrega em PDF",
            initialdir=PASTA_CONVITES,
            initialfile=nome_sugerido,
            defaultextension=".pdf",
            filetypes=[("Documento PDF (*.pdf)", "*.pdf")]
        )
        if caminho:
            try:
                filial_nome = self.combo_filial.get().strip()
                cidade_nome = self.combo_cidade.get().strip()
                exportar_pdf(self.aprovados, self.reprovados, self.resumo, caminho, filial_nome=filial_nome, cidade_nome=cidade_nome)
                if messagebox.askyesno("Sucesso!", f"Relatório PDF gerado com sucesso!\n\nArquivo:\n{caminho}\n\nDeseja abrir o PDF agora?"):
                    os.startfile(caminho)
            except Exception as e:
                messagebox.showerror("Erro na Exportação", f"Falha ao salvar o PDF:\n{e}")

    def acao_abrir_pasta(self):
        # Abre a pasta de convites e relatórios exportados (e não a pasta de código-fonte)
        os.startfile(PASTA_CONVITES)

if __name__ == "__main__":
    app = AppAnaliseClientes()
    app.mainloop()
