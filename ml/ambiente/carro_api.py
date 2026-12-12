"""
Camada de simplificação para comunicar com o carro no godot.

CarroAPI serve a condução (controladores de corrida); CarroTreinoAPI acrescenta
os comandos e resultados do treino por reforço (ver scripts/rl/treino_rl.gd).
"""

import traceback

from ml.config import MOTIVOS, NUM_OBSERVACOES

# Posição de cada raycast nas observações (ver scripts/rl/observacao_rl.gd).
SENSORES = {
	"esquerda_3": 4,
	"esquerda_2": 5,
	"esquerda": 6,
	"frente": 7,
	"direita": 8,
	"direita_2": 9,
	"direita_3": 10,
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
		"""Ângulo das rodas da frente, de -1 (todo à esquerda) a 1 (todo à direita); 1.0 = ângulo máximo de direção (30° por omissão).

		É a observação 1 do modelo, calculada no Godot (scripts/rl/observacao_rl.gd).
		"""
		return self._ler("estado_obs_1")

	@property
	def sensores(self):
		"""Leitura dos 7 raycasts, de 0.0 (parede encostada) a 1.0 (livre)."""
		return {nome: self._ler("estado_obs_%d" % i) for nome, i in SENSORES.items()}

	def observacao(self):
		"""As observações do modelo, na mesma ordem de scripts/rl/observacao_rl.gd."""
		return [self._ler("estado_obs_%d" % i) for i in range(NUM_OBSERVACOES)]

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

	def reiniciar(self, seed, params_pista=None):
		"""Pista nova e carro na partida, parado e congelado até ao primeiro passo."""
		p = params_pista or {}
		self._escrever("rl_num_pontos", int(p.get("num_pontos", 12)))
		self._escrever("rl_raio_min", float(p.get("raio_min", 300.0)))
		self._escrever("rl_raio_max", float(p.get("raio_max", 600.0)))
		self._escrever("rl_num_ganchos", int(p.get("num_ganchos", 0)))
		self._escrever("rl_fator_gancho", float(p.get("fator_gancho", 0.35)))
		self._escrever("rl_pista_real", int(p.get("pista_real", -1)))   # -1 = pista gerada
		self._escrever("rl_sentido", int(p.get("sentido", 1)))
		self._escrever("rl_partida", float(p.get("partida", 0.0)))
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
			"x": self._ler("rl_pos_x"),
			"y": self._ler("rl_pos_y"),
			"velocidade_kmh": self._ler("estado_velocidade_kmh"),
			"limite_passos": int(self._ler("rl_limite_passos")),
			"terminado": bool(self._ler("rl_terminado")),
			"motivo": MOTIVOS[motivo] if 0 <= motivo < len(MOTIVOS) else "",
		}
