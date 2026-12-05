"""
Experiência: o mesmo modelo PPO+LSTM, mas com a memória limpa antes de cada decisão.
Serve para comparar com corrida_ppo_lstm.py. Usa os mesmos pesos (não há treino à parte).
"""
import os

from ml.ambiente.carro_api import CarroAPI
from ml.config import FRAMES_POR_ACAO, PPO_LSTM, ficheiro_pesos
from ml.modelos import Politica

from py4godot.classes import gdclass
from py4godot.classes.Node import Node


@gdclass
class corrida_ppo_lstm_nomem(Node):
	def _ready(self) -> None:
		self.carro = CarroAPI(self.get_parent())
		self.modelo = None
		self.frames = 0
		self.episodio = -1
		self.acao = [0.0, 0.0]

		caminho = ficheiro_pesos(PPO_LSTM)
		if not os.path.isfile(caminho):
			print("[%s] não encontrei %s. Treina primeiro (cena treino_ppo_lstm.tscn)" % (PPO_LSTM, caminho), flush=True)
			return

		self.modelo = Politica(PPO_LSTM, caminho)
		print("[%s sem memória] Modelo carregado: %s" % (PPO_LSTM, caminho), flush=True)

	def _physics_process(self, _delta: float) -> None:
		if self.modelo is None:
			return

		episodio = int(self.get_parent().get("episodio_id"))
		if episodio != self.episodio:
			self.episodio = episodio
			self.frames = 0
			self.acao = [0.0, 0.0]

		if self.frames % FRAMES_POR_ACAO == 0:
			self.modelo.reiniciar()   # sem memória: cada decisão é como a primeira do episódio
			self.acao = self.modelo.prever(self.carro.observacao()).tolist()

		self.frames += 1
		self.carro.comando(*self.acao)