# -*- coding: utf-8 -*-
"""
Análise Inteligente de Clientes para Campanhas e Convites (v2.0 Web UI) — Lojas Nordestina
Preserva 100% do backend (config.py, db_manager.py, exporter.py).
"""
import argparse
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime

from flask import Flask, jsonify, render_template, request, send_file

from config import DEFAULT_RULES, FILIAIS_MAP
from db_manager import (
    analisar_lote_clientes,
    buscar_candidatos_arquivo,
    buscar_candidatos_banco,
    obter_cidades_e_bairros,
    testar_conexoes,
)
from exporter import exportar_excel, exportar_pdf

if getattr(sys, "frozen", False):
    BASE_DIR = sys._MEIPASS
    APP_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    APP_DIR = BASE_DIR

PASTA_CONVITES = os.path.join(APP_DIR, "CONVITES_EXPORTADOS")
os.makedirs(PASTA_CONVITES, exist_ok=True)

app = Flask(
    __name__,
    template_folder=os.path.join(BASE_DIR, "templates"),
    static_folder=os.path.join(BASE_DIR, "static"),
)

JOB = {
    "running": False,
    "cancel": False,
    "atual": 0,
    "total": 0,
    "msg": "Aguardando análise...",
    "error": None,
    "aprovados": [],
    "reprovados": [],
    "resumo": {},
    "filial_nome": "TODAS",
    "cidade_nome": "TODAS",
}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/init")
def api_init():
    try:
        conn = testar_conexoes()
    except Exception:
        conn = {"icompany": False, "mysoft": False, "cic": False}
    locs = {"cidades": [], "totais": {}, "bairros": []}
    try:
        cidades, totais, bairros = obter_cidades_e_bairros(None)
        locs = {"cidades": cidades, "totais": totais, "bairros": bairros}
    except Exception:
        pass
    return jsonify({
        "ok": True,
        "conexoes": conn,
        "filiais": FILIAIS_MAP,
        "regras": DEFAULT_RULES,
        "localidades": locs,
    })


@app.route("/api/localidades")
def api_localidades():
    fil = request.args.get("filial", "").strip()
    if fil in ("", "TODAS"):
        fil = None
    try:
        cidades, totais, bairros = obter_cidades_e_bairros(fil)
        return jsonify({"ok": True, "localidades": {"cidades": cidades, "totais": totais, "bairros": bairros}})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/admin/login", methods=["POST"])
def api_admin_login():
    data = request.get_json(force=True) or {}
    usuario = (data.get("usuario") or "").strip()
    senha = data.get("senha") or ""
    u_up = usuario.upper()
    if not any(u_up == a or u_up.startswith(a) for a in ("EVANDRO", "JOSIANE", "SUPORTE", "ADMIN")):
        return jsonify({"ok": False, "error": "Acesso restrito: somente Josiane e Evandro podem alterar regras e arquivos."}), 403
    try:
        import auth_icompany
        ok, res = auth_icompany.autenticar_credenciais_icompany(usuario, senha)
        if not ok:
            return jsonify({"ok": False, "error": str(res)}), 403
        return jsonify({"ok": True, "admin": res})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/analisar", methods=["POST"])
def api_analisar():
    if JOB["running"]:
        return jsonify({"ok": False, "error": "Já existe uma análise em andamento."}), 409

    filial = request.form.get("filial", "TODAS")
    cidade = request.form.get("cidade", "TODAS")
    bairro = request.form.get("bairro", "TODOS")
    endereco = request.form.get("endereco", "").strip().upper()
    limite_raw = request.form.get("limite", "").strip()
    limite = int(limite_raw) if limite_raw.isdigit() and int(limite_raw) > 0 else None
    regras_raw = request.form.get("regras", "{}")
    try:
        regras = {**DEFAULT_RULES, **json.loads(regras_raw)}
    except Exception:
        regras = dict(DEFAULT_RULES)

    arq_temp = None
    if "arquivo" in request.files and request.files["arquivo"].filename:
        f = request.files["arquivo"]
        ext = os.path.splitext(f.filename)[1] or ".xlsx"
        arq_temp = os.path.join(tempfile.gettempdir(), f"convites_src_{os.getpid()}{ext}")
        f.save(arq_temp)

    JOB.update({
        "running": True,
        "cancel": False,
        "atual": 0,
        "total": 0,
        "msg": "Buscando candidatos...",
        "error": None,
        "aprovados": [],
        "reprovados": [],
        "resumo": {},
        "filial_nome": filial,
        "cidade_nome": cidade,
    })

    def worker():
        try:
            if arq_temp:
                cands = buscar_candidatos_arquivo(arq_temp)
            else:
                f_q = None if filial in ("", "TODAS") else filial
                c_q = None if cidade in ("", "TODAS", "TODAS AS CIDADES") else cidade
                b_q = None if bairro in ("", "TODOS", "TODOS OS BAIRROS / POVOADOS") else bairro
                cands = buscar_candidatos_banco(filial=f_q, cidade=c_q, bairro=b_q, limit=limite)
                if endereco and cands:
                    cands = [
                        c for c in cands
                        if endereco in str(c.get("endereco", "")).upper()
                        or endereco in str(c.get("referencia", "")).upper()
                        or endereco in str(c.get("complemento", "")).upper()
                    ]

            if not cands:
                JOB["msg"] = "Nenhum candidato encontrado com os filtros selecionados."
                JOB["running"] = False
                return

            JOB["total"] = len(cands)
            JOB["msg"] = f"Analisando 0/{len(cands)}..."

            def cb(atual, total, nome="", *args):
                JOB["atual"] = atual
                JOB["total"] = total
                JOB["msg"] = f"Analisando {atual}/{total}: {nome}"

            aprov, reprov, resumo = analisar_lote_clientes(
                cands,
                regras=regras,
                callback_progresso=cb,
                checar_cancelamento=lambda: JOB["cancel"],
            )
            JOB["aprovados"] = aprov or []
            JOB["reprovados"] = reprov or []
            JOB["resumo"] = resumo or {}
            JOB["msg"] = f"Concluído: {len(JOB['aprovados'])} aprovado(s), {len(JOB['reprovados'])} reprovado(s)."
        except Exception as e:
            JOB["error"] = str(e)
            JOB["msg"] = f"Erro: {e}"
        finally:
            JOB["running"] = False
            if arq_temp and os.path.exists(arq_temp):
                try:
                    os.remove(arq_temp)
                except Exception:
                    pass

    threading.Thread(target=worker, daemon=True).start()
    return jsonify({"ok": True})


@app.route("/api/status")
def api_status():
    return jsonify({
        "ok": True,
        "running": JOB["running"],
        "atual": JOB["atual"],
        "total": JOB["total"],
        "msg": JOB["msg"],
        "error": JOB["error"],
        "resumo": JOB["resumo"],
        "aprovados": JOB["aprovados"] if not JOB["running"] else [],
        "reprovados": JOB["reprovados"] if not JOB["running"] else [],
    })


@app.route("/api/parar", methods=["POST"])
def api_parar():
    JOB["cancel"] = True
    return jsonify({"ok": True})


@app.route("/api/exportar/<fmt>", methods=["POST"])
def api_exportar(fmt):
    if not JOB["aprovados"] and not JOB["reprovados"]:
        return jsonify({"ok": False, "error": "Execute uma análise primeiro."}), 400
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    if fmt == "excel":
        out = os.path.join(PASTA_CONVITES, f"Convites_{ts}.xlsx")
        exportar_excel(JOB["aprovados"], JOB["reprovados"], JOB["resumo"], out)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "pdf":
        out = os.path.join(PASTA_CONVITES, f"Convites_{ts}.pdf")
        exportar_pdf(
            JOB["aprovados"],
            JOB["reprovados"],
            JOB["resumo"],
            out,
            filial_nome=JOB["filial_nome"],
            cidade_nome=JOB["cidade_nome"],
        )
        mime = "application/pdf"
    else:
        return jsonify({"ok": False, "error": "Formato inválido."}), 400

    with open(out, "rb") as f:
        buf = io.BytesIO(f.read())
    return send_file(buf, mimetype=mime, as_attachment=True, download_name=os.path.basename(out))


@app.route("/api/abrir_pasta", methods=["POST"])
def api_abrir_pasta():
    try:
        os.startfile(PASTA_CONVITES)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


def _abrir_como_programa(url: str):
    import shutil
    profile_dir = os.path.join(tempfile.gettempdir(), "ln_app_convites")
    candidatos = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for exe in candidatos:
        if exe and os.path.exists(exe):
            subprocess.Popen([
                exe,
                f"--app={url}",
                f"--user-data-dir={profile_dir}",
                "--new-window",
                "--start-maximized",
            ])
            return
    webbrowser.open(url)


def _esperar_porta(port: int):
    for _ in range(50):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def _abrir_janela_nativa(url: str):
    try:
        import webview
        webview.create_window("Lojas Nordestina — Análise de Clientes e Convites", url, maximized=True)
        webview.start()
        return True
    except Exception:
        return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-login", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=5068)
    args = parser.parse_args()
    if not args.no_login:
        try:
            from auth_icompany import solicitar_login_icompany
            ico = os.path.join(BASE_DIR, "static", "img", "icone_nordestina.ico")
            logo = os.path.join(BASE_DIR, "static", "img", "logo-nord.png")
            user = solicitar_login_icompany(
                titulo_app="Lojas Nordestina — Análise de Clientes e Convites",
                arquivo_icone=ico if os.path.exists(ico) else None,
                arquivo_logo=logo if os.path.exists(logo) else None,
            )
            if not user:
                sys.exit(0)
        except Exception as exc:
            print(f"Aviso login: {exc}")

    def _run_server():
        app.run(host="127.0.0.1", port=args.port, debug=False, use_reloader=False)

    if args.no_browser:
        _run_server()
    else:
        threading.Thread(target=_run_server, daemon=True).start()
        _esperar_porta(args.port)
        url = f"http://127.0.0.1:{args.port}/"
        if not _abrir_janela_nativa(url):
            _abrir_como_programa(url)
        os._exit(0)
