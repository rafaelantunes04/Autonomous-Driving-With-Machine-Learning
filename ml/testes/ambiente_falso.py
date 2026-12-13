"""Ambiente Gymnasium minúsculo, sem Godot, partilhado pelos testes."""
import gymnasium as gym
import numpy as np

from ml.config import NUM_OBSERVACOES


class Ambiente(gym.Env):
    """Episódios de 4 passos que acabam em batida, com os mesmos campos de info que o Godot devolve."""
    observation_space = gym.spaces.Box(-1, 1, (NUM_OBSERVACOES,), dtype=np.float32)
    action_space = gym.spaces.Box(-1, 1, (2,), dtype=np.float32)

    def definir_pista(self, **params):
        """A avaliação fixa os parâmetros de cada nível; aqui não há pista para mudar."""
        self.params_pista = params

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.seed_episodio = seed
        self.passos = 0
        return np.zeros(NUM_OBSERVACOES, dtype=np.float32), {}

    def step(self, action):
        self.passos += 1
        fim = self.passos >= 4
        return np.zeros(NUM_OBSERVACOES, dtype=np.float32), -float(np.square(action).sum()), fim, False, {
            "seed": self.seed_episodio, "is_success": False, "motivo": "batida" if fim else "",
            "batidas": int(fim), "progresso_fracao": .2, "tempo_simulado_s": self.passos * 4 / 60}


class NoFalso:
    """Faz de nó do Godot: get/set de propriedades (usado para testar o CarroAPI e os controladores)."""

    def __init__(self, **propriedades):
        self.p = dict(propriedades)

    def get(self, nome):
        return self.p[nome]

    def set(self, nome, valor):
        self.p[nome] = valor
