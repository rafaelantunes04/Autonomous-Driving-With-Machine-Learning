"""Os 3 modelos num só sítio: que algoritmo são, que ficheiros geram, como se gravam e usam.

Os imports do SB3 são feitos só quando precisam (sb3_contrib só é exigido pelo PPO-LSTM).
"""
import importlib
import os
import shutil
from pathlib import Path

import numpy as np

from ml.constantes import MODELOS, PPO_LSTM, PPO_MLP, SAC_MLP

# nome -> (módulo, classe, política, ficheiros que cada gravação produz)
REGISTO = {
	PPO_MLP: ("stable_baselines3", "PPO", "MlpPolicy", (".zip",)),
	SAC_MLP: ("stable_baselines3", "SAC", "MlpPolicy", (".zip", ".replay.pkl")),
	PPO_LSTM: ("sb3_contrib", "RecurrentPPO", "MlpLstmPolicy", (".zip",)),
}
assert set(REGISTO) == set(MODELOS)


def _entrada(nome_modelo):
	if nome_modelo not in REGISTO:
		raise ValueError("Modelo desconhecido: %s (escolhe %s)" % (nome_modelo, ", ".join(MODELOS)))
	return REGISTO[nome_modelo]


def extensoes(nome_modelo):
	"""Extensões dos ficheiros de um modelo: o ZIP e, no SAC, também o replay buffer."""
	return _entrada(nome_modelo)[3]


def politica_sb3(nome_modelo):
	"""Nome da política do SB3 usada pelo modelo."""
	return _entrada(nome_modelo)[2]


def algoritmo(nome_modelo):
	"""Classe do SB3 (PPO, SAC ou RecurrentPPO) do modelo."""
	modulo, classe, _, _ = _entrada(nome_modelo)
	return getattr(importlib.import_module(modulo), classe)


def guardar(modelo, nome_modelo, destino):
	"""Grava o modelo (e o replay buffer, se tiver) substituindo os ficheiros de forma atómica."""
	destino = str(destino)
	exts = extensoes(nome_modelo)
	Path(destino).parent.mkdir(parents=True, exist_ok=True)
	modelo.save(destino + ".tmp.zip")
	os.replace(destino + ".tmp.zip", destino + ".zip")
	if ".replay.pkl" in exts:
		modelo.save_replay_buffer(destino + ".replay.tmp.pkl")
		os.replace(destino + ".replay.tmp.pkl", destino + ".replay.pkl")
	print("[modelos] Guardado:", destino, flush=True)


def publicar(origem, destino, nome_modelo):
	"""Atualiza os ficheiros que as cenas de condução usam, mantendo o arquivo da execução."""
	Path(destino).parent.mkdir(parents=True, exist_ok=True)
	for ext in extensoes(nome_modelo):
		shutil.copyfile(str(origem) + ext, str(destino) + ext + ".tmp")
		os.replace(str(destino) + ext + ".tmp", str(destino) + ext)


def carregar_modelo(nome_modelo, caminho):
	"""Carrega o ZIP de um modelo para conduzir (CPU, sem ambiente)."""
	return algoritmo(nome_modelo).load(str(caminho), device="cpu")


class Politica:
	"""Um modelo treinado a decidir ações (determinístico). Uma instância por carro.

	Usada pela avaliação e pelos controladores de corrida. A LSTM tem memória entre
	decisões, por isso chama-se reiniciar() no início de cada episódio.
	"""

	def __init__(self, nome, caminho):
		self.nome = nome
		self.modelo = carregar_modelo(nome, caminho)
		self.reiniciar()

	def reiniciar(self):
		self.memoria = None
		self.inicio = np.array([True], dtype=bool)

	def prever(self, obs):
		obs = np.asarray(obs, dtype=np.float32)
		if not np.isfinite(obs).all():
			raise ValueError("Observação inválida para " + self.nome)
		if self.nome == PPO_LSTM:
			acao, self.memoria = self.modelo.predict(obs, state=self.memoria,
				episode_start=self.inicio, deterministic=True)
			self.inicio[:] = False
		else:
			acao, _ = self.modelo.predict(obs, deterministic=True)
		acao = np.asarray(acao, dtype=np.float32)
		if acao.shape != (2,) or not np.isfinite(acao).all() or np.any(np.abs(acao) > 1.00001):
			raise ValueError("Ação inválida de " + self.nome)
		return acao
