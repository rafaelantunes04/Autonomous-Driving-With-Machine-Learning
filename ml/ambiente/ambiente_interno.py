"""Ambiente Gymnasium que fala com o Godot sem TCP."""

from collections import deque
import queue

import numpy as np
import gymnasium as gym
from gymnasium import spaces

from ml.config import (
	JANELA_CURRICULO,
	LIMIAR_DESCER_NIVEL,
	LIMIAR_SUBIR_NIVEL,
	NIVEIS_PISTA,
	NUM_ACOES,
	NUM_OBSERVACOES,
	PISTAS_REAIS,
	PROB_NIVEL_ATUAL,
	SEED_RESERVADA,
	TEMPO,
	VOLTA,
)

PARAMS_PISTA = ("num_pontos", "raio_min", "raio_max", "num_ganchos", "fator_gancho")
PARAMS_PISTA_REAL = ("pista_real", "sentido", "partida")   # avaliação final nas pistas reais


class TreinoInterrompido(Exception):
	"""O jogo fechou enquanto o treino esperava por uma resposta."""


class AmbienteInterno(gym.Env):
	metadata = {"render_modes": []}

	def __init__(self, q_cmd: "queue.Queue", q_res: "queue.Queue", parar, avaliacao=False):
		super().__init__()
		self.q_cmd, self.q_res, self.parar = q_cmd, q_res, parar
		self.avaliacao = avaliacao
		self.params_pista = {}

		# Estado do currículo (Secções 4 a 8)
		self.usar_curriculo = not avaliacao
		self.nivel_atual = 1
		self.nivel_sorteado = 1
		self.nivel_inicio_episodio = 1
		self.janela = deque(maxlen=JANELA_CURRICULO)
		self.janelas_fine_tuning = {n: deque(maxlen=JANELA_CURRICULO) for n in (1, 2, 3, 4)}
		self.modo_fine_tuning = False
		self.concluiu_nivel_4 = False

		self.action_space = spaces.Box(-1.0, 1.0, shape=(NUM_ACOES,), dtype=np.float32)
		# Ordem em scripts/rl/observacao_rl.gd: velocidade, rodas, acelerador, velocidade lateral
		# (de -1 a 1) e 7 raycasts (de 0 a 1).
		self.observation_space = spaces.Box(
			low=np.array([-1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0], dtype=np.float32),
			high=np.ones(NUM_OBSERVACOES, dtype=np.float32),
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
		"""Fixa num_pontos / raio_min / raio_max (usado na avaliação por nível)."""
		self.params_pista = self._validar_pista(params)

	def ativar_fine_tuning(self):
		"""Secção 8: 25% cada nível, currículo congelado."""
		self.modo_fine_tuning = True
		self.concluiu_nivel_4 = False
		for n in (1, 2, 3, 4):
			self.janelas_fine_tuning[n].clear()

	def taxa_sucesso_atual(self) -> float:
		if self.modo_fine_tuning:
			j = self.janelas_fine_tuning[self.nivel_sorteado]
		else:
			j = self.janela
		return (sum(j) / len(j)) if j else 0.0

	def _sortear_nivel(self) -> int:
		if self.modo_fine_tuning:
			return int(self.np_random.choice([1, 2, 3, 4]))
		if self.nivel_atual == 1:
			return 1
		if self.np_random.random() < PROB_NIVEL_ATUAL:
			return self.nivel_atual
		# Os restantes 15% repartidos por TODOS os níveis abaixo (o nível 1 nunca desaparece).
		return int(self.np_random.integers(1, self.nivel_atual))

	def _atualizar_curriculo(self, sucesso: bool):
		if not self.usar_curriculo:
			return

		if self.modo_fine_tuning:
			self.janelas_fine_tuning[self.nivel_sorteado].append(1 if sucesso else 0)
			return

		# Secção 5: só entram na janela os episódios sorteados no nível atual
		if self.nivel_sorteado != self.nivel_atual:
			return

		self.janela.append(1 if sucesso else 0)

		# Só avalia com a janela cheia (50 episódios)
		if len(self.janela) < JANELA_CURRICULO:
			return

		taxa = self.taxa_sucesso_atual()

		# Secção 6: Subir de nível (>= 75%)
		if taxa >= LIMIAR_SUBIR_NIVEL:
			if self.nivel_atual < 4:
				self.nivel_atual += 1
				self.janela.clear()
				print(f"[curriculo] Subiu para o Nível {self.nivel_atual} (taxa: {taxa:.1%})", flush=True)
			else:
				print(f"[curriculo] Nível 4 dominado (taxa: {taxa:.1%}) -> pronto para fine-tuning!", flush=True)
				self.concluiu_nivel_4 = True

		# Secção 7: Descer de nível (<= 20%)
		# Secção 7: Descer de nível (<= 20%). A janela começa vazia: reaproveitar resultados
		# antigos (de quando tinha >= 75%) fazia o modelo voltar a subir logo a seguir.
		elif taxa <= LIMIAR_DESCER_NIVEL and self.nivel_atual > 1:
			self.nivel_atual -= 1
			self.janela.clear()
			print(f"[curriculo] Desceu para o Nível {self.nivel_atual} (taxa: {taxa:.1%})", flush=True)

	@staticmethod
	def _validar_pista(params):
		desconhecidos = set(params) - set(PARAMS_PISTA) - set(PARAMS_PISTA_REAL)
		if desconhecidos:
			raise ValueError("Parâmetros de pista desconhecidos: %s (válidos: %s)" % (sorted(desconhecidos), PARAMS_PISTA + PARAMS_PISTA_REAL))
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
		if "num_ganchos" in p:
			p["num_ganchos"] = int(p["num_ganchos"])
			if p["num_ganchos"] < 0:
				raise ValueError("num_ganchos tem de ser >= 0")
		if "pista_real" in p:
			p["pista_real"] = int(p["pista_real"])
			if not -1 <= p["pista_real"] < len(PISTAS_REAIS):
				raise ValueError("pista_real tem de ser -1 (pista gerada) ou 0..%d" % (len(PISTAS_REAIS) - 1))
		if "sentido" in p:
			p["sentido"] = int(p["sentido"])
			if p["sentido"] not in (1, -1):
				raise ValueError("sentido tem de ser 1 ou -1")
		if "partida" in p:
			p["partida"] = float(p["partida"])
			if not 0.0 <= p["partida"] < 1.0:
				raise ValueError("partida tem de estar em [0, 1)")
		if "fator_gancho" in p:
			p["fator_gancho"] = float(p["fator_gancho"])
			# Sem ganchos o fator não é usado (o nível 1 usa 0); com ganchos tem de estar em [0.05, 1].
			minimo = 0.05 if p.get("num_ganchos", 0) > 0 else 0.0
			if not minimo <= p["fator_gancho"] <= 1.0:
				raise ValueError("fator_gancho tem de estar entre %g e 1" % minimo)
		return p

	def reset(self, *, seed=None, options=None):
		super().reset(seed=seed)
		s = int(seed) if seed is not None else int(self.np_random.integers(1, SEED_RESERVADA))
		if not self.avaliacao and not 0 <= s < SEED_RESERVADA:
			raise ValueError("Seed reservada: não pode ser usada no treino")
		self.seed_episodio = s

		params = dict(self.params_pista)
		if self.usar_curriculo and not params and not (options or {}).get("pista"):
			self.nivel_sorteado = self._sortear_nivel()
			params.update(NIVEIS_PISTA[self.nivel_sorteado])

		self.nivel_inicio_episodio = "fine-tuning" if self.modo_fine_tuning else self.nivel_sorteado if not self.usar_curriculo else self.nivel_atual

		params.update(self._validar_pista((options or {}).get("pista", {})))
		if "raio_min" in params and "raio_max" in params and params["raio_max"] < params["raio_min"]:
			raise ValueError("raio_max (%s) < raio_min (%s)" % (params["raio_max"], params["raio_min"]))

		res = self._pedir("reset", s, params)
		res["seed"] = s
		res["nivel_pista"] = self.nivel_sorteado
		res["nivel_episodio"] = self.nivel_inicio_episodio
		return np.asarray(res["obs"], dtype=np.float32), res

	def step(self, action):
		acao = np.clip(np.asarray(action, dtype=np.float32), -1, 1).reshape(-1).tolist()
		res = self._pedir("step", acao)
		res["seed"] = self.seed_episodio
		sucesso = res["motivo"] == VOLTA
		res["is_success"] = sucesso

		if res["terminado"]:
			self._atualizar_curriculo(sucesso)

		res["nivel_pista"] = self.nivel_sorteado
		res["nivel_episodio"] = self.nivel_inicio_episodio
		res["taxa_sucesso_nivel"] = round(self.taxa_sucesso_atual(), 4)
		res["janela_n"] = len(self.janelas_fine_tuning[self.nivel_sorteado] if self.modo_fine_tuning else self.janela)
		res["fase"] = "fine_tuning" if self.modo_fine_tuning else ("curriculo" if self.usar_curriculo else "avaliacao")

		obs = np.asarray(res["obs"], dtype=np.float32)
		truncado = res["terminado"] and res["motivo"] == TEMPO
		terminou = res["terminado"] and not truncado
		return obs, float(res["recompensa"]), bool(terminou), bool(truncado), res