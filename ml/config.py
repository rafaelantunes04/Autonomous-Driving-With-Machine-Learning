"""Configuração partilhada entre o treino, a condução, a avaliação e o Godot.

Alguns têm de ser iguais aos do GDScript (indicados em cada comentário).
"""

import os

# Ações do modelo por tick de física: escolhe-se uma ação a cada N ticks.
# Tem de ser igual a TreinoRL.FRAMES_POR_ACAO (scripts/rl/treino_rl.gd).
FRAMES_POR_ACAO = 4

# Fim do episódio por tempo. Têm de ser iguais aos de TreinoRL (scripts/rl/treino_rl.gd):
# acaba se a volta não avançar durante LIMITE_PASSOS_SEM_PROGRESSO passos (~6,7 s),
# ou, por segurança, aos LIMITE_PASSOS_TOTAL passos (~320 s).
LIMITE_PASSOS_SEM_PROGRESSO = 100
LIMITE_PASSOS_TOTAL = 4800

# Currículo de dificuldade
# O gerador multiplica os raios por num_pontos / 12; aqui dividem-se pelo mesmo fator, por isso
# o comprimento fica ~igual (3080-3290 px) e os pontos extra viram curvas extra.
# num_ganchos: curvas que voltam para trás (até ~180°, como no Mónaco); fator_gancho menor = mais fechadas.
# Os ganchos fecham aos poucos: um salto direto para ganchos de ~180° deixava o PPO com 2% de sucesso
# no nível 2 e o currículo a oscilar entre os níveis 1 e 2.
# Medido no Godot 4.7.2 (100 pistas de treino por nível):
#   viragem máxima mediana 110° -> 126° -> 143° -> 151° (o gancho do Mónaco tem 171°)
#   pistas com curva >= 135°: 0% -> 29% -> 63% -> 81%; com curva >= 160°: 0% -> 1% -> 12% -> 27%
#   curvas por volta 6.2 -> 8.7 -> 9.8 -> 10.2
# Um condutor programado que abranda nas curvas completou a volta em 20/20, 19/20, 19/20 e 18/20
# pistas (20 por nível; nos níveis 3 e 4, a melhor de 12 combinações de trajetória e velocidade
# mínima): os níveis são percorríveis por este carro, mas os ganchos exigem abrandar até ~10-20 km/h.
# O nível 1 gera exatamente as mesmas pistas que antes dos ganchos.
NIVEIS_PISTA = {
    1: {"num_pontos": 12, "raio_min": 300.0, "raio_max": 600.0, "num_ganchos": 0, "fator_gancho": 0.35},
    2: {"num_pontos": 14, "raio_min": 257.0, "raio_max": 514.0, "num_ganchos": 1, "fator_gancho": 0.60},
    3: {"num_pontos": 14, "raio_min": 257.0, "raio_max": 514.0, "num_ganchos": 2, "fator_gancho": 0.45},
    4: {"num_pontos": 16, "raio_min": 225.0, "raio_max": 450.0, "num_ganchos": 2, "fator_gancho": 0.35},
}

# Pistas reais: só para o teste final (nunca no treino nem na validação).
# A ordem tem de ser igual à de TreinoRL.PISTAS_REAIS (scripts/rl/treino_rl.gd).
# Silverstone: linha central do TUMFTM/racetrack-database (TU München, LGPL-3.0, dados do
# OpenStreetMap), à mesma escala do Mónaco do projeto (8,35 px/m).
PISTAS_REAIS = {
    "monaco": "res://cenas/pista_monaco.tscn",
    "estoril": "res://cenas/pista_estoril.tscn",
    "silverstone": "res://cenas/pista_silverstone.tscn",
}
SENTIDOS_REAIS = (1, -1)                       # sentido do desenho e ao contrário
PARTIDAS_REAIS = (0.0, 0.2, 0.4, 0.6, 0.8)     # pontos de partida, como fração da volta

JANELA_CURRICULO = 50
PROB_NIVEL_ATUAL = 0.85
LIMIAR_SUBIR_NIVEL = 0.75
LIMIAR_DESCER_NIVEL = 0.20
PASSOS_FINE_TUNING = 50_000

# Interface com o modelo: observações (ObservacaoRL.TAMANHO) e ações (acelerador e direção).
NUM_OBSERVACOES = 12
NUM_ACOES = 2

# Como acaba um episódio. A ordem tem de seguir o enum TreinoRL.Motivo.
BATIDA = "batida"
VOLTA = "volta"
TEMPO = "tempo"     # limite de segurança (4800 passos): corte, não falha
PARADO = "parado"   # LIMITE_PASSOS_SEM_PROGRESSO passos sem progresso: falha
MOTIVOS = ("", BATIDA, VOLTA, TEMPO, PARADO)

# Seeds das pistas: o treino usa [0, SEED_RESERVADA); a avaliação [SEED_RESERVADA, SEED_MAXIMA).
SEED_RESERVADA = 2**30
SEED_MAXIMA = 2**31

# Nomes dos 3 modelos. São também os nomes dos ficheiros em ml/pesos/.
PPO_MLP = "ppo_mlp"
SAC_MLP = "sac_mlp"
PPO_LSTM = "ppo_lstm"
MODELOS = (PPO_MLP, SAC_MLP, PPO_LSTM)

# Hiperparâmetros: definições escolhidas antes do treino (não são aprendidas).
# Vão diretamente para o construtor do SB3; o que não está aqui usa o valor por omissão do SB3.
HIPERPARAMETROS = {
    # PPO e PPO-LSTM: exploração gSDE (ruído suave, que depende da situação, em vez de ruído
    # aleatório diferente a cada passo) e menos ruído inicial. Com os valores por omissão o ruído
    # começava em ~1 (ações em [-1, 1]): o PPO nunca aprendeu a travar antes dos ganchos e, mesmo
    # no nível 1, o ruído reduzia o sucesso para metade. log_std_init escolhido para ~0,3-0,4 de
    # ruído inicial em cada modelo (medido; a LSTM precisa de um valor maior porque as suas
    # características internas são mais pequenas).
    PPO_MLP: {
        "n_steps": 2048,          # passos recolhidos antes de cada ronda de atualização (~10 voltas)
        "batch_size": 128,
        "learning_rate": 3e-4,
        "n_epochs": 10,           # vezes que os mesmos dados são reutilizados
        "gamma": 0.99,
        "gae_lambda": 0.95,
        "clip_range": 0.2,
        "use_sde": True,          # exploração gSDE
        "sde_sample_freq": 4,     # novo padrão de ruído a cada 4 decisões (~0,27 s)
        "policy_kwargs": {"log_std_init": -2.0},   # ruído inicial ~0,4
    },
    SAC_MLP: {
        "learning_starts": 1000,  # passos aleatórios antes de começar a aprender
        "buffer_size": 100_000,   # experiências guardadas para reaprender
        "batch_size": 256,
        "learning_rate": 3e-4,
        "train_freq": 1,
        "gradient_steps": 1,
        "gamma": 0.99,            # peso das recompensas futuras
        "tau": 0.005,             # velocidade da rede alvo
        "ent_coef": "auto",
        "policy_kwargs": {"net_arch": [256, 256]},
    },
    PPO_LSTM: {
        "learning_rate": 3e-4,
        "n_steps": 2048,
        "batch_size": 128,
        "n_epochs": 10,           # vezes que os mesmos dados são reutilizados
        "gamma": 0.99,
        "gae_lambda": 0.95,
        "clip_range": 0.2,        # limite da mudança da política por atualização
        "use_sde": True,          # exploração gSDE (ver PPO_MLP)
        "sde_sample_freq": 4,
        "policy_kwargs": {
            "log_std_init": -1.0,  # ruído inicial ~0,3
            "lstm_hidden_size": 128,
            "n_lstm_layers": 1,
            "shared_lstm": False,
            "enable_critic_lstm": True,
            "net_arch": {"pi": [64, 64], "vf": [64, 64]},
        },
    },
}


def pasta_ml():
    """Pasta ml/ (onde estão o código e os pesos)."""
    return os.path.dirname(os.path.abspath(__file__))


def pasta_do_projeto():
    """Pasta do projeto Godot: a que tem o project.godot (a pai de ml/ ou a pasta de trabalho)."""
    candidatas = [os.path.dirname(pasta_ml()), os.getcwd()]
    for pasta in candidatas:
        if os.path.isfile(os.path.join(pasta, "project.godot")):
            return pasta
    return candidatas[0]


def pasta_pesos(projeto=None):
    """Onde ficam os modelos treinados: <projeto>/ml/pesos (sem projeto, a ml/ deste código)."""
    raiz = os.path.join(projeto, "ml") if projeto else pasta_ml()
    return os.path.join(raiz, "pesos")


def pasta_logs(projeto):
    """CSVs e TensorBoard do treino: <projeto>/logs."""
    return os.path.join(projeto, "logs")


def ficheiro_pesos(nome, projeto=None):
    """Caminho do ZIP de um modelo, para o carregar e verificar se existe."""
    return os.path.join(pasta_pesos(projeto), nome + ".zip")
