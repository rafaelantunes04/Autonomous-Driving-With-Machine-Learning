"""
Condução PPO+MLP determinística, com o modelo ZIP carregado pelo stable-baselines3.
"""

import os
import numpy as np

from ml.ambiente.carro_api import CarroAPI
from ml.constantes import FRAMES_POR_ACAO, PPO_MLP, ficheiro_pesos
from ml.modelos.modelos_io import carregar_modelo

from py4godot.classes import gdclass
from py4godot.classes.Node import Node


@gdclass
class corrida_ppo(Node):
	def _ready(self) -> None:
		self.carro = CarroAPI(self.get_parent())
		self.modelo = None
		self.frames = 0
		self.episodio = -1
		self.acao = [0.0, 0.0]

		caminho = ficheiro_pesos(PPO_MLP)
		if not os.path.isfile(caminho):
			print("[%s] não encontrei %s. Treina primeiro (cena treino_ppo.tscn)" % (PPO_MLP, caminho), flush=True)
			return

		self.modelo = carregar_modelo(PPO_MLP, caminho)
		print("[%s] Modelo carregado: %s" % (PPO_MLP, caminho), flush=True)

	def _physics_process(self, _delta: float) -> None:
		if self.modelo is None:
			return

		episodio = int(self.get_parent().get("episodio_id"))
		if episodio != self.episodio:
			self.episodio = episodio
			self.frames = 0
			self.acao = [0.0, 0.0]

		if self.frames % FRAMES_POR_ACAO == 0:
			s = self.carro.sensores
			observacao = [self.carro.velocidade, self.carro.angulo_rodas,
				s["esquerda_2"], s["esquerda"], s["frente"], s["direita"], s["direita_2"]]
			acao, _ = self.modelo.predict(np.asarray(observacao, dtype=np.float32), deterministic=True)
			self.acao = np.asarray(acao).reshape(2).tolist()

		self.frames += 1
		self.carro.comando(*self.acao)