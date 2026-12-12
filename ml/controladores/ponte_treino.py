"""Ponte entre o Godot e o treino/avaliação dos modelos (corre como nó filho do carro)."""
import enum
import queue
import threading
import traceback
from py4godot.classes import gdclass
from py4godot.classes.Node import Node
from ml.ambiente.carro_api import CarroTreinoAPI
from ml.config import FRAMES_POR_ACAO, pasta_do_projeto

class Estado(enum.Enum):
	ESPERA = 0     # à espera de um comando do SB3
	CORRENDO = 1   # a deixar o carro andar FRAMES_POR_ACAO ticks


@gdclass
class ponte_treino(Node):
	"""Nó filho do carro: faz de simulador para o treino (thread de física do Godot)."""

	def _ready(self) -> None:
		from ml.ambiente.ambiente_interno import AmbienteInterno, TreinoInterrompido

		self.carro = CarroTreinoAPI(self.get_parent())
		self.q_cmd = queue.Queue()
		self.q_res = queue.Queue()
		self.parar = threading.Event()
		self.fim = threading.Event()
		self.estado = Estado.ESPERA
		self.frames = 0
		self.a_sair = False

		# O os.environ do Python embutido pode não refletir OS.set_environment.
		# Lê as opções diretamente do nó da cena, na thread do Godot.
		corrida = self.get_parent().get_parent()
		avaliacao = bool(corrida.get("modo_avaliacao"))
		conjunto = str(corrida.get("conjunto_avaliacao"))
		limite_pistas = int(corrida.get("avaliacao_limite_pistas"))
		pista = corrida.get_node("Pista")
		contexto = {
			"velocidade_simulacao": float(corrida.get("velocidade_treino")),
			"pista": {k: float(pista.get(k)) for k in ("largura", "num_pontos", "raio_min", "raio_max", "num_ganchos", "fator_gancho")},
		}
		config = None
		if not avaliacao:
			# As opções de treino só existem nas cenas de treino (scripts/corrida/corrida.gd).
			config = {
				"modelo": str(corrida.get("modelo_treino")),
				"passos": int(corrida.get("treino_passos")),
				"continuar": bool(corrida.get("treino_continuar")),
				"seed": int(corrida.get("treino_seed")),
				"guardar_cada": int(corrida.get("treino_guardar_cada")),
				"dispositivo": str(corrida.get("treino_dispositivo")),
			}
		self.pista = pista
		self.pista_cena = {k: (int(v) if k in ("num_pontos", "num_ganchos") else v) for k, v in contexto["pista"].items()}
		env = AmbienteInterno(self.q_cmd, self.q_res, self.parar, avaliacao=avaliacao)

		def correr():
			try:
				if avaliacao:
					from ml.avaliacao import avaliar, carregar_seeds
					if conjunto == "reais":
						# limite_pistas > 0 corta o nº de tentativas (para testar a integração)
						avaliar(env, pasta_do_projeto(), conjunto, contexto, limite=limite_pistas)
					else:
						seeds = carregar_seeds(pasta_do_projeto(), conjunto)
						if limite_pistas > 0:
							seeds = seeds[:limite_pistas]
						avaliar(env, pasta_do_projeto(), conjunto, contexto, seeds=seeds)
				else:
					from ml.treino.treinador import treinar
					treinar(env, config, pasta_do_projeto())
			except TreinoInterrompido:
				print("[ponte_treino] interrompido", flush=True)
			except Exception:
				traceback.print_exc()
			finally:
				self.fim.set()

		print("[ponte] Avaliação: " + conjunto if avaliacao else "[ponte] Treino %s: %d passos" % (config["modelo"], config["passos"]), flush=True)
		self.thread = threading.Thread(target=correr, daemon=True)
		self.thread.start()

	def _exit_tree(self) -> None:
		self.parar.set()

	def _physics_process(self, delta: float) -> None:
		if self.fim.is_set():
			self._fechar_jogo()
		elif self.estado == Estado.ESPERA:
			self._atender_comando()
		else:
			self._avancar_frames()

	def _fechar_jogo(self) -> None:
		if not self.a_sair:
			self.a_sair = True
			print("[ponte_treino] fim do treino, a fechar o jogo", flush=True)
			self.carro.sair()

	def _atender_comando(self) -> None:
		"""Recebe ("reset", seed, params_pista) ou ("step", ação) do SB3. O reset responde logo; o step deixa o carro andar."""
		try:
			cmd = self.q_cmd.get_nowait()
		except queue.Empty:
			return
		if cmd[0] == "reset":
			params = dict(self.pista_cena)
			params.update(cmd[2])
			self.carro.reiniciar(cmd[1], params)
			self.q_res.put(self.carro.resultado())
		else:   # "step"
			self.carro.comando(cmd[1][0], cmd[1][1])
			self.carro.congelar(False)
			self.frames = FRAMES_POR_ACAO
			self.estado = Estado.CORRENDO

	def _aplicar_pista(self, params: dict) -> None:
		"""Põe num_pontos / raio_min / raio_max na Pista; o que faltar volta ao valor da cena.

		A reconstrução fica suspensa enquanto se escreve, para a pista ser gerada uma só vez
		(no reiniciar a seguir) e não uma vez por parâmetro.
		"""
		self.pista.set("reconstrucao_suspensa", True)
		try:
			for nome in ("num_pontos", "raio_min", "raio_max"):
				self.pista.set(nome, params.get(nome, self.pista_cena[nome]))
		finally:
			self.pista.set("reconstrucao_suspensa", False)

	def _avancar_frames(self) -> None:
		"""Passados FRAMES_POR_ACAO ticks, congela o carro e devolve o resultado ao SB3."""
		self.frames -= 1
		if self.frames <= 0:
			self.carro.congelar(True)
			self.carro.avaliar()
			self.q_res.put(self.carro.resultado())
			self.estado = Estado.ESPERA