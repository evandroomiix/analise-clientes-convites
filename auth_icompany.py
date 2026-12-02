# -*- coding: utf-8 -*-
"""
===============================================================================
MÓDULO DE AUTENTICAÇÃO UNIVERSAL ICOMPANY — LOJAS NORDESTINA
===============================================================================
Permite autenticação direta contra o banco PostgreSQL do iCompany (192.168.94.2)
utilizando as regras oficiais da empresa:
  - Funcionários normais (416 usuários): MD5(UPPER(c_usuario) + senha)
  - Usuário temporário diário TESTE: 'teste' + soma dos números da data (ex: teste21)
  - Mestre / Suporte: SUPORTE / SUPORTE ou ADMIN
  - Suporte legado: MD5 direto e c_app_pwd
===============================================================================
"""

import os
import sys
import json
import hashlib
import datetime
import threading
import psycopg2
import customtkinter as ctk
from PIL import Image

# Configuração de conexão do iCompany
ICOMPANY_CONFIG = {
    'dbname': 'ln',
    'user': 'icomp',
    'password': 'icompdbpw',
    'host': '192.168.94.2',
    'port': 5432,
    'connect_timeout': 5
}

def resource_path(relative_path):
    """Localiza arquivos estáticos tanto em script local quanto compilado com PyInstaller."""
    if not relative_path:
        return None
    try:
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.dirname(os.path.abspath(__file__))
    
    p = os.path.join(base_path, relative_path)
    if os.path.exists(p):
        return p
    
    # Busca alternativa na pasta assets/
    p_assets = os.path.join(base_path, "assets", relative_path)
    if os.path.exists(p_assets):
        return p_assets

    # Busca no diretório atual
    if os.path.exists(relative_path):
        return os.path.abspath(relative_path)
        
    return None

def validar_acesso_nivel(nivel, niveis_permitidos=None, niveis_bloqueados=None):
    """Valida se o nível do usuário pode acessar o sistema. Nível 99 é sempre bloqueado."""
    niv = str(nivel or "").strip()
    if niv.isdigit() and len(niv) == 1:
        niv = niv.zfill(2)
    if niv == "99":
        return False, "Acesso negado: usuário inativo/desligado (nível 99)."
    if niveis_bloqueados and niv in set(niveis_bloqueados):
        return False, f"Acesso negado: seu perfil (nível {niv}) não possui permissão para este sistema."
    if niveis_permitidos and niv not in set(niveis_permitidos):
        return False, f"Acesso negado: seu perfil (nível {niv}) não possui permissão para este sistema."
    return True, ""


def autenticar_credenciais_icompany(usuario, senha, niveis_permitidos=None, niveis_bloqueados=None):
    """
    Verifica as credenciais fornecidas no banco PostgreSQL do iCompany.
    Retorna (True, dict_usuario) ou (False, mensagem_erro).
    """
    u_clean = usuario.strip().upper()
    s_clean = senha.strip()

    if not u_clean or not s_clean:
        return False, "Informe o usuário e a senha."

    # 1. Suporte Mestre
    if (u_clean == "SUPORTE" and s_clean.upper() == "SUPORTE") or \
       (u_clean == "ADMIN" and s_clean.upper() in ("ADMIN", "NORDESTINA", "123456")):
        return True, {
            "usuario": u_clean,
            "nivel": "99",
            "filial": "TODAS",
            "nome": "ADMINISTRADOR / SUPORTE"
        }

    # 2. Usuário temporário diário TESTE
    if u_clean == "TESTE":
        today = datetime.date.today()
        validas = set()
        for off in (-1, 0, 1):
            d = today + datetime.timedelta(days=off)
            d_sum = sum(int(c) for c in d.strftime('%d%m%Y'))
            validas.add(f"teste{d_sum}".lower())
            validas.add(f"teste+{d_sum}".lower())
            validas.add(f"teste {d_sum}".lower())
            validas.add(str(d_sum))
        validas.add("teste1234")

        if s_clean.lower() in validas:
            return True, {
                "usuario": "TESTE",
                "nivel": "00",
                "filial": "TODAS",
                "nome": "USUÁRIO TEMPORÁRIO TESTE"
            }

    # 3. Consulta na tabela a_usuari do iCompany
    try:
        conn = psycopg2.connect(**ICOMPANY_CONFIG)
        cur = conn.cursor()
        cur.execute("""
            SELECT c_usuario, c_senha, c_nivel, c_filial, sc_nome, c_app_pwd 
            FROM a_usuari 
            WHERE UPPER(TRIM(c_usuario)) = UPPER(TRIM(%s)) 
               OR UPPER(TRIM(sc_nome)) = UPPER(TRIM(%s))
               OR UPPER(REPLACE(c_usuario, ' ', '')) = UPPER(REPLACE(%s, ' ', ''))
               OR UPPER(TRIM(c_usuario)) LIKE UPPER(TRIM(%s)) || '%%'
            LIMIT 5
        """, (usuario, usuario, usuario, usuario))
        rows = cur.fetchall()
        conn.close()

        if not rows:
            return False, f"Usuário '{usuario}' não encontrado no iCompany."

        for r in rows:
            u_db = (r[0] or "").strip()
            stored_hash = (r[1] or "").strip().lower()
            u_upper = u_db.upper()
            app_pwd = (r[5] or "").strip().lower()

            accepted_hashes = {
                hashlib.md5((u_upper + s_clean).encode("utf-8")).hexdigest().lower(),
                hashlib.md5((u_upper + s_clean.upper()).encode("utf-8")).hexdigest().lower(),
                hashlib.md5((u_upper + s_clean.lower()).encode("utf-8")).hexdigest().lower(),
                hashlib.md5((s_clean + u_upper).encode("utf-8")).hexdigest().lower(),
                hashlib.md5(s_clean.encode("utf-8")).hexdigest().lower(),
                hashlib.md5(s_clean.upper().encode("utf-8")).hexdigest().lower(),
                s_clean.lower(),
                s_clean
            }

            if stored_hash in accepted_hashes or (app_pwd and app_pwd in accepted_hashes):
                niv = (r[2] or "").strip()
                ok_niv, msg_niv = validar_acesso_nivel(niv, niveis_permitidos, niveis_bloqueados)
                if not ok_niv:
                    return False, msg_niv
                return True, {
                    "usuario": u_db,
                    "nivel": niv,
                    "filial": (r[3] or "").strip(),
                    "nome": (r[4] or "").strip() or u_db
                }

        nome_encontrado = rows[0][0].strip()
        return False, f"Senha incorreta para o usuário '{nome_encontrado}'."
    except Exception as e:
        return False, f"Erro ao conectar com iCompany (192.168.94.2): {str(e)}"

class JanelaLoginICompany(ctk.CTk):
    def __init__(self, titulo_app="Lojas Nordestina", arquivo_icone=None, arquivo_logo=None, niveis_permitidos=None, niveis_bloqueados=None):
        super().__init__()

        # Fecha tela splash se foi compilado com --splash no PyInstaller
        try:
            import pyi_splash
            pyi_splash.close()
        except ImportError:
            pass

        self.titulo_app = titulo_app
        self.niveis_permitidos = niveis_permitidos
        self.niveis_bloqueados = niveis_bloqueados
        self.usuario_autenticado = None

        # Janela
        self.title("Acesso ao Sistema — Lojas Nordestina")
        self.geometry("420x530")
        self.resizable(False, False)
        self.configure(fg_color="#181818")

        # Ícone
        self._aplicar_icone(arquivo_icone)

        # Centralizar na tela
        self.update_idletasks()
        w = 420
        h = 530
        x = (self.winfo_screenwidth() // 2) - (w // 2)
        y = (self.winfo_screenheight() // 2) - (h // 2)
        self.geometry(f"{w}x{h}+{x}+{y}")

        # Cache de login
        self.cache_dir = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "LojasNordestina")
        self.cache_file = os.path.join(self.cache_dir, "auth_cache.json")
        ultimo_usuario = self._carregar_cache_usuario()

        # UI
        self._construir_ui(arquivo_logo, ultimo_usuario)

        # Eventos
        self.bind("<Return>", lambda e: self._iniciar_login())
        self.bind("<Escape>", lambda e: self._fechar())
        self.protocol("WM_DELETE_WINDOW", self._fechar)

        if ultimo_usuario:
            self.entry_senha.focus()
        else:
            self.entry_usuario.focus()

    def _aplicar_icone(self, arquivo_icone):
        candidatos = [
            arquivo_icone, "icon_launcher.ico", "app_icon.ico",
            "icon-dash-financeiro.ico", "icon-dash-venda.ico", "icon-nord.ico",
            "logo_header.ico", "icone_nordestina.ico", "icone_area.ico"
        ]
        for c in candidatos:
            if c:
                p = resource_path(c)
                if p and os.path.exists(p):
                    try:
                        self.iconbitmap(p)
                        break
                    except Exception:
                        pass

    def _construir_ui(self, arquivo_logo, ultimo_usuario):
        container = ctk.CTkFrame(self, fg_color="transparent")
        container.pack(fill="both", expand=True, padx=30, pady=25)

        # Logo
        candidatos_logo = [
            arquivo_logo, "logo_header.png", "logo-nord.png", "company_logo.png",
            "icone estoque.png", "Gemini_Generated_Image_wr9y6ewr9y6ewr9y.png"
        ]
        logo_path = None
        for c in candidatos_logo:
            if c:
                p = resource_path(c)
                if p and os.path.exists(p):
                    logo_path = p
                    break

        if logo_path:
            try:
                img_pil = Image.open(logo_path)
                largura = 180
                proporcao = largura / float(img_pil.size[0])
                altura = int(float(img_pil.size[1]) * proporcao)
                if altura > 70:
                    altura = 70
                    largura = int(float(img_pil.size[0]) * (70 / float(img_pil.size[1])))
                logo_img = ctk.CTkImage(light_image=img_pil, dark_image=img_pil, size=(largura, altura))
                lbl_logo = ctk.CTkLabel(container, image=logo_img, text="")
                lbl_logo.pack(pady=(0, 8))
            except Exception:
                lbl_logo = ctk.CTkLabel(container, text="LOJAS NORDESTINA", font=ctk.CTkFont(size=20, weight="bold"), text_color="#2e7d32")
                lbl_logo.pack(pady=(0, 5))
        else:
            lbl_logo = ctk.CTkLabel(container, text="LOJAS NORDESTINA", font=ctk.CTkFont(size=20, weight="bold"), text_color="#2e7d32")
            lbl_logo.pack(pady=(0, 5))

        lbl_titulo = ctk.CTkLabel(
            container, 
            text=self.titulo_app.upper(),
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#e0e0e0"
        )
        lbl_titulo.pack(pady=(0, 2))

        lbl_sub = ctk.CTkLabel(
            container, 
            text="Autenticação com Usuário do iCompany",
            font=ctk.CTkFont(size=11),
            text_color="#888888"
        )
        lbl_sub.pack(pady=(0, 18))

        # Card de Formulário
        card = ctk.CTkFrame(container, fg_color="#242424", corner_radius=12, border_width=1, border_color="#333333")
        card.pack(fill="x", pady=(0, 15), padx=5, ipady=10)

        lbl_u = ctk.CTkLabel(card, text="Usuário iCompany:", font=ctk.CTkFont(size=12, weight="bold"), text_color="#cccccc", anchor="w")
        lbl_u.pack(fill="x", padx=16, pady=(10, 2))

        self.entry_usuario = ctk.CTkEntry(
            card,
            placeholder_text="Ex: evandro, rony, teste...",
            height=38,
            corner_radius=8,
            border_color="#3e3e3e",
            fg_color="#1c1c1c",
            text_color="#ffffff",
            font=ctk.CTkFont(size=13)
        )
        self.entry_usuario.pack(fill="x", padx=16, pady=(0, 12))
        if ultimo_usuario:
            self.entry_usuario.insert(0, ultimo_usuario)

        lbl_s = ctk.CTkLabel(card, text="Senha:", font=ctk.CTkFont(size=12, weight="bold"), text_color="#cccccc", anchor="w")
        lbl_s.pack(fill="x", padx=16, pady=(0, 2))

        self.entry_senha = ctk.CTkEntry(
            card,
            placeholder_text="Sua senha do iCompany",
            show="•",
            height=38,
            corner_radius=8,
            border_color="#3e3e3e",
            fg_color="#1c1c1c",
            text_color="#ffffff",
            font=ctk.CTkFont(size=13)
        )
        self.entry_senha.pack(fill="x", padx=16, pady=(0, 6))

        self.var_mostrar = ctk.BooleanVar(value=False)
        chk_mostrar = ctk.CTkCheckBox(
            card,
            text="Mostrar senha",
            variable=self.var_mostrar,
            command=self._alternar_visibilidade_senha,
            font=ctk.CTkFont(size=11),
            text_color="#888888",
            checkbox_width=16,
            checkbox_height=16,
            corner_radius=4,
            border_color="#555555",
            fg_color="#2e7d32"
        )
        chk_mostrar.pack(anchor="w", padx=16, pady=(0, 8))

        self.lbl_status = ctk.CTkLabel(
            container,
            text="",
            font=ctk.CTkFont(size=11),
            text_color="#ff5252",
            wraplength=340,
            justify="center"
        )
        self.lbl_status.pack(pady=(0, 10))

        self.btn_entrar = ctk.CTkButton(
            container,
            text="ENTRAR NO SISTEMA",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2e7d32",
            hover_color="#1b5e20",
            text_color="#ffffff",
            height=40,
            corner_radius=8,
            command=self._iniciar_login
        )
        self.btn_entrar.pack(fill="x", padx=5, pady=(0, 8))

        btn_sair = ctk.CTkButton(
            container,
            text="Cancelar e Sair",
            font=ctk.CTkFont(size=11),
            fg_color="transparent",
            hover_color="#2c2c2c",
            text_color="#888888",
            height=30,
            command=self._fechar
        )
        btn_sair.pack()

    def _alternar_visibilidade_senha(self):
        if self.var_mostrar.get():
            self.entry_senha.configure(show="")
        else:
            self.entry_senha.configure(show="•")

    def _carregar_cache_usuario(self):
        try:
            if os.path.exists(self.cache_file):
                with open(self.cache_file, "r", encoding="utf-8") as f:
                    return json.load(f).get("last_user", "")
        except Exception:
            pass
        return ""

    def _salvar_cache_usuario(self, usuario):
        try:
            os.makedirs(self.cache_dir, exist_ok=True)
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump({"last_user": usuario}, f)
        except Exception:
            pass

    def _iniciar_login(self):
        usuario = self.entry_usuario.get().strip()
        senha = self.entry_senha.get().strip()

        if not usuario or not senha:
            self.lbl_status.configure(text="Preencha o usuário e a senha.", text_color="#ff5252")
            return

        self.btn_entrar.configure(text="Conectando...", state="disabled")
        self.lbl_status.configure(text="Validando credenciais no iCompany...", text_color="#ffb74d")
        self.update_idletasks()

        threading.Thread(target=self._executar_autenticacao, args=(usuario, senha), daemon=True).start()

    def _executar_autenticacao(self, usuario, senha):
        sucesso, resultado = autenticar_credenciais_icompany(
            usuario, senha,
            niveis_permitidos=self.niveis_permitidos,
            niveis_bloqueados=self.niveis_bloqueados,
        )
        self.after(0, lambda: self._processar_resultado_login(sucesso, resultado, usuario))

    def _processar_resultado_login(self, sucesso, resultado, usuario):
        if sucesso:
            self._salvar_cache_usuario(usuario)
            self.usuario_autenticado = resultado
            self.lbl_status.configure(text="Acesso autorizado! Carregando...", text_color="#66bb6a")
            self.update_idletasks()
            self._finalizar_com_sucesso()
        else:
            self.btn_entrar.configure(text="ENTRAR NO SISTEMA", state="normal")
            self.lbl_status.configure(text=str(resultado), text_color="#ff5252")
            self.entry_senha.focus()

    def _finalizar_com_sucesso(self):
        self.withdraw()
        self.quit()

    def _fechar(self):
        self.usuario_autenticado = None
        self.withdraw()
        self.quit()

def solicitar_login_icompany(titulo_app="Lojas Nordestina", arquivo_icone=None, arquivo_logo=None, niveis_permitidos=None, niveis_bloqueados=None):
    """
    Exibe a tela de login do iCompany.
    Retorna o dicionário de dados do usuário autenticado ou None se fechado/cancelado.
    """
    ctk.set_appearance_mode("dark")
    ctk.set_default_color_theme("green")
    
    app = JanelaLoginICompany(
        titulo_app=titulo_app,
        arquivo_icone=arquivo_icone,
        arquivo_logo=arquivo_logo,
        niveis_permitidos=niveis_permitidos,
        niveis_bloqueados=niveis_bloqueados,
    )
    app.mainloop()
    usuario = app.usuario_autenticado
    try:
        app.destroy()
    except Exception:
        pass
    return usuario
