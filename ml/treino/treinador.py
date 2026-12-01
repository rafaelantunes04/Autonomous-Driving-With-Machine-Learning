"""Gestão de treino PPO, SAC e PPO-LSTM, independente do Godot."""

import os
import shutil
import traceback

import torch

from ml.constantes import HIPERPARAMETROS, MODELOS, pasta_pesos
from ml.modelos import algoritmo, extensoes, guardar, politica_sb3, publicar
from ml.treino.registos_csv import criar_callbacks_csv
from pathlib import Path
import copy


def ler_configuracao():
	"""Lê as opções de treino definidas pela ponte com o Godot."""
	return {
		"modelo": os.environ.get("TREINO_MODELO", "ppo_mlp"),
		"passos": int(os.environ.get("TREINO_PASSOS", "100000")),
		"continuar": os.environ.get("TREINO_CONTINUAR", "0") == "1",
		"seed": int(os.environ.get("TREINO_SEED", "42")),
		"guardar_cada": int(
			os.environ.get("TREINO_GUARDAR_CADA_EPISODIOS", "100")
		),
	}


def _escolher_dispositivo(nome_modelo):
	opcao = os.environ.get("TREINO_DISPOSITIVO", "auto")

	if opcao not in ("auto", "cpu", "cuda"):
		raise ValueError(
            "TREINO_DISPOSITIVO deve ser auto, cpu ou cuda"
		)

	if opcao != "auto":
		return opcao

	if nome_modelo == "ppo_mlp":
		return "cpu"

	return "cuda" if torch.cuda.is_available() else "cpu"


def _criar_modelo(env, nome_modelo, pasta, seed=42):
	"""Cria o algoritmo e configura as respetivas redes."""
	from stable_baselines3.common.monitor import Monitor

	if nome_modelo not in MODELOS:
		raise ValueError("Modelo inválido: escolhe " + ", ".join(MODELOS))

	cls = algoritmo(nome_modelo)
	dispositivo = _escolher_dispositivo(nome_modelo)

	os.makedirs(os.path.join(pasta, "logs"), exist_ok=True)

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

	# Os ficheiros do TensorBoard ficam em <execucao>/logs/<SAC_1|PPO_1|...>/
	try:
		import tensorboard  # noqa: F401

		kwargs["tensorboard_log"] = os.path.join(pasta, "logs")
	except ImportError:
		pass

	kwargs.update(copy.deepcopy(HIPERPARAMETROS[nome_modelo]))

	try:
		return cls(politica_sb3(nome_modelo), env, **kwargs)
	except Exception:
		env.close()
		raise


def _fazer_backup(destino, ficheiros):
	"""Preserva a versão anterior antes de começar do zero."""
	for extensao in ficheiros:
		origem = destino + extensao

		if os.path.isfile(origem):
			shutil.copyfile(
				origem,
				destino + ".anterior" + extensao,
			)


def _preparar_ficheiro(modelo, nome_modelo, destino, continuar):
	"""Carrega um treino anterior ou preserva os ficheiros existentes."""
	ficheiros = extensoes(nome_modelo)

	if not continuar:
		_fazer_backup(destino, ficheiros)
		return modelo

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


def _criar_callback(nome_modelo, destino, cada, destino_publicado=None):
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
						if destino_publicado is not None:
							publicar(destino, destino_publicado, nome_modelo)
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
	"""Treina e grava diretamente em <projeto>/ml/pesos/<modelo> (sem pastas por execução).

	CSVs: <projeto>/logs/episodios_<modelo>.csv e treino_<modelo>.csv
	"""
	if config["passos"] <= 0 or config["guardar_cada"] < 0:
		raise ValueError("Passos deve ser positivo e intervalo de gravação não negativo")
	# As pistas reservadas estão fora do intervalo usado pelo treino aleatório.
	if not 0 <= config.get("seed", 42) < 2**30:
		raise ValueError("Seed de treino deve estar no intervalo [0, 2**30)")
	projeto = Path(pasta)
	nome = config["modelo"]
	destino = os.path.join(pasta_pesos(projeto), nome)
	modelo = None
	pronto = False
	try:
		modelo = _criar_modelo(env, nome, str(projeto), config.get("seed", 42))
		modelo = _preparar_ficheiro(modelo, nome, destino, config["continuar"])
		pronto = True
		callback = criar_callbacks_csv(nome, str(projeto / "logs"))
		if config["guardar_cada"]:
			callback.append(_criar_callback(nome, destino, config["guardar_cada"]))
		completo = config["continuar"] and os.path.isfile(destino + ".zip")
		modelo.learn(total_timesteps=config["passos"], callback=callback, progress_bar=False, log_interval=1,
					 reset_num_timesteps=not completo)
	finally:
		# Só grava se o modelo chegou a ficar pronto (não sobrescreve pesos se retomar falhou).
		try:
			if pronto:
				guardar(modelo, nome, destino)
		finally:
			if modelo is not None:
				modelo.get_env().close()
	return destino