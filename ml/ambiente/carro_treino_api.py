"""Extensão da CarroAPI só para o treino por reforço (ver scripts/rl/treino_rl.gd)."""

from ml.ambiente.carro_api import CarroAPI

# Tem de seguir a ordem do enum TreinoRL.Motivo
MOTIVOS = ("", "batida", "volta", "tempo")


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
		s = self.sensores
		return {
			# Mesma ordem de scripts/rl/observacao_rl.gd
			"obs": [self.velocidade, self.angulo_rodas,
				s["esquerda_2"], s["esquerda"], s["frente"], s["direita"], s["direita_2"]],
			"recompensa": self._ler("rl_recompensa"),
			"batidas": int(self._ler("rl_batidas")),
			"progresso_fracao": self._ler("rl_progresso_fracao"),
			"tempo_simulado_s": self._ler("rl_tempo_simulado"),
			"terminado": bool(self._ler("rl_terminado")),
			"motivo": MOTIVOS[motivo] if 0 <= motivo < len(MOTIVOS) else "",
		}
