"""Checkpoints de treino e carregamento dos modelos. Os ficheiros são substituídos atomicamente."""
import os
import shutil
from pathlib import Path


def extensoes(nome_modelo):
	if nome_modelo == "sac_mlp":
		return (".zip", ".replay.pkl")
	if nome_modelo in ("ppo_mlp", "ppo_lstm"):
		return (".zip",)
	raise ValueError("Modelo desconhecido: " + nome_modelo)


def guardar(modelo, nome_modelo, destino):
	destino = str(destino)
	extensoes(nome_modelo)
	Path(destino).parent.mkdir(parents=True, exist_ok=True)
	modelo.save(destino + ".tmp.zip")
	os.replace(destino + ".tmp.zip", destino + ".zip")
	if nome_modelo == "sac_mlp":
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
	extensoes(nome_modelo)
	if nome_modelo == "ppo_lstm":
		from sb3_contrib import RecurrentPPO as Algoritmo
	elif nome_modelo == "sac_mlp":
		from stable_baselines3 import SAC as Algoritmo
	else:
		from stable_baselines3 import PPO as Algoritmo
	return Algoritmo.load(str(caminho), device="cpu")


def validar_espacos(modelo, observacoes=7):
	"""O modelo tem de corresponder às observações e ações do carro."""
	import numpy as np
	if modelo.observation_space.shape != (observacoes,):
		raise ValueError("Observações incompatíveis com o carro")
	if (modelo.action_space.shape != (2,)
			or not np.allclose(modelo.action_space.low, -1.0)
			or not np.allclose(modelo.action_space.high, 1.0)):
		raise ValueError("Ações incompatíveis com o carro")
