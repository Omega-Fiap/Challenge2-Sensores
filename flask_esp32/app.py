from flask import Flask, request, jsonify, render_template, send_file
from pathlib import Path
from datetime import datetime
import csv
import threading

app = Flask(__name__)

BASE_DIR = Path(__file__).resolve().parent
CSV_PATH = BASE_DIR / "dados_esp32.csv"
CSV_LOCK = threading.Lock()

CAMPOS_CSV = [
    "data_hora",
    "equipamento",
    "operacao",
    "temperatura",
    "umidade",
    "distancia",
    "movimento",
    "status",
    "tempo_ms",
]


def inicializar_csv():
    """Cria o arquivo CSV com cabeçalho caso ele ainda não exista."""
    if not CSV_PATH.exists():
        with CSV_PATH.open("w", newline="", encoding="utf-8-sig") as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=CAMPOS_CSV)
            escritor.writeheader()


def normalizar_movimento(valor):
    """Converte o valor recebido para texto padronizado no CSV."""
    if isinstance(valor, bool):
        return "DETECTADO" if valor else "NAO DETECTADO"

    texto = str(valor).strip().lower()
    return "DETECTADO" if texto in {"true", "1", "sim", "detectado"} else "NAO DETECTADO"


def preparar_registro(dados):
    """Valida e organiza o JSON recebido do ESP32 para armazenamento."""
    obrigatorios = [
        "equipamento",
        "operacao",
        "temperatura",
        "umidade",
        "distancia",
        "movimento",
        "status",
        "tempo_ms",
    ]

    ausentes = [campo for campo in obrigatorios if campo not in dados]
    if ausentes:
        raise ValueError(f"Campos obrigatórios ausentes: {', '.join(ausentes)}")

    try:
        temperatura = float(dados["temperatura"])
        umidade = float(dados["umidade"])
        distancia = float(dados["distancia"])
        tempo_ms = int(dados["tempo_ms"])
    except (TypeError, ValueError):
        raise ValueError("temperatura, umidade, distancia e tempo_ms devem ser numéricos")

    return {
        "data_hora": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "equipamento": str(dados["equipamento"]).strip(),
        "operacao": str(dados["operacao"]).strip(),
        "temperatura": round(temperatura, 1),
        "umidade": round(umidade, 1),
        "distancia": round(distancia, 1),
        "movimento": normalizar_movimento(dados["movimento"]),
        "status": str(dados["status"]).strip().upper(),
        "tempo_ms": tempo_ms,
    }


def salvar_registro(registro):
    """Acrescenta uma nova linha ao CSV sem apagar registros anteriores."""
    with CSV_LOCK:
        inicializar_csv()
        with CSV_PATH.open("a", newline="", encoding="utf-8-sig") as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=CAMPOS_CSV)
            escritor.writerow(registro)


def carregar_registros():
    """Lê os registros já armazenados no CSV."""
    inicializar_csv()
    with CSV_LOCK:
        with CSV_PATH.open("r", newline="", encoding="utf-8-sig") as arquivo:
            return list(csv.DictReader(arquivo))


@app.route("/")
def index():
    registros = carregar_registros()
    ultimos = list(reversed(registros[-100:]))

    total = len(registros)
    normais = sum(1 for r in registros if r["status"] == "NORMAL")
    atencao = sum(1 for r in registros if r["status"] == "ATENCAO")
    criticos = sum(1 for r in registros if r["status"] == "CRITICO")

    return render_template(
        "index.html",
        registros=ultimos,
        total=total,
        normais=normais,
        atencao=atencao,
        criticos=criticos,
    )


@app.route("/dados", methods=["POST"])
def receber_dados():
    if not request.is_json:
        return jsonify({"erro": "Envie os dados em JSON."}), 415

    dados = request.get_json(silent=True)
    if not isinstance(dados, dict):
        return jsonify({"erro": "JSON inválido."}), 400

    try:
        registro = preparar_registro(dados)
        salvar_registro(registro)
    except ValueError as erro:
        return jsonify({"erro": str(erro)}), 400

    return jsonify({
        "mensagem": "Dados recebidos e registrados com sucesso.",
        "registro": registro,
    }), 201


@app.route("/api/registros", methods=["GET"])
def listar_registros():
    registros = carregar_registros()
    return jsonify(registros[-100:])


@app.route("/download-csv", methods=["GET"])
def download_csv():
    inicializar_csv()
    return send_file(
        CSV_PATH,
        as_attachment=True,
        download_name="dados_esp32.csv",
        mimetype="text/csv",
    )


@app.route("/limpar", methods=["POST"])
def limpar_csv():
    with CSV_LOCK:
        with CSV_PATH.open("w", newline="", encoding="utf-8-sig") as arquivo:
            escritor = csv.DictWriter(arquivo, fieldnames=CAMPOS_CSV)
            escritor.writeheader()

    return jsonify({"mensagem": "Base de dados limpa com sucesso."})


if __name__ == "__main__":
    inicializar_csv()
    app.run(host="0.0.0.0", port=5000, debug=True)
