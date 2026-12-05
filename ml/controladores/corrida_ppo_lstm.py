"""
Condução PPO+LSTM determinística, com o modelo ZIP carregado pelo sb3_contrib.
"""
import os

from ml.ambiente.carro_api import CarroAPI
from ml.config import FRAMES_POR_ACAO, PPO_LSTM, ficheiro_pesos
from ml.modelos import Politica

from py4godot.classes import gdclass
from py4godot.classes.Node import Node


@gdclass
class corrida_ppo_lstm(Node):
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
		print("[%s] Modelo carregado: %s" % (PPO_LSTM, caminho), flush=True)

	def _physics_process(self, _delta: float) -> None:
		if self.modelo is None:
			return

		episodio = int(self.get_parent().get("episodio_id"))
		if episodio != self.episodio:
			self.episodio = episodio
			self.frames = 0
			self.acao = [0.0, 0.0]
			# Cada reinício do carro começa com memória limpa (LSTM).
			self.modelo.reiniciar()

		if self.frames % FRAMES_POR_ACAO == 0:
			self.acao = self.modelo.prever(self.carro.observacao()).tolist()

		self.frames += 1
		self.carro.comando(*self.acao)