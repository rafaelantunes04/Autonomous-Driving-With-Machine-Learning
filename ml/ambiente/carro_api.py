"""
Camada de simplificação para comunicar com o carro no godot.
"""

import traceback

SENSORES = {
	"esquerda_2": "estado_sensor_left_2",
	"esquerda": "estado_sensor_left",
	"frente": "estado_sensor_front",
	"direita": "estado_sensor_right",
	"direita_2": "estado_sensor_right_2",
}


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

	def acelerar(self, forca):
		"""
		Pedal para a frente. `forca`: 0 (solto) a 1 (a fundo).
		"""
		self._escrever("input_acel", _limitar(forca, 0.0, 1.0))

	def recuar(self, forca):
		"""
		Pedal para trás. `forca`: 0 a 1. 
		Trava se ainda vai para a frente; Faz marcha-atrás quando está quase parado.
		"""
		self._escrever("input_acel", -_limitar(forca, 0.0, 1.0))

	def virar(self, valor):
		"""
		Roda o volante. `valor`: -1 (todo à esquerda) a +1 (todo à direita).
		"""
		self._escrever("input_dir", _limitar(valor))

	def comando(self, acelerar, virar):
		"""
		Pedal e volante de uma vez, ambos em [-1, 1].
		"""
		self._escrever("input_acel", _limitar(acelerar))
		self._escrever("input_dir", _limitar(virar))

	def parar(self):
		"""
		Larga o pedal e põe o volante a direito.
		"""
		self.comando(0.0, 0.0)

	# leitura

	@property
	def velocidade(self):
		"""
		Velocidade na direção da frente, de -1 (marcha-atrás a fundo) a 1 (velocidade máxima).
		"""
		return self._ler("estado_obs_0")
 
	@property
	def velocidade_kmh(self):
		"""
		Velocidade na direção da frente, em km/h (negativa em marcha-atrás). Só para depuração.
		"""
		return self._ler("estado_velocidade_kmh")
 
	@property
	def rumo(self):
		"""Direção para onde o carro aponta, em graus de 0 a 360 (0 = eixo +X)."""
		return self._ler("estado_rumo")
 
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
