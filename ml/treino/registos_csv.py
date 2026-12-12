"""Registos CSV do treino, simples e prontos para analisar (pandas, Excel, etc.).

Ficam em <projeto>/logs/, um par de ficheiros por modelo, onde cada
execução acrescenta linhas. Um CSV com colunas diferentes das atuais é renomeado, não apagado:

- episodios_<modelo>.csv: uma linha por episódio terminado.
- treino_<modelo>.csv:    uma linha por atualização/ciclo de aprendizagem.
- trajetorias_<modelo>.csv: uma linha por passo de 1 em cada TRAJETORIA_CADA episódios
  (posição, comandos, velocidade), para ver como a condução muda ao longo do treino.

Um erro a escrever um CSV nunca interrompe o treino.
"""

import os
import time
import traceback
from collections import deque

import numpy as np

from ml.config import PARADO, SAC_MLP, VOLTA

# Nº de episódios usados nas médias móveis do episodios.csv.
JANELA = 20
# Grava a trajetória completa (passo a passo) de 1 em cada TRAJETORIA_CADA episódios.
TRAJETORIA_CADA = 50

COLUNAS_TRAJETORIAS = ("episodio", "nivel_pista", "seed", "passo", "x", "y", "acel", "direcao",
                       "velocidade_kmh", "progresso_fracao", "recompensa")

COLUNAS_EPISODIOS = (
	"episodio",            # nº do episódio dentro desta execução
	"passos_totais",       # passos do modelo até ao fim do episódio (continua ao retomar)
	"data_hora",
	"tempo_real_s",        # segundos reais desde o início desta execução
	"tempo_real_episodio_s",  # segundos reais que este episódio demorou (inclui a comunicação Godot/Python)
	"seed",                # seed da pista (permite repetir o episódio)
	"fase",                # curriculo | fine_tuning
	"nivel_pista",         # nível da pista sorteada para este episódio (1-4)
	"nivel_curriculo",     # nível do currículo em vigor quando o episódio começou
	"taxa_sucesso_nivel",  # taxa da janela do nível (já com este episódio); no fine-tuning, a do nivel_pista
	"janela_n",            # episódios na janela (a taxa só decide subir/descer com a janela cheia)
	"recompensa",
	"recompensa_por_passo",   # recompensa / duracao_passos
	"duracao_passos",
	"motivo",              # batida | volta | tempo
	"sucesso",             # 1 se completou a volta
	"batidas",
	"progresso_fracao",    # 0..1 da volta completada
	"tempo_simulado_s",    # duração do episódio no relógio do simulador
	"progresso_por_s",     # progresso_fracao / tempo_simulado_s (voltas por segundo simulado)
	"recompensa_media",    # média móvel dos últimos JANELA episódios
	"progresso_medio",
	"duracao_media",
	"taxa_sucesso",
	"taxa_batida",
	"taxa_parado",         # média móvel dos episódios terminados por falta de progresso
	"recompensa_maxima",   # melhor recompensa desde o início da execução
)

# (coluna do CSV, chave do logger do SB3). Chaves em falta ficam em branco.
_COMUM = (
	("passos_totais", "time/total_timesteps"),
	("tempo_s", "time/time_elapsed"),
	("fps", "time/fps"),
	("recompensa_media_sb3", "rollout/ep_rew_mean"),
	("duracao_media_sb3", "rollout/ep_len_mean"),
	("learning_rate", "train/learning_rate"),
	("n_updates", "train/n_updates"),
)

COLUNAS_TREINO_PPO = _COMUM[:1] + (("iteracao", "time/iterations"),) + _COMUM[1:] + (
	("loss", "train/loss"),
	("perda_politica", "train/policy_gradient_loss"),
	("perda_valor", "train/value_loss"),
	("perda_entropia", "train/entropy_loss"),
	("kl_aproximado", "train/approx_kl"),
	("fracao_clip", "train/clip_fraction"),
	("clip_range", "train/clip_range"),
	("variancia_explicada", "train/explained_variance"),
	("std_acao", "train/std"),
)

COLUNAS_TREINO_SAC = _COMUM[:1] + (("episodios_sb3", "time/episodes"),) + _COMUM[1:] + (
	("perda_ator", "train/actor_loss"),
	("perda_critico", "train/critic_loss"),
	("ent_coef", "train/ent_coef"),
	("perda_ent_coef", "train/ent_coef_loss"),
)


def _colunas_treino(nome_modelo):
	"""Colunas do treino.csv: PPO e PPO-LSTM partilham métricas; o SAC tem as suas."""
	return COLUNAS_TREINO_SAC if nome_modelo == SAC_MLP else COLUNAS_TREINO_PPO


def _numero(valor):
	"""Converte escalares de numpy/torch/bool para algo escrevível; o resto fica em branco."""
	if isinstance(valor, bool):
		return int(valor)
	try:
		valor = float(valor)
	except (TypeError, ValueError):
		return ""
	return int(valor) if valor.is_integer() and abs(valor) < 1e15 else round(valor, 6)


def _arquivar(caminho, cabecalho):
	"""Move um CSV de um treino anterior para anteriores/<nome>_<AAAAMMDD-HHMM>.csv.

	A data é a da primeira linha (coluna data_hora), ou seja, quando esse treino começou;
	sem essa coluna usa a data da última alteração do ficheiro.
	"""
	pasta, nome = os.path.split(caminho)
	base, extensao = os.path.splitext(nome)
	data = None
	colunas = cabecalho.split(",")
	if "data_hora" in colunas:
		with open(caminho, encoding="utf-8") as f:
			f.readline()
			primeira = f.readline().rstrip("\r\n").split(",")
		if len(primeira) == len(colunas):
			valor = primeira[colunas.index("data_hora")]
			data = valor.replace("-", "").replace(":", "").replace(" ", "-")[:13] or None
	if data is None:
		data = time.strftime("%Y%m%d-%H%M", time.localtime(os.path.getmtime(caminho)))
	destino_pasta = os.path.join(pasta, "anteriores")
	os.makedirs(destino_pasta, exist_ok=True)
	destino = os.path.join(destino_pasta, f"{base}_{data}{extensao}")
	n = 1
	while os.path.exists(destino):
		n += 1
		destino = os.path.join(destino_pasta, f"{base}_{data}-{n}{extensao}")
	os.replace(caminho, destino)


class _CSV:
	"""Ficheiro CSV com cabeçalho, aberto durante o treino e gravado linha a linha."""

	def __init__(self, caminho, colunas, novo_treino=False):
		self.caminho, self.colunas, self.avisou = caminho, tuple(colunas), False
		os.makedirs(os.path.dirname(caminho), exist_ok=True)
		novo = not os.path.isfile(caminho) or os.path.getsize(caminho) == 0
		if not novo:
			with open(caminho, encoding="utf-8") as f:
				cabecalho = f.readline().rstrip("\r\n")
			# Um treino novo (não retomado) ou colunas diferentes começam um ficheiro novo;
			# o anterior vai para logs/anteriores/, com a data em que esse treino começou.
			if novo_treino or cabecalho != ",".join(self.colunas):
				_arquivar(caminho, cabecalho)
				novo = True
		self.f = open(caminho, "a", encoding="utf-8", newline="")
		if novo:
			self.escrever_linha(self.colunas)

	def escrever_linha(self, valores):
		try:
			self.f.write(",".join(str(v) for v in valores) + "\n")
			self.f.flush()
		except Exception:
			if not self.avisou:   # avisa uma vez, não enche a consola
				self.avisou = True
				traceback.print_exc()

	def escrever(self, linha):
		self.escrever_linha([linha.get(c, "") for c in self.colunas])

	def fechar(self):
		try:
			self.f.close()
		except Exception:
			pass


def criar_callbacks_csv(nome_modelo, pasta_logs, episodio_inicial=0, inicio=None, novo_treino=False):
	"""Devolve os callbacks do SB3 que preenchem episodios.csv e treino.csv.

	episodio_inicial / inicio: para o fine-tuning continuar a numeração e o relógio do currículo.
	novo_treino: treino de raiz (não retomado); os CSV do treino anterior vão para anteriores/.
	"""
	from stable_baselines3.common.callbacks import BaseCallback
	from stable_baselines3.common.logger import KVWriter

	colunas_treino = _colunas_treino(nome_modelo)
	extra = ("data_hora", "tamanho_buffer") if nome_modelo == SAC_MLP else ("data_hora",)

	class EscritorTreino(KVWriter):
		"""Recebe tudo o que o SB3 regista em cada dump e guarda só as colunas escolhidas."""

		def __init__(self, caminho, extras):
			self.csv = _CSV(caminho, [c for c, _ in colunas_treino] + list(extra), novo_treino)
			self.extras = extras

		def write(self, key_values, key_excluded, step=0):
			linha = {c: _numero(key_values.get(k)) for c, k in colunas_treino if k in key_values}
			linha.update(self.extras())
			self.csv.escrever(linha)

		def close(self):
			self.csv.fechar()

	class EpisodiosCSV(BaseCallback):
		def __init__(self):
			super().__init__()
			self.csv = _CSV(os.path.join(pasta_logs, f"episodios_{nome_modelo}.csv"), COLUNAS_EPISODIOS, novo_treino)
			self.episodio = episodio_inicial
			self.inicio = time.perf_counter() if inicio is None else inicio
			self.melhor = None
			self.janelas = {k: deque(maxlen=JANELA) for k in ("r", "prog", "dur", "suc", "bat", "par")}
			self.fim_anterior = self.inicio if inicio is None else time.perf_counter()
			self.traj = _CSV(os.path.join(pasta_logs, f"trajetorias_{nome_modelo}.csv"), COLUNAS_TRAJETORIAS, novo_treino)
			self.passos_traj = []

		def _on_training_start(self):
			# Junta o treino.csv aos registos que o próprio SB3 já produz em cada dump.
			extras = lambda: {
				"data_hora": time.strftime("%Y-%m-%d %H:%M:%S"),
				**({"tamanho_buffer": self.model.replay_buffer.size()} if nome_modelo == SAC_MLP else {}),
			}
			self.escritor = EscritorTreino(os.path.join(pasta_logs, f"treino_{nome_modelo}.csv"), extras)
			self.model.logger.output_formats.append(self.escritor)

		def _on_step(self):
			infos = self.locals.get("infos", ())
			if (self.episodio + 1) % TRAJETORIA_CADA == 0 and infos:
				try:
					self._guardar_passo(infos[0])
				except Exception:
					traceback.print_exc()
			for info in infos:
				if "episode" in info:
					try:
						self._registar(info)
					except Exception:   # nunca deixar o registo matar o treino
						traceback.print_exc()
			return True

		def _guardar_passo(self, info):
			"""Guarda um passo do episódio atual (só nos episódios escolhidos para trajetória)."""
			acoes = self.locals.get("clipped_actions", self.locals.get("actions"))
			acao = np.clip(np.asarray(acoes, dtype=float).reshape(-1), -1.0, 1.0)
			self.passos_traj.append({
				"episodio": self.episodio + 1, "nivel_pista": info.get("nivel_pista", ""),
				"seed": info.get("seed", ""), "passo": len(self.passos_traj) + 1,
				"x": round(float(info.get("x", 0.0)), 1), "y": round(float(info.get("y", 0.0)), 1),
				"acel": round(float(acao[0]), 4), "direcao": round(float(acao[1]), 4),
				"velocidade_kmh": round(float(info.get("velocidade_kmh", 0.0)), 2),
				"progresso_fracao": round(float(info.get("progresso_fracao", 0.0)), 4),
				"recompensa": round(float(self.locals.get("rewards", [0.0])[0]), 4),
			})

		def _registar(self, info):
			ep = info["episode"]
			self.episodio += 1
			agora = time.perf_counter()
			tempo_episodio = agora - self.fim_anterior
			self.fim_anterior = agora
			for passo in self.passos_traj:   # trajetória do episódio que acabou de terminar
				self.traj.escrever(passo)
			self.passos_traj = []
			recompensa, duracao = float(ep["r"]), int(ep["l"])
			motivo = info.get("motivo", "")
			sucesso = int(bool(info.get("is_success", motivo == VOLTA)))
			batidas = int(info.get("batidas", 0))
			progresso = float(info.get("progresso_fracao", 0.0))
			t_sim = float(info.get("tempo_simulado_s", 0.0))
			self.melhor = recompensa if self.melhor is None else max(self.melhor, recompensa)
			for k, v in (("r", recompensa), ("prog", progresso), ("dur", duracao),
						 ("suc", sucesso), ("bat", int(batidas > 0)), ("par", int(motivo == PARADO))):
				self.janelas[k].append(v)
			media = lambda k: round(sum(self.janelas[k]) / len(self.janelas[k]), 4)
			self.csv.escrever({
				"episodio": self.episodio,
				"passos_totais": self.num_timesteps,
				"data_hora": time.strftime("%Y-%m-%d %H:%M:%S"),
				"tempo_real_s": round(agora - self.inicio, 2),
				"tempo_real_episodio_s": round(tempo_episodio, 3),
				"seed": "" if info.get("seed") is None else info["seed"],
				"fase": info.get("fase", ""),
				"nivel_pista": info.get("nivel_pista", ""),
				"nivel_curriculo": "" if info.get("nivel_episodio") in (None, "fine-tuning") else info["nivel_episodio"],
				"taxa_sucesso_nivel": info.get("taxa_sucesso_nivel", ""),
				"janela_n": info.get("janela_n", ""),
				"recompensa": round(recompensa, 4),
				"recompensa_por_passo": round(recompensa / duracao, 5) if duracao else "",
				"duracao_passos": duracao,
				"motivo": motivo,
				"sucesso": sucesso,
				"batidas": batidas,
				"progresso_fracao": round(progresso, 4),
				"tempo_simulado_s": round(t_sim, 3),
				"progresso_por_s": round(progresso / t_sim, 5) if t_sim > 0 else "",
				"recompensa_media": media("r"),
				"progresso_medio": media("prog"),
				"duracao_media": media("dur"),
				"taxa_sucesso": media("suc"),
				"taxa_batida": media("bat"),
				"taxa_parado": media("par"),
				"recompensa_maxima": round(self.melhor, 4),
			})

		def _on_training_end(self):
			self.fechar()

		def fechar(self):
			"""Fecha os ficheiros. Também é chamado quando o treino é interrompido ou falha:
			no Windows, um CSV que fique aberto não pode ser movido nem apagado."""
			self.csv.fechar()
			self.traj.fechar()
			escritor = getattr(self, "escritor", None)
			if escritor is not None:
				escritor.close()
				if escritor in self.model.logger.output_formats:
					self.model.logger.output_formats.remove(escritor)

	return [EpisodiosCSV()]
