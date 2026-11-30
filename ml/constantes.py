"""Valores partilhados entre o treino, a condução e o Godot.

Alguns têm de ser iguais aos do GDScript (indicados em cada comentário).
"""

import os

# Ações do modelo por tick de física: escolhe-se uma ação a cada N ticks.
# Tem de ser igual a TreinoRL.FRAMES_POR_ACAO (scripts/rl/treino_rl.gd).
FRAMES_POR_ACAO = 4

# Nomes dos 3 modelos. São também os nomes dos ficheiros em ml/pesos/.
PPO_MLP = "ppo_mlp"
SAC_MLP = "sac_mlp"
PPO_LSTM = "ppo_lstm"
MODELOS = (PPO_MLP, SAC_MLP, PPO_LSTM)


def pasta_ml():
    """Pasta ml/ (onde estão o código, os pesos e os registos de ML)."""
    return os.path.dirname(os.path.abspath(__file__))


def pasta_do_projeto():
    """Pasta do projeto Godot: a que tem o project.godot (a pai de ml/ ou a pasta de trabalho)."""
    candidatas = [os.path.dirname(pasta_ml()), os.getcwd()]
    for pasta in candidatas:
        if os.path.isfile(os.path.join(pasta, "project.godot")):
            return pasta
    return candidatas[0]


def _raiz_ml(projeto=None):
    """ml/ do projeto dado; sem argumento, a ml/ deste código."""
    return os.path.join(projeto, "ml") if projeto else pasta_ml()


def pasta_pesos(projeto=None):
    """Onde ficam os modelos treinados: <projeto>/ml/pesos."""
    return os.path.join(_raiz_ml(projeto), "pesos")


def pasta_logs(projeto=None):
    """Registos de treino: <projeto>/ml/logs."""
    return os.path.join(_raiz_ml(projeto), "logs")

def caminho_pesos(nome, projeto=None):
    """Caminho SEM extensão, para GUARDAR/PUBLICAR (guardar() e publicar() juntam .zip, .replay.pkl...)."""
    return os.path.join(pasta_pesos(projeto), nome)


def ficheiro_pesos(nome, projeto=None):
    """Caminho do ZIP, para CARREGAR e para verificar se existe."""
    return caminho_pesos(nome, projeto) + ".zip"