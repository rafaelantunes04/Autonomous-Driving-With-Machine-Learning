"""Controlador Python que conduz o carro com o modelo PPO treinado (via py4godot).

O modelo vem de ml/pesos/ppo_mlp.zip (escrito pelo treino) e é carregado
com stable-baselines3, em CPU, com ação determinística.

As 7 observações (velocidade, ângulo das rodas e 5 raycasts) são calculadas no Godot (scripts/rl/observacao_rl.gd) e lidas
a partir das propriedades da CarroAPI (velocidade, angulo_rodas, sensores). Tal como no treino, o modelo escolhe uma ação a cada
4 ticks de física e mantém-na entre escolhas.

IMPORTANTE: o nome da classe tem de ser igual ao nome do ficheiro
(corrida_ppo.py -> class corrida_ppo).
"""

import os
import sys
from pathlib import Path
try:
    _RAIZ = str(Path(__file__).resolve().parents[2])
except NameError:
    _RAIZ = os.getcwd()
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from py4godot.classes import gdclass
from py4godot.classes.Node import Node

from ml.ambiente.carro_api import CarroAPI
import numpy as np

from ml.constantes import FICHEIRO_PESOS, FRAMES_POR_ACAO, OBSERVACOES, pasta_ml
from ml.modelos.modelos_io import carregar_modelo, validar_espacos

INTERVALO_PRINT = 1.0


def _procurar_pesos():
	"""Caminho do ZIP do modelo, ou None se ainda não houver treino."""
	caminho = os.path.join(pasta_ml(), FICHEIRO_PESOS)
	return caminho if os.path.isfile(caminho) else None


@gdclass
class corrida_ppo(Node):
	"""Nó que o Godot anexa ao carro e que o comanda a cada tick de física."""

	def _ready(self) -> None:
		"""Liga-se ao carro (o nó pai) e carrega a rede."""
		self.carro = CarroAPI(self.get_parent())
		self.tempo = 0.0
		self.proximo_print = 0.0
		self.frames = 0
		self.acao = [0.0, 0.0]
		self.rede = None

		caminho = _procurar_pesos()
		if caminho is None:
			print("[corrida_ppo] não encontrei %s. Treina primeiro (cena treino_ppo.tscn)" % FICHEIRO_PESOS)
			return
		modelo = carregar_modelo("ppo_mlp", caminho)
		try:
			validar_espacos(modelo, OBSERVACOES)
		except ValueError:
			print("[corrida_ppo] %s não corresponde às observações/ações do carro (%d observações): é de um modelo antigo. Treina de novo." % (caminho, OBSERVACOES))
			return
		self.rede = modelo
		print("[corrida_ppo] pronto, pesos em", caminho)

	def _physics_process(self, delta: float) -> None:
		"""A cada FRAMES_POR_ACAO ticks lê as observações e escolhe uma nova ação."""
		if self.rede is None:
			return
		self.tempo += delta

		if self.frames % FRAMES_POR_ACAO == 0:
			s = self.carro.sensores
			observacao = [self.carro.velocidade, self.carro.angulo_rodas,
				s["esquerda_2"], s["esquerda"], s["frente"], s["direita"], s["direita_2"]]
			acao, _ = self.rede.predict(np.asarray(observacao, dtype=np.float32), deterministic=True)
			self.acao = np.asarray(acao).reshape(2).tolist()
		self.frames += 1

		if self.acao[0] >= 0:
			self.carro.acelerar(self.acao[0])
		else:
			self.carro.recuar(-self.acao[0])
		self.carro.virar(self.acao[1])

		if self.tempo >= self.proximo_print:
			self.proximo_print += INTERVALO_PRINT
			print("[corrida_ppo] velocidade=%.0f km/h | acel=%.2f | volante=%.2f" % (
				self.carro.velocidade_kmh, self.acao[0], self.acao[1]))