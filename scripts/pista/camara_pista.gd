extends Camera2D
class_name CamaraPista

## Câmara com dois modos: vista geral da pista (definida pela Corrida, por isso
## acompanha a pista atual, o tamanho da janela e a zona ocupada pelo HUD) ou a
## seguir um carro. As mudanças de modo fazem uma transição suave (posição e zoom).

## Velocidade da transição e do seguimento: maior = a câmara acompanha mais depressa.
@export var suavidade: float = 10.0

var _vista_posicao := Vector2.ZERO
var _vista_zoom := Vector2.ONE
var _alvo: Node2D = null
var _zoom_alvo := Vector2.ONE
var _desvio_ecra := Vector2.ZERO
var _a_transitar: bool = false


func _ready() -> void:
	ignore_rotation = true


## Aplica a vista geral: posição (global) e zoom. Se a câmara estiver a seguir um
## carro, só guarda a vista para quando voltar a ela.
func definir_vista_geral(posicao_global: Vector2, nivel_zoom: Vector2) -> void:
	_vista_posicao = posicao_global
	_vista_zoom = nivel_zoom
	if _alvo == null and not _a_transitar:
		global_position = posicao_global
		zoom = nivel_zoom
		rotation = 0.0


## Passa a seguir `alvo` com este zoom.
func seguir(alvo: Node2D, nivel_zoom: Vector2) -> void:
	_alvo = alvo
	_zoom_alvo = nivel_zoom
	_a_transitar = true


## Volta à vista geral.
func vista_geral() -> void:
	_alvo = null
	_a_transitar = true


## Deslocamento (em pixéis do ecrã) do centro da zona livre do ecrã (a que o HUD não
## tapa) em relação ao centro da janela. O carro seguido fica no centro dessa zona.
func definir_desvio_ecra(desvio: Vector2) -> void:
	_desvio_ecra = desvio


func a_seguir() -> Node2D:
	return _alvo


func _process(delta: float) -> void:
	var destino_posicao: Vector2
	var destino_zoom: Vector2
	if _alvo != null and is_instance_valid(_alvo):
		destino_zoom = _zoom_alvo
		destino_posicao = _alvo.global_position - _desvio_ecra / destino_zoom.x
	elif _a_transitar:
		_alvo = null
		destino_zoom = _vista_zoom
		destino_posicao = _vista_posicao
	else:
		return

	var k := 1.0 - exp(-suavidade * delta)
	global_position = global_position.lerp(destino_posicao, k)
	# O zoom interpola-se em escala logarítmica para a transição parecer uniforme.
	zoom = Vector2.ONE * exp(lerpf(log(zoom.x), log(destino_zoom.x), k))
	rotation = 0.0

	# Chegou à vista geral: fixa-a (e deixa de transitar).
	if _alvo == null and global_position.distance_to(destino_posicao) < 1.0 \
			and absf(zoom.x / destino_zoom.x - 1.0) < 0.005:
		global_position = destino_posicao
		zoom = destino_zoom
		_a_transitar = false