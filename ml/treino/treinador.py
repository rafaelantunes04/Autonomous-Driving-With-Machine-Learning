"""Gestão de treino PPO, SAC e PPO-LSTM, independente do Godot."""

import os
import shutil
import traceback

import torch

from ml.constantes import HIPERPARAMETROS, MODELOS, pasta_pesos
from ml.execucoes import nova_execucao, proveniencia, escrever_json, sha256
from ml.modelos import algoritmo, extensoes, guardar, politica_sb3, publicar
from ml.treino.registos_csv import criar_callbacks_csv
from pathlib import Path
import copy
import time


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

	os.makedirs(os.path.join(pasta, "modelos"), exist_ok=True)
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
	"""Cada chamada cria uma execução própria; retomar nunca apaga os registos anteriores.

	CSVs: <base>/logs/episodios_<modelo>.csv e treino_<modelo>.csv
	"""
	if config["passos"] <= 0 or config["guardar_cada"] < 0:
		raise ValueError("Passos deve ser positivo e intervalo de gravação não negativo")
	# As pistas reservadas estão fora do intervalo usado pelo treino aleatório.
	if not 0 <= config.get("seed", 42) < 2**30:
		raise ValueError("Seed de treino deve estar no intervalo [0, 2**30)")
	projeto = Path(pasta)
	base = Path(os.environ.get("TREINO_PASTA_SAIDA", str(projeto)))
	nome = config["modelo"]
	execucao = nova_execucao(base / "experiencias", nome)
	destino = str(execucao / "modelos" / nome)
	atual = os.path.join(pasta_pesos(base), nome)
	meta = proveniencia(projeto)
	meta.update({"configuracao": config, "estado": "a_preparar", "pasta": str(execucao)})
	origem = {}
	if config["continuar"]:
		for ext in (".zip", ".replay.pkl"):
			if Path(atual + ext).is_file():
				origem[ext] = sha256(atual + ext)
	meta["origem_sha256"] = origem
	escrever_json(execucao / "configuracao.json", meta)
	print("[treinador] Execução:", execucao, flush=True)
	modelo = None
	pronto = False
	inicio = time.perf_counter()
	try:
		(execucao / "logs").mkdir(exist_ok=True)
		modelo = _criar_modelo(env, nome, str(execucao), config.get("seed", 42))
		modelo = _preparar_ficheiro(modelo, nome, atual, config["continuar"])
		pronto = True
		meta["estado"] = "a_treinar"
		meta["dispositivo"] = str(modelo.device)
		meta["passos_iniciais"] = modelo.num_timesteps
		meta["parametros"] = {k: getattr(modelo, k, None) for k in (
			"n_steps", "batch_size", "n_epochs", "gamma", "gae_lambda", "learning_starts",
			"buffer_size", "gradient_steps", "tau", "ent_coef", "vf_coef")}
		# Algumas opções SAC, como ent_coef, podem ser tensores após load().
		meta["parametros"] = {k: v if isinstance(v, (str, int, float, bool, type(None))) else str(v)
							  for k, v in meta["parametros"].items()}
		meta["arquitetura"] = str(modelo.policy)
		escrever_json(execucao / "configuracao.json", meta)
		callback = criar_callbacks_csv(nome, str(base / "logs"), execucao.name)
		if config["guardar_cada"]:
			callback.append(_criar_callback(nome, destino, config["guardar_cada"], atual))
		completo = config["continuar"] and bool(origem.get(".zip"))
		modelo.learn(total_timesteps=config["passos"], callback=callback, progress_bar=False, log_interval=1,
					 reset_num_timesteps=not completo)
		meta["estado"] = "concluido"
	except BaseException as erro:
		meta["estado"] = "interrompido" if type(erro).__name__ in ("TreinoInterrompido", "KeyboardInterrupt") else "erro"
		meta["erro"] = str(erro) or type(erro).__name__
		raise
	finally:
		try:
			if pronto:
				guardar(modelo, nome, destino)
				publicar(destino, atual, nome)
				meta["passos_finais"] = modelo.num_timesteps
		except BaseException as erro_gravacao:
			meta["estado"] = "erro_gravacao"
			meta["erro_gravacao"] = str(erro_gravacao)
			raise
		finally:
			if modelo is not None:
				modelo.get_env().close()
			meta["tempo_real_segundos"] = time.perf_counter() - inicio
			escrever_json(execucao / "configuracao.json", meta)
	return str(execucao)
