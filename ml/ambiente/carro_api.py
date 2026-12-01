"""
Camada de simplificação para comunicar com o carro no godot.

CarroAPI serve a condução (controladores de corrida); CarroTreinoAPI acrescenta
os comandos e resultados do treino por reforço (ver scripts/rl/treino_rl.gd).
"""

import traceback

SENSORES = {
	"esquerda_2": "estado_sensor_left_2",
	"esquerda": "estado_sensor_left",
	"frente": "estado_sensor_front",
	"direita": "estado_sensor_right",
	"direita_2": "estado_sensor_right_2",
}

# Tem de seguir a ordem do enum TreinoRL.Motivo
MOTIVOS = ("", "batida", "volta", "tempo")


def _limitar(valor, minimo=-1.0, maximo=1.0):
	"""
	Converte `valor` para float e limita-o ao intervalo [minimo, maximo].
	"""
	return max(minimo, min(maximo, float(valor)))


class CarroAPI:
	"""
	Interface simples para controlar o carro.
	"""

	def __init__(self, no_carro):
		self._no = no_carro
		self._erros_mostrados = set()

	# comandos

	def comando(self, acelerar, virar):
		"""
		Pedal e volante de uma vez, ambos em [-1, 1].
		"""
		self._escrever("input_acel", _limitar(acelerar))
		self._escrever("input_dir", _limitar(virar))

	# leitura

	@property
	def velocidade(self):
		"""
		Velocidade na direção da frente, de -1 (marcha-atrás a fundo) a 1 (velocidade máxima).
		"""
		return self._ler("estado_obs_0")

	@property
	def angulo_rodas(self):
		"""Ângulo das rodas da frente, de -1 (todo à esquerda) a 1 (todo à direita); 1.0 = 30°.

		É a observação 1 do modelo, calculada no Godot (scripts/rl/observacao_rl.gd).
		"""
		return self._ler("estado_obs_1")

	@property
	def sensores(self):
		"""Leitura dos 5 raycasts, de 0.0 (parede encostada) a 1.0 (livre)."""
		return {nome: self._ler(propriedade) for nome, propriedade in SENSORES.items()}

	def observacao(self):
		"""As 7 observações do modelo, na mesma ordem de scripts/rl/observacao_rl.gd."""
		s = self.sensores
		return [self.velocidade, self.angulo_rodas,
			s["esquerda_2"], s["esquerda"], s["frente"], s["direita"], s["direita_2"]]

	# ------------------------------------------------------------ interno

	def _escrever(self, propriedade, valor):
		"""Escreve `valor` numa propriedade do nó do carro. Se falhar, avisa uma vez e continua."""
		try:
			self._no.set(propriedade, valor)
		except Exception:
			self._avisar("set", propriedade)

	def _ler(self, propriedade):
		"""Lê uma propriedade numérica do nó do carro como float. Se falhar, avisa uma vez e devolve 0.0."""
		try:
			return float(self._no.get(propriedade))
		except Exception:
			self._avisar("get", propriedade)
			return 0.0

	def _avisar(self, operacao, propriedade):
		"""Imprime o erro atual só da primeira vez, para não encher a consola 60x por segundo."""
		chave = (operacao, propriedade)
		if chave in self._erros_mostrados:
			return
		self._erros_mostrados.add(chave)
		print("[carro_api] %s('%s') falhou:" % (operacao, propriedade))
		traceback.print_exc()


class CarroTreinoAPI(CarroAPI):
	"""CarroAPI com os comandos e resultados do treino."""

	def reiniciar(self, seed):
		"""Pista nova e carro na partida, parado e congelado até ao primeiro passo."""
		self._escrever("rl_reset", int(seed))

	def congelar(self, congelado):
		"""True pára a física do carro (entre ações); False deixa-a correr."""
		self._escrever("rl_congelado", bool(congelado))

	def avaliar(self):
		"""Fecha um passo: calcula a recompensa e se o episódio acabou."""
		self._escrever("rl_avaliar", True)

	def sair(self):
		"""Fecha o jogo."""
		self._escrever("rl_sair", True)

	def resultado(self):
		"""Observação, recompensa e estado do episódio, num dicionário simples."""
		motivo = int(self._ler("rl_motivo"))
		return {
			"obs": self.observacao(),
			"recompensa": self._ler("rl_recompensa"),
			"batidas": int(self._ler("rl_batidas")),
			"progresso_fracao": self._ler("rl_progresso_fracao"),
			"tempo_simulado_s": self._ler("rl_tempo_simulado"),
			"terminado": bool(self._ler("rl_terminado")),
			"motivo": MOTIVOS[motivo] if 0 <= motivo < len(MOTIVOS) else "",
		}
