"""
Condução PPO+MLP (Fine-Tuned) determinística, com o modelo ZIP carregado pelo stable-baselines3.
"""

import os

from ml.ambiente.carro_api import CarroAPI
from ml.config import FRAMES_POR_ACAO, PPO_MLP, ficheiro_pesos
from ml.modelos import Politica

from py4godot.classes import gdclass
from py4godot.classes.Node import Node


@gdclass
class corrida_ppo_ft(Node):
	def _ready(self) -> None:
		self.carro = CarroAPI(self.get_parent())
		self.modelo = None
		self.frames = 0
		self.episodio = -1
		self.acao = [0.0, 0.0]

		caminho = ficheiro_pesos(f"{PPO_MLP}_fine_tuned")
		if not os.path.isfile(caminho):
			print("[%s_ft] não encontrei %s. Treina primeiro (cena treino_ppo.tscn)" % (PPO_MLP, caminho), flush=True)
			return

		self.modelo = Politica(PPO_MLP, caminho)
		print("[%s_ft] Modelo carregado: %s" % (PPO_MLP, caminho), flush=True)

	def _physics_process(self, _delta: float) -> None:
		if self.modelo is None:
			return

		episodio = int(self.get_parent().get("episodio_id"))
		if episodio != self.episodio:
			self.episodio = episodio
			self.frames = 0
			self.acao = [0.0, 0.0]
			self.modelo.reiniciar()

		if self.frames % FRAMES_POR_ACAO == 0:
			self.acao = self.modelo.prever(self.carro.observacao()).tolist()

		self.frames += 1
		self.carro.comando(*self.acao)