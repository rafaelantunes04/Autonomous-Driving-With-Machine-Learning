"""Registos CSV do treino, simples e prontos para analisar (pandas, Excel, etc.).

Ficam em <projeto>/logs/, um par de ficheiros por modelo, onde cada
execução acrescenta linhas. Um CSV com colunas diferentes das atuais é renomeado, não apagado:

- episodios_<modelo>.csv: uma linha por episódio terminado.
- treino_<modelo>.csv:    uma linha por atualização/ciclo de aprendizagem.

Um erro a escrever um CSV nunca interrompe o treino.
"""

import os
import time
import traceback
from collections import deque

from ml.config import SAC_MLP, VOLTA

# Nº de episódios usados nas médias móveis do episodios.csv.
JANELA = 20

COLUNAS_EPISODIOS = (
	"episodio",            # nº do episódio dentro desta execução
	"passos_totais",       # passos do modelo até ao fim do episódio (continua ao retomar)
	"data_hora",
	"tempo_real_s",        # segundos reais desde o início desta execução
	"seed",                # seed da pista (permite repetir o episódio)
	"recompensa",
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


class _CSV:
	"""Ficheiro CSV com cabeçalho, aberto durante o treino e gravado linha a linha."""

	def __init__(self, caminho, colunas):
		self.caminho, self.colunas, self.avisou = caminho, tuple(colunas), False
		os.makedirs(os.path.dirname(caminho), exist_ok=True)
		novo = not os.path.isfile(caminho) or os.path.getsize(caminho) == 0
		if not novo:
			with open(caminho, encoding="utf-8") as f:
				cabecalho = f.readline().rstrip("\r\n")
			if cabecalho != ",".join(self.colunas):
				base, extensao = os.path.splitext(caminho)
				os.replace(caminho, "%s.antigo-%d%s" % (base, time.time_ns(), extensao))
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


def criar_callbacks_csv(nome_modelo, pasta_logs):
	"""Devolve os callbacks do SB3 que preenchem episodios.csv e treino.csv."""
	from stable_baselines3.common.callbacks import BaseCallback
	from stable_baselines3.common.logger import KVWriter

	colunas_treino = _colunas_treino(nome_modelo)
	extra = ("data_hora", "tamanho_buffer") if nome_modelo == SAC_MLP else ("data_hora",)

	class EscritorTreino(KVWriter):
		"""Recebe tudo o que o SB3 regista em cada dump e guarda só as colunas escolhidas."""

		def __init__(self, caminho, extras):
			self.csv = _CSV(caminho, [c for c, _ in colunas_treino] + list(extra))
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
			self.csv = _CSV(os.path.join(pasta_logs, f"episodios_{nome_modelo}.csv"), COLUNAS_EPISODIOS)
			self.episodio = 0
			self.inicio = time.perf_counter()
			self.melhor = None
			self.janelas = {k: deque(maxlen=JANELA) for k in ("r", "prog", "dur", "suc", "bat")}

		def _on_training_start(self):
			# Junta o treino.csv aos registos que o próprio SB3 já produz em cada dump.
			extras = lambda: {
				"data_hora": time.strftime("%Y-%m-%d %H:%M:%S"),
				**({"tamanho_buffer": self.model.replay_buffer.size()} if nome_modelo == SAC_MLP else {}),
			}
			self.escritor = EscritorTreino(os.path.join(pasta_logs, f"treino_{nome_modelo}.csv"), extras)
			self.model.logger.output_formats.append(self.escritor)

		def _on_step(self):
			for info in self.locals.get("infos", ()):
				if "episode" in info:
					try:
						self._registar(info)
					except Exception:   # nunca deixar o registo matar o treino
						traceback.print_exc()
			return True

		def _registar(self, info):
			ep = info["episode"]
			self.episodio += 1
			recompensa, duracao = float(ep["r"]), int(ep["l"])
			motivo = info.get("motivo", "")
			sucesso = int(bool(info.get("is_success", motivo == VOLTA)))
			batidas = int(info.get("batidas", 0))
			progresso = float(info.get("progresso_fracao", 0.0))
			t_sim = float(info.get("tempo_simulado_s", 0.0))
			self.melhor = recompensa if self.melhor is None else max(self.melhor, recompensa)
			for k, v in (("r", recompensa), ("prog", progresso), ("dur", duracao),
						 ("suc", sucesso), ("bat", int(batidas > 0))):
				self.janelas[k].append(v)
			media = lambda k: round(sum(self.janelas[k]) / len(self.janelas[k]), 4)
			self.csv.escrever({
				"episodio": self.episodio,
				"passos_totais": self.num_timesteps,
				"data_hora": time.strftime("%Y-%m-%d %H:%M:%S"),
				"tempo_real_s": round(time.perf_counter() - self.inicio, 2),
				"seed": "" if info.get("seed") is None else info["seed"],
				"recompensa": round(recompensa, 4),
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
				"recompensa_maxima": round(self.melhor, 4),
			})

		def _on_training_end(self):
			self.csv.fechar()
			escritor = getattr(self, "escritor", None)
			if escritor is not None:
				escritor.close()
				if escritor in self.model.logger.output_formats:
					self.model.logger.output_formats.remove(escritor)

	return [EpisodiosCSV()]
