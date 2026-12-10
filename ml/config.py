"""Configuração partilhada entre o treino, a condução, a avaliação e o Godot.

Alguns têm de ser iguais aos do GDScript (indicados em cada comentário).
"""

import os

# Ações do modelo por tick de física: escolhe-se uma ação a cada N ticks.
# Tem de ser igual a TreinoRL.FRAMES_POR_ACAO (scripts/rl/treino_rl.gd).
FRAMES_POR_ACAO = 4

# Passos máximos de um episódio.
# Tem de ser igual a TreinoRL.LIMITE_PASSOS (scripts/rl/treino_rl.gd).
LIMITE_PASSOS = 1600
LIMITE_PASSOS_TOTAL = 4800

# Currículo de dificuldade
NIVEIS_PISTA = {
    1: {"num_pontos": 12, "raio_min": 300.0, "raio_max": 600.0},
    2: {"num_pontos": 14, "raio_min": 240.0, "raio_max": 600.0},
    3: {"num_pontos": 16, "raio_min": 160.0, "raio_max": 600.0},
    4: {"num_pontos": 18, "raio_min": 120.0, "raio_max": 600.0},
}

JANELA_CURRICULO = 50
PROB_NIVEL_ATUAL = 0.85
LIMIAR_SUBIR_NIVEL = 0.75
LIMIAR_DESCER_NIVEL = 0.20
PASSOS_FINE_TUNING = 50_000

# Interface com o modelo: observações (ObservacaoRL.TAMANHO) e ações (acelerador e direção).
NUM_OBSERVACOES = 7
NUM_ACOES = 2

# Como acaba um episódio. A ordem tem de seguir o enum TreinoRL.Motivo.
BATIDA = "batida"
VOLTA = "volta"
TEMPO = "tempo"
MOTIVOS = ("", BATIDA, VOLTA, TEMPO)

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
    PPO_MLP: {
        "n_steps": 1024,          # passos recolhidos antes de cada ronda de atualização
        "batch_size": 64,
        "learning_rate": 3e-4,
        "n_epochs": 10,           # vezes que os mesmos dados são reutilizados
        "gamma": 0.99,
        "gae_lambda": 0.95,
        "clip_range": 0.2,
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
        "n_steps": 1024,
        "batch_size": 64,
        "n_epochs": 10,           # vezes que os mesmos dados são reutilizados
        "gamma": 0.99,
        "gae_lambda": 0.95,
        "clip_range": 0.2,        # limite da mudança da política por atualização
        "policy_kwargs": {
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
