extends RefCounted
class_name TreinoRL
## Regras do treino por reforço (recompensa e fim de episódio) para UM carro.
## Não fala com o Python: o Carro expõe estes valores como propriedades simples
## (rl_*) e quem treina (ponte_treino.py, via py4godot) lê-as com get().

## A ordem faz parte da interface com o Python (MOTIVOS em ml/config.py).
## BATIDA e PARADO são falhas (fim de episódio com penalização). TEMPO é só o limite de
## segurança, que não depende do que o carro faz: o treino trata-o como corte, não como falha.
enum Motivo { NENHUM, BATIDA, VOLTA, TEMPO, PARADO }

## Ticks de física por ação. Tem de ser igual a FRAMES_POR_ACAO em config.py.
const FRAMES_POR_ACAO: int = 4
## O episódio acaba se a volta não avançar durante este nº de passos (~6,7 s): carro parado,
## preso na parede, às voltas ou a andar para trás. Medido com o SAC (80 pistas de validação):
## numa volta válida o maior troço sem progresso foi de 55 passos (num gancho); um carro preso
## nunca recuperou em 400 passos. 100 deixa margem para os ganchos e corta as paragens cedo.
const LIMITE_PASSOS_SEM_PROGRESSO: int = 100
const AVANCO_MINIMO_PX: float = 2.0      # px além do melhor progresso para contar como avanço
const LIMITE_PASSOS_TOTAL: int = 4800    # segurança: ~320 s simulados
## Nas pistas compridas (as reais têm 21 000-49 000 px) o limite de segurança cresce com o
## comprimento: dá para uma volta a uma média de 6 px por passo (~30 km/h).
const PX_MINIMOS_POR_PASSO: float = 6.0

## Pistas reais para a avaliação final. A ordem tem de ser igual à de PISTAS_REAIS em ml/config.py.
const PISTAS_REAIS: Array[String] = [
	"res://cenas/pista_monaco.tscn",
	"res://cenas/pista_estoril.tscn",
	"res://cenas/pista_silverstone.tscn",
]

# Recompensa
const PESO_PROGRESSO: float = 1.0 / 25.0   # por px avançado ao longo da pista
const PESO_VELOCIDADE: float = 0.02        # por passo, a velocidade para a frente de 0 a 1
const PENALIZACAO_BATIDA: float = 5.0
## Ficar parado (ou às voltas) tem de custar o mesmo que bater NO MOMENTO EM QUE O CARRO DECIDE.
## A batida chega logo (~10-20 passos: 5 x 0,99^15 = ~4,3); a paragem só chega 100 passos depois,
## e com gamma = 0,99 vale 0,99^100 = 0,37 do valor escrito: 15 x 0,37 = ~5,5. Com 5 (como a
## batida) valia só ~1,1 e o PPO preferia ficar parado antes das curvas em S a arriscá-las.
## Não deve ser muito maior: bater de propósito passaria a ser a forma de fugir ao castigo.
const PENALIZACAO_PARADO: float = 15.0
const BONUS_VOLTA: float = 20.0
const MARGEM_PROGRESSO: float = 1.8        # progresso máximo por passo = margem x o que a velocidade máxima permite

var recompensa: float = 0.0
var terminado: bool = false
var motivo: int = Motivo.NENHUM
var progresso_total: float = 0.0
var batidas: int = 0
var passos: int = 0
var limite_total: int = LIMITE_PASSOS_TOTAL   ## limite de segurança deste episódio
var passos_sem_progresso: int = 0
var _melhor_progresso: float = 0.0

var _carro: Carro
var _corrida: Corrida
var _obs: ObservacaoRL
var _ultimo_progresso: float = 0.0


func _init(carro: Carro, corrida: Corrida, obs: ObservacaoRL) -> void:
	_carro = carro
	_corrida = corrida
	_obs = obs
	_carro.colidiu.connect(_ao_colidir)


func _ao_colidir(_colisor: Node, _velocidade_kmh: float) -> void:
	batidas += 1


## Nova pista com parâmetros de dificuldade e carro na partida.
func reiniciar_com_nivel(seed_: int, num_pontos: int, raio_min: float, raio_max: float,
		num_ganchos: int = 0, fator_gancho: float = 0.35) -> void:
	var pista := _corrida.get_node_or_null("Pista") as Pista
	if pista != null:
		pista.usar_pista_gerada()
		pista.reconstrucao_suspensa = true
		pista.num_pontos = num_pontos
		pista.raio_min = raio_min
		pista.raio_max = raio_max
		pista.num_ganchos = num_ganchos
		pista.fator_gancho = fator_gancho
		pista.reconstrucao_suspensa = false
	reiniciar(seed_)


## Pista real n.º `indice` de PISTAS_REAIS, num sentido (1 ou -1) e com a partida numa fração da volta.
func reiniciar_pista_real(indice: int, sentido: int, partida: float) -> void:
	var pista := _corrida.get_node_or_null("Pista") as Pista
	if pista == null or indice < 0 or indice >= PISTAS_REAIS.size():
		push_error("Pista real inválida: %d" % indice)
		return
	pista.usar_pista_real(PISTAS_REAIS[indice], sentido, partida)
	reiniciar(0)


## Nova pista e carro na partida, parado (a física fica congelada até ao 1.º passo).
func reiniciar(seed_: int) -> void:
	_corrida.gerar_pista(seed_)
	_corrida.set_physics_process(false)   # sem relógio nem fim automático da Corrida
	_obs.invalidar()
	_carro.invalidar_observacao()
	passos = 0
	passos_sem_progresso = 0
	_melhor_progresso = 0.0
	batidas = 0
	progresso_total = 0.0
	recompensa = 0.0
	terminado = false
	motivo = Motivo.NENHUM
	_carro.aplicar_comandos(0.0, 0.0)
	_carro.set_physics_process(false)
	_ultimo_progresso = _obs.localizar(_carro.global_position)["progresso"]
	limite_total = maxi(LIMITE_PASSOS_TOTAL, ceili(_obs.comprimento_pista() / PX_MINIMOS_POR_PASSO))


## Chamado depois de FRAMES_POR_ACAO ticks de física com a ação aplicada.
func avaliar() -> void:
	passos += 1
	if terminado:
		recompensa = 0.0
		return

	var comprimento := _obs.comprimento_pista()
	var avanco := _avanco_desde_ultimo_passo(comprimento)
	progresso_total += avanco
	if progresso_total > _melhor_progresso + AVANCO_MINIMO_PX:
		_melhor_progresso = progresso_total
		passos_sem_progresso = 0
	else:
		passos_sem_progresso += 1

	# Velocidade para a frente, de 0 a 1 (a mesma que a rede vê em obs[0]).
	var v_frente: float = clampf(
		_carro.velocity.dot(_carro.transform.x) / maxf(_carro.velocidade_max, 1.0), 0.0, 1.0)

	recompensa = avanco * PESO_PROGRESSO + PESO_VELOCIDADE * v_frente

	if batidas > 0:
		recompensa -= PENALIZACAO_BATIDA
		motivo = Motivo.BATIDA
	elif progresso_total >= comprimento:
		recompensa += BONUS_VOLTA
		motivo = Motivo.VOLTA
	elif passos_sem_progresso >= LIMITE_PASSOS_SEM_PROGRESSO:
		recompensa -= PENALIZACAO_PARADO
		motivo = Motivo.PARADO
	elif passos >= limite_total:
		motivo = Motivo.TEMPO

	terminado = motivo != Motivo.NENHUM
	if terminado:
		_carro.aplicar_comandos(0.0, 0.0)


## Px avançados ao longo da pista desde o último passo (corrige a passagem pela linha de partida
## e limita saltos impossíveis).
func _avanco_desde_ultimo_passo(comprimento: float) -> float:
	var atual: float = _obs.localizar(_carro.global_position)["progresso"]
	var avanco: float = atual - _ultimo_progresso
	if avanco > comprimento * 0.5:
		avanco -= comprimento
	elif avanco < -comprimento * 0.5:
		avanco += comprimento
	_ultimo_progresso = atual
	var limite: float = _carro.velocidade_max * FRAMES_POR_ACAO / 60.0 * MARGEM_PROGRESSO
	return clampf(avanco, -limite, limite)


func progresso_fracao() -> float:
	return clampf(progresso_total / maxf(_obs.comprimento_pista(), 1.0), 0.0, 1.0)
