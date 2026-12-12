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
    LIMITE_PASSOS_SEM_PROGRESSO,
    LIMITE_PASSOS_TOTAL,
    MODELOS,
    NIVEIS_PISTA,
    PARTIDAS_REAIS,
    PISTAS_REAIS,
    SENTIDOS_REAIS,
    SEED_MAXIMA,
    SEED_RESERVADA,
    PARADO,
    VOLTA,
    pasta_pesos,
)
from ml.modelos import Politica


FONTES = (
    "ml/avaliacao.py", "ml/modelos.py", "ml/config.py", "ml/treino/treinador.py",
    "ml/ambiente/ambiente_interno.py", "ml/ambiente/carro_api.py", "ml/controladores/ponte_treino.py",
    "scripts/rl/treino_rl.gd", "scripts/rl/observacao_rl.gd", "scripts/carro/carro.gd",
    "scripts/pista/pista.gd", "scripts/pista/geometria_pista.gd", "scripts/pista/gerador_pista.gd",
    "configuracoes/pistas.json", "cenas/carro.tscn", "cenas/pista_monaco.tscn", "cenas/pista_estoril.tscn",
    "cenas/pista_silverstone.tscn",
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


def ficheiros_resultado(saida):
    """Nomes dos ficheiros de uma avaliação: <conjunto>_<data-hora>_<tipo>.<ext>.

    Ex.: resultados/teste/20261212-011119/teste_20261212-011119_resumo.json. O nome diz qual é a
    avaliação mesmo quando o ficheiro é copiado ou anexado fora da pasta.
    """
    saida = Path(saida)
    prefixo = f"{saida.parent.name}_{saida.name}_"
    return {tipo: saida / (prefixo + tipo + ext) for tipo, ext in (
        ("configuracao", ".json"), ("episodios", ".csv"), ("trajetorias", ".csv"), ("resumo", ".json"))}


def carregar_seeds(projeto, conjunto):
    """Seeds das pistas geradas reservadas (validacao/teste). As pistas reais não usam seeds."""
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
        "taxa_parado": sum(l["motivo"] == PARADO for l in grupo) / len(grupo),
        "progresso_medio": statistics.mean(l["progresso_fracao"] for l in grupo),
        "recompensa_media": statistics.mean(recompensas),
        "recompensa_desvio_pistas": statistics.stdev(recompensas) if len(grupo) > 1 else None,
        "tempo_medio_concluidos_s": statistics.mean(tempos) if tempos else None,
        "tempo_mediano_concluidos_s": statistics.median(tempos) if tempos else None,
    }


def resumir(linhas):
    """Estatísticas globais e por grupo: por nível (pistas geradas) ou por pista (pistas reais)."""
    resultado = {}
    for nome in sorted(set(l["modelo"] for l in linhas)):
        grupo_total = [l for l in linhas if l["modelo"] == nome]
        por_nivel = {}
        por_pista = {}
        for nivel in sorted({l["nivel"] for l in grupo_total if l.get("nivel") not in (None, "")}):
            por_nivel[f"nivel_{nivel}"] = _estatisticas_grupo([l for l in grupo_total if l.get("nivel") == nivel])
        for pista in sorted({l["pista"] for l in grupo_total if l.get("pista")}):
            por_pista[pista] = _estatisticas_grupo([l for l in grupo_total if l.get("pista") == pista])
        resultado[nome] = {"global": _estatisticas_grupo(grupo_total)}
        if por_nivel:
            resultado[nome]["por_nivel"] = por_nivel
        if por_pista:
            resultado[nome]["por_pista"] = por_pista
    return resultado


def casos_de_avaliacao(conjunto, seeds):
    """Lista de (identificação do episódio, parâmetros da pista, seed) para o conjunto pedido.

    validacao/teste: os 4 níveis de NIVEIS_PISTA, com as mesmas seeds em todos os níveis.
    reais: cada pista real, nos dois sentidos e com cada ponto de partida (teste final).
    """
    casos = []
    if conjunto == "reais":
        for indice, nome in enumerate(PISTAS_REAIS):
            for sentido in SENTIDOS_REAIS:
                for partida in PARTIDAS_REAIS:
                    casos.append(({"pista": nome, "sentido": sentido, "partida": partida},
                                  {"pista_real": indice, "sentido": sentido, "partida": partida},
                                  SEED_RESERVADA))
    else:
        for nivel, params in NIVEIS_PISTA.items():
            for seed in seeds:
                casos.append(({"nivel": nivel, "seed": seed}, dict(params, pista_real=-1), seed))
    return casos


def avaliar(env, projeto, conjunto="validacao", contexto=None, *, seeds=None, nomes=MODELOS,
            pasta_modelos=None, limite=0):
    """Avalia cada modelo (e a respetiva versão fine_tuned, se existir), sem aprendizagem.

    conjunto validacao/teste: pistas geradas nos 4 níveis. conjunto reais: Mónaco, Estoril e
    Silverstone nos dois sentidos e com 5 partidas. limite > 0 usa só os primeiros casos
    (para testar a integração; não usar como resultado final).
    """
    projeto = Path(projeto)
    if conjunto != "reais":
        seeds = carregar_seeds(projeto, conjunto) if seeds is None else list(seeds)
        if not seeds:
            raise ValueError("Avaliação sem pistas")
    if not nomes:
        raise ValueError("Avaliação sem modelos")
    casos = casos_de_avaliacao(conjunto, seeds)
    if limite > 0:
        casos = casos[:limite]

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
    fich = ficheiros_resultado(saida)

    politicas = {}
    fontes_copiadas = {}
    ignorados = {}
    for rotulo, nome_base, p in candidatos:
        copia = saida / "modelos" / p.name
        shutil.copyfile(p, copia)
        try:
            politicas[rotulo] = Politica(nome_base, copia)
        except ValueError as erro:   # ex.: modelo de antes das observações novas
            ignorados[rotulo] = str(erro)
            print(f"[avaliacao] {rotulo} ignorado: {erro}", flush=True)
            continue
        fontes_copiadas[rotulo] = copia
    if not politicas:
        raise ValueError("Nenhum modelo compatível para avaliar: " + "; ".join(ignorados.values()))

    meta = proveniencia(projeto)
    meta.update({
        "conjunto": conjunto,
        "niveis": NIVEIS_PISTA if conjunto != "reais" else None,
        "seeds": seeds if conjunto != "reais" else None,
        "pistas_reais": PISTAS_REAIS if conjunto == "reais" else None,
        "sentidos": SENTIDOS_REAIS if conjunto == "reais" else None,
        "partidas": PARTIDAS_REAIS if conjunto == "reais" else None,
        "tentativas_por_modelo": len(casos),
        "contexto_godot": contexto or {},
        "estado": "a_avaliar",
        "regra": f"uma volta, ou primeira colisao, ou {LIMITE_PASSOS_SEM_PROGRESSO} passos sem progresso (parado), "
                 f"ou o limite de seguranca ({LIMITE_PASSOS_TOTAL} passos, maior nas pistas compridas)",
        "modelos_sha256": {rotulo: sha256(p) for rotulo, p in fontes_copiadas.items()},
        "modelos_ignorados": ignorados,
    })
    escrever_json(fich["configuracao"], meta)

    campos = [
        "modelo", "nivel", "seed", "pista", "sentido", "partida", "sucesso", "motivo", "batidas", "passos",
        "progresso_fracao", "recompensa", "tempo_simulado_s", "tempo_conclusao_s", "tempo_real_s",
    ]
    # Uma linha por passo de cada episódio: posição, comandos e velocidade (para desenhar as
    # trajetórias e ver onde e como cada modelo trava, curva, para ou bate).
    campos_traj = ["modelo", "nivel", "seed", "pista", "sentido", "partida", "passo", "x", "y", "acel",
                   "direcao", "velocidade_kmh", "progresso_fracao", "recompensa"]
    linhas = []
    try:
        with open(fich["episodios"], "w", newline="", encoding="utf-8") as f, \
                open(fich["trajetorias"], "w", newline="", encoding="utf-8") as ft:
            csv_out = csv.DictWriter(f, fieldnames=campos)
            csv_out.writeheader()
            traj_out = csv.DictWriter(ft, fieldnames=campos_traj)
            traj_out.writeheader()
            for rotulo, politica in politicas.items():
                for ident, params, seed in casos:
                    env.definir_pista(**params)
                    politica.reiniciar()
                    obs, info = env.reset(seed=seed)
                    recompensa = 0.0
                    passos = 0
                    inicio = time.perf_counter()
                    while True:
                        acao = politica.prever(obs)
                        obs, r, terminado, truncado, info = env.step(acao)
                        recompensa += r
                        passos += 1
                        traj_out.writerow(dict(
                            ident, modelo=rotulo, passo=passos,
                            x=round(float(info.get("x", 0.0)), 1), y=round(float(info.get("y", 0.0)), 1),
                            acel=round(float(acao[0]), 4), direcao=round(float(acao[1]), 4),
                            velocidade_kmh=round(float(info.get("velocidade_kmh", 0.0)), 2),
                            progresso_fracao=round(float(info.get("progresso_fracao", 0.0)), 4),
                            recompensa=round(float(r), 4)))
                        if terminado or truncado:
                            break
                        if passos > max(LIMITE_PASSOS_TOTAL, int(info.get("limite_passos", 0))):
                            raise RuntimeError("Ambiente ultrapassou o limite de avaliação sem terminar")
                    sucesso = info["motivo"] == VOLTA
                    linha = dict(
                        ident,
                        modelo=rotulo,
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
                    ft.flush()
                    escrever_json(fich["resumo"], resumir(linhas))
                    onde = (f"{ident['pista']} {ident['sentido']:+d} partida={ident['partida']:.1f}"
                            if "pista" in ident else f"N{ident['nivel']} seed={ident['seed']}")
                    print(f"[avaliacao] {rotulo} {onde}: {info['motivo']} ({passos} passos)", flush=True)
        meta["estado"] = "concluido"
    except BaseException as erro:
        meta["estado"] = "incompleto"
        meta["erro"] = str(erro) or type(erro).__name__
        raise
    finally:
        meta["episodios_registados"] = len(linhas)
        escrever_json(fich["configuracao"], meta)
        env.close()

    print("[avaliacao] Resultados:", saida, flush=True)
    return str(saida)
