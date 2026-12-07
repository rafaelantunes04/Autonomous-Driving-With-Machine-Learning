"""Ambiente Gymnasium que fala com o Godot sem TCP.

Corre na thread de treino. Em vez de sockets, troca mensagens com o nó
ponte_treino.py (que corre na thread de física do Godot) através de duas filas.
Não importa nada do Godot, por isso também pode ser testado à parte.
"""

import queue

import numpy as np
import gymnasium as gym
from gymnasium import spaces

from ml.config import NUM_ACOES, SEED_RESERVADA, TEMPO, VOLTA


# Parâmetros da pista que o Python pode mudar a cada episódio (o resto fica como na cena).
PARAMS_PISTA = ("num_pontos", "raio_min", "raio_max")


class TreinoInterrompido(Exception):
	"""O jogo fechou enquanto o treino esperava por uma resposta."""


class AmbienteInterno(gym.Env):
	metadata = {"render_modes": []}

	def __init__(self, q_cmd: "queue.Queue", q_res: "queue.Queue", parar, avaliacao=False):
		super().__init__()
		self.q_cmd, self.q_res, self.parar = q_cmd, q_res, parar
		self.avaliacao = avaliacao
		self.params_pista = {}   # usados em todos os reset() até serem mudados (ver definir_pista)
		# Duas ações: acelerador/travão e direção. O Godot calcula as 7 observações
		# (velocidade, ângulo das rodas e 5 raycasts, ver scripts/rl/observacao_rl.gd).
		self.action_space = spaces.Box(-1.0, 1.0, shape=(NUM_ACOES,), dtype=np.float32)
		self.observation_space = spaces.Box(
			low=np.array([-1, -1, 0, 0, 0, 0, 0], dtype=np.float32),
			high=np.array([1, 1, 1, 1, 1, 1, 1], dtype=np.float32),
			dtype=np.float32,
		)

	def _pedir(self, *cmd):
		self.q_cmd.put(cmd)
		while True:
			if self.parar.is_set():
				raise TreinoInterrompido()
			try:
				return self.q_res.get(timeout=0.5)
			except queue.Empty:
				pass

	def definir_pista(self, **params):
		"""Fixa num_pontos / raio_min / raio_max para os próximos episódios.

		Sem argumentos, volta aos valores da cena. Também funciona através do SB3 com
		`modelo.get_env().env_method("definir_pista", raio_min=150)` (num callback, por exemplo),
		porque os resets automáticos do SB3 não passam `options`.
		"""
		self.params_pista = self._validar_pista(params)

	@staticmethod
	def _validar_pista(params):
		desconhecidos = set(params) - set(PARAMS_PISTA)
		if desconhecidos:
			raise ValueError("Parâmetros de pista desconhecidos: %s (válidos: %s)" % (sorted(desconhecidos), PARAMS_PISTA))
		p = {k: v for k, v in params.items() if v is not None}
		if "num_pontos" in p:
			p["num_pontos"] = int(p["num_pontos"])
			if p["num_pontos"] < 4:
				raise ValueError("num_pontos tem de ser >= 4")
		for k in ("raio_min", "raio_max"):
			if k in p:
				p[k] = float(p[k])
				if p[k] <= 0:
					raise ValueError("%s tem de ser > 0" % k)
		if "raio_min" in p and "raio_max" in p and p["raio_max"] < p["raio_min"]:
			raise ValueError("raio_max (%s) < raio_min (%s)" % (p["raio_max"], p["raio_min"]))
		return p

	def reset(self, *, seed=None, options=None):
		"""options={"pista": {"num_pontos": 16, "raio_min": 150, "raio_max": 500}} só vale neste episódio."""
		super().reset(seed=seed)
		s = int(seed) if seed is not None else int(self.np_random.integers(1, SEED_RESERVADA))
		if not self.avaliacao and not 0 <= s < SEED_RESERVADA:
			raise ValueError("Seed reservada: não pode ser usada no treino")
		self.seed_episodio = s
		params = dict(self.params_pista)
		params.update(self._validar_pista((options or {}).get("pista", {})))
		if "raio_min" in params and "raio_max" in params and params["raio_max"] < params["raio_min"]:
			raise ValueError("raio_max (%s) < raio_min (%s)" % (params["raio_max"], params["raio_min"]))
		res = self._pedir("reset", s, params)
		res["seed"] = s
		return np.asarray(res["obs"], dtype=np.float32), res

	def step(self, action):
		acao = np.clip(np.asarray(action, dtype=np.float32), -1, 1).reshape(-1).tolist()
		res = self._pedir("step", acao)
		res["seed"] = self.seed_episodio
		res["is_success"] = res["motivo"] == VOLTA
		obs = np.asarray(res["obs"], dtype=np.float32)
		truncado = res["terminado"] and res["motivo"] == TEMPO
		terminou = res["terminado"] and not truncado
		return obs, float(res["recompensa"]), bool(terminou), bool(truncado), res