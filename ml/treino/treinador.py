"""Gestão de treino PPO, SAC e PPO-LSTM, independente do Godot."""

import copy
import glob
import os
import shutil
import time
import traceback
from pathlib import Path

import torch

from ml.ambiente.ambiente_interno import TreinoInterrompido
from ml.config import HIPERPARAMETROS, MODELOS, PPO_MLP, SEED_RESERVADA, pasta_logs, pasta_pesos
from ml.modelos import algoritmo, extensoes, guardar, politica_sb3
from ml.treino.registos_csv import criar_callbacks_csv

# Quantas cópias .anterior.<data> e .parcial.<data> se mantêm por modelo.
COPIAS_A_MANTER = 5


def _escolher_dispositivo(nome_modelo, opcao="auto"):
	if opcao not in ("auto", "cpu", "cuda"):
		raise ValueError("Dispositivo de treino deve ser auto, cpu ou cuda")

	if opcao != "auto":
		return opcao

	if nome_modelo == PPO_MLP:
		return "cpu"

	return "cuda" if torch.cuda.is_available() else "cpu"


def _criar_modelo(env, nome_modelo, pasta, seed=42, dispositivo="auto"):
	"""Cria o algoritmo e configura as respetivas redes."""
	from stable_baselines3.common.monitor import Monitor

	if nome_modelo not in MODELOS:
		raise ValueError("Modelo inválido: escolhe " + ", ".join(MODELOS))

	cls = algoritmo(nome_modelo)
	dispositivo = _escolher_dispositivo(nome_modelo, dispositivo)

	os.makedirs(pasta_logs(pasta), exist_ok=True)

	env = Monitor(
		env,
		filename=None,
		info_keywords=("seed", "is_success", "motivo"),
	)

	print(
		f"[treinador] Modelo: {nome_modelo} | "
		f"Dispositivo: {dispositivo.upper()}",
		flush=True,
	)

	kwargs = {
		"verbose": 1,
		"seed": seed,
		"device": dispositivo,
	}

	# Os ficheiros do TensorBoard ficam em <projeto>/logs/<SAC_1|PPO_1|...>/
	try:
		import tensorboard  # noqa: F401

		kwargs["tensorboard_log"] = pasta_logs(pasta)
	except ImportError:
		pass

	kwargs.update(copy.deepcopy(HIPERPARAMETROS[nome_modelo]))

	try:
		return cls(politica_sb3(nome_modelo), env, **kwargs)
	except Exception:
		env.close()
		raise


def _carimbo():
	"""Data e hora para nomes de ficheiros; ordena cronologicamente."""
	agora = time.time_ns()
	return time.strftime("%Y%m%d-%H%M%S", time.localtime(agora // 10**9)) + "-%09d" % (agora % 10**9)


def _limpar_copias(prefixo, ficheiros):
	"""Mantém só as COPIAS_A_MANTER cópias mais recentes com este prefixo."""
	copias = sorted(glob.glob(glob.escape(prefixo) + "*.zip"))

	for caminho in copias[:-COPIAS_A_MANTER]:
		base = caminho[:-len(".zip")]

		for extensao in ficheiros:
			if os.path.isfile(base + extensao):
				os.remove(base + extensao)


def _fazer_backup(destino, ficheiros):
	"""Copia a versão atual para <destino>.anterior.<data> antes de a substituir."""
	copia = destino + ".anterior." + _carimbo()

	for extensao in ficheiros:
		if os.path.isfile(destino + extensao):
			shutil.copyfile(destino + extensao, copia + extensao)

	_limpar_copias(destino + ".anterior.", ficheiros)


def _preparar_ficheiro(modelo, nome_modelo, destino, continuar):
	"""Carrega um treino anterior; num treino do zero devolve o modelo novo."""
	if not continuar:
		return modelo

	ficheiros = extensoes(nome_modelo)

	for extensao in ficheiros:
		if not os.path.isfile(destino + extensao):
			raise FileNotFoundError(
				"Falta ficheiro para retomar " + nome_modelo + ": " + destino + extensao
			)

	novo = algoritmo(nome_modelo).load(
		destino + ".zip",
		env=modelo.get_env(),
		device=modelo.device,
	)
	if ".replay.pkl" in ficheiros:
		novo.load_replay_buffer(destino + ".replay.pkl")

	print("[%s] Retomado aos %d passos" % (nome_modelo, novo.num_timesteps), flush=True)
	return novo


def _criar_callback(nome_modelo, destino, cada):
	"""Guarda o modelo a cada número definido de episódios."""
	from stable_baselines3.common.callbacks import BaseCallback

	class GuardarPorEpisodios(BaseCallback):
		def __init__(self):
			super().__init__()
			self.episodios = 0

		def _on_step(self):
			terminados = int(self.locals["dones"].sum())

			for _ in range(terminados):
				self.episodios += 1

				if self.episodios % cada == 0:
					try:
						guardar(self.model, nome_modelo, destino)
						print(
							"[treinador] Episódio",
							self.episodios,
							flush=True,
						)
					except Exception:
						traceback.print_exc()

			return True

	return GuardarPorEpisodios()


def treinar(env, config, pasta):
	"""Treina e grava em <projeto>/ml/pesos/<modelo> (sem pastas por execução).

	Um treino do zero com um modelo já existente grava em <modelo>.parcial.<data>
	e só substitui o modelo (com cópia .anterior.<data>) se chegar ao fim.

	CSVs: <projeto>/logs/episodios_<modelo>.csv e treino_<modelo>.csv
	"""
	if config["passos"] <= 0 or config["guardar_cada"] < 0:
		raise ValueError("Passos deve ser positivo e intervalo de gravação não negativo")
	# As pistas reservadas estão fora do intervalo usado pelo treino aleatório.
	if not 0 <= config.get("seed", 42) < SEED_RESERVADA:
		raise ValueError("Seed de treino deve estar no intervalo [0, 2**30)")
	projeto = Path(pasta)
	nome = config["modelo"]
	destino = os.path.join(pasta_pesos(projeto), nome)
	modelo = None
	try:
		modelo = _criar_modelo(env, nome, str(projeto), config.get("seed", 42),
							   config.get("dispositivo", "auto"))
		modelo = _preparar_ficheiro(modelo, nome, destino, config["continuar"])
		ficheiros = extensoes(nome)
		provisorio = not config["continuar"] and os.path.isfile(destino + ".zip")
		gravacao = destino + ".parcial." + _carimbo() if provisorio else destino
		callback = criar_callbacks_csv(nome, pasta_logs(str(projeto)))
		if config["guardar_cada"]:
			callback.append(_criar_callback(nome, gravacao, config["guardar_cada"]))
		try:
			modelo.learn(total_timesteps=config["passos"], callback=callback, progress_bar=False,
						 log_interval=1, reset_num_timesteps=not config["continuar"])
		except TreinoInterrompido:
			# Interrupção controlada (fechar o jogo): grava o que há, sem tocar num modelo anterior.
			if modelo.num_timesteps > 0:
				guardar(modelo, nome, gravacao)
				if provisorio:
					_limpar_copias(destino + ".parcial.", ficheiros)
					print("[treinador] Interrompido: o modelo anterior não foi alterado. Parcial em",
						  gravacao, flush=True)
			raise
		# Só se chega aqui se o treino terminou; num erro inesperado não há gravação final.
		if provisorio:
			_fazer_backup(destino, ficheiros)
		guardar(modelo, nome, destino)
		if provisorio:
			for extensao in ficheiros:
				if os.path.isfile(gravacao + extensao):
					os.remove(gravacao + extensao)
	finally:
		if modelo is not None:
			modelo.get_env().close()
	return destino
