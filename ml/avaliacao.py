"""Avaliação independente de cada modelo em pistas fixas (nos 4 níveis), sem aprendizagem."""
from pathlib import Path
import csv
import hashlib
import json
import os
import shutil
import statistics
import time
from ml.config import (
    LIMITE_PASSOS_TOTAL,
    MODELOS,
    NIVEIS_PISTA,
    SEED_MAXIMA,
    SEED_RESERVADA,
    VOLTA,
    pasta_pesos,
)
from ml.modelos import Politica


FONTES = (
    "ml/avaliacao.py", "ml/modelos.py", "ml/config.py", "ml/treino/treinador.py",
    "ml/ambiente/ambiente_interno.py", "ml/ambiente/carro_api.py", "ml/controladores/ponte_treino.py",
    "scripts/rl/treino_rl.gd", "scripts/rl/observacao_rl.gd", "scripts/carro/carro.gd",
    "scripts/pista/pista.gd", "scripts/pista/geometria_pista.gd", "scripts/pista/gerador_pista.gd",
    "configuracoes/pistas.json",
)


def sha256(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def escrever_json(caminho, dados):
    Path(caminho).write_text(json.dumps(dados, indent=2, ensure_ascii=False), encoding="utf-8")


def proveniencia(projeto):
    projeto = Path(projeto)
    return {"fontes_sha256": {rel: sha256(projeto / rel) for rel in FONTES if (projeto / rel).is_file()}}


def nova_pasta(base, conjunto):
    pasta = Path(base) / conjunto / time.strftime("%Y%m%d-%H%M%S")
    candidata, n = pasta, 1
    while candidata.exists():
        n += 1
        candidata = pasta.with_name(pasta.name + "-" + str(n))
    candidata.mkdir(parents=True)
    return candidata


def carregar_seeds(projeto, conjunto):
    if conjunto not in ("validacao", "teste"):
        raise ValueError("Conjunto deve ser validacao ou teste")
    dados = json.loads((Path(projeto) / "configuracoes/pistas.json").read_text(encoding="utf-8"))
    todas = dados["validacao"] + dados["teste"]
    if len(set(todas)) != len(todas) or any(type(s) is not int or not SEED_RESERVADA <= s < SEED_MAXIMA for s in todas):
        raise ValueError("Seeds reservadas devem ser únicas e estar entre 2**30 e 2**31")
    if not dados[conjunto]:
        raise ValueError("Conjunto de pistas vazio")
    return dados[conjunto]


def _estatisticas_grupo(grupo):
    tempos = [l["tempo_conclusao_s"] for l in grupo if l["sucesso"]]
    recompensas = [l["recompensa"] for l in grupo]
    return {
        "episodios": len(grupo),
        "taxa_conclusao": sum(l["sucesso"] for l in grupo) / len(grupo),
        "taxa_colisao": sum(l["batidas"] > 0 for l in grupo) / len(grupo),
        "progresso_medio": statistics.mean(l["progresso_fracao"] for l in grupo),
        "recompensa_media": statistics.mean(recompensas),
        "recompensa_desvio_pistas": statistics.stdev(recompensas) if len(grupo) > 1 else None,
        "tempo_medio_concluidos_s": statistics.mean(tempos) if tempos else None,
        "tempo_mediano_concluidos_s": statistics.median(tempos) if tempos else None,
    }


def resumir(linhas):
    resultado = {}
    for nome in sorted(set(l["modelo"] for l in linhas)):
        grupo_total = [l for l in linhas if l["modelo"] == nome]
        por_nivel = {}
        for nivel in sorted(set(l["nivel"] for l in grupo_total)):
            grupo_nivel = [l for l in grupo_total if l["nivel"] == nivel]
            por_nivel[f"nivel_{nivel}"] = _estatisticas_grupo(grupo_nivel)
        resultado[nome] = {
            "global": _estatisticas_grupo(grupo_total),
            "por_nivel": por_nivel,
        }
    return resultado


def avaliar(env, projeto, conjunto="validacao", contexto=None, *, seeds=None, nomes=MODELOS, pasta_modelos=None):
    """Avalia cada modelo (e a respetiva versão fine_tuned, se existir) nos 4 níveis."""
    projeto = Path(projeto)
    seeds = carregar_seeds(projeto, conjunto) if seeds is None else list(seeds)
    if not seeds or not nomes:
        raise ValueError("Avaliação sem pistas ou modelos")

    origem = Path(pasta_modelos) if pasta_modelos else Path(pasta_pesos(projeto))
    candidatos = []
    for nome in nomes:
        if nome not in MODELOS:
            raise ValueError("Modelo desconhecido: " + nome)
        candidatos.append((nome, nome, origem / (nome + ".zip")))
        ft_path = origem / (nome + "_fine_tuned.zip")
        if ft_path.is_file():
            candidatos.append((nome + "_fine_tuned", nome, ft_path))

    for rotulo, _, p in candidatos:
        if not p.is_file():
            raise FileNotFoundError("Falta modelo para avaliação: " + str(p))

    base = Path(os.environ.get("AVALIACAO_PASTA_SAIDA", str(projeto / "resultados")))
    saida = nova_pasta(base, conjunto)
    (saida / "modelos").mkdir()

    politicas = {}
    fontes_copiadas = {}
    for rotulo, nome_base, p in candidatos:
        copia = saida / "modelos" / p.name
        shutil.copyfile(p, copia)
        politicas[rotulo] = Politica(nome_base, copia)
        fontes_copiadas[rotulo] = copia

    meta = proveniencia(projeto)
    meta.update({
        "conjunto": conjunto,
        "niveis": NIVEIS_PISTA,
        "seeds": seeds,
        "contexto_godot": contexto or {},
        "estado": "a_avaliar",
        "regra": f"uma volta ou primeira colisao ou {LIMITE_PASSOS_TOTAL} passos (1600 lento)",
        "modelos_sha256": {rotulo: sha256(p) for rotulo, p in fontes_copiadas.items()},
    })
    escrever_json(saida / "configuracao.json", meta)

    campos = [
        "modelo", "nivel", "seed", "sucesso", "motivo", "batidas", "passos",
        "progresso_fracao", "recompensa", "tempo_simulado_s", "tempo_conclusao_s", "tempo_real_s",
    ]
    linhas = []
    try:
        with open(saida / "episodios.csv", "w", newline="", encoding="utf-8") as f:
            csv_out = csv.DictWriter(f, fieldnames=campos)
            csv_out.writeheader()
            for rotulo, politica in politicas.items():
                for nivel, params in NIVEIS_PISTA.items():
                    env.definir_pista(**params)
                    for seed in seeds:
                        politica.reiniciar()
                        obs, info = env.reset(seed=seed)
                        recompensa = 0.0
                        passos = 0
                        inicio = time.perf_counter()
                        while True:
                            obs, r, terminado, truncado, info = env.step(politica.prever(obs))
                            recompensa += r
                            passos += 1
                            if terminado or truncado:
                                break
                            if passos >= LIMITE_PASSOS_TOTAL:
                                raise RuntimeError("Ambiente ultrapassou o limite de avaliação sem terminar")
                        sucesso = info["motivo"] == VOLTA
                        linha = dict(
                            modelo=rotulo,
                            nivel=nivel,
                            seed=seed,
                            sucesso=sucesso,
                            motivo=info["motivo"],
                            batidas=int(info["batidas"]),
                            passos=passos,
                            progresso_fracao=info["progresso_fracao"],
                            recompensa=recompensa,
                            tempo_simulado_s=info["tempo_simulado_s"],
                            tempo_conclusao_s=info["tempo_simulado_s"] if sucesso else None,
                            tempo_real_s=time.perf_counter() - inicio,
                        )
                        linhas.append(linha)
                        csv_out.writerow(linha)
                        f.flush()
                        escrever_json(saida / "resumo.json", resumir(linhas))
                        print(f"[avaliacao] {rotulo} N{nivel} seed={seed}: {info['motivo']} ({passos} passos)", flush=True)
        meta["estado"] = "concluido"
    except BaseException as erro:
        meta["estado"] = "incompleto"
        meta["erro"] = str(erro) or type(erro).__name__
        raise
    finally:
        meta["episodios_registados"] = len(linhas)
        escrever_json(saida / "configuracao.json", meta)
        env.close()

    print("[avaliacao] Resultados:", saida, flush=True)
    return str(saida)