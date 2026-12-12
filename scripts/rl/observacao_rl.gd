extends RefCounted
class_name ObservacaoRL
## Posição do carro na pista (usada na recompensa) e as 11 observações do modelo, calculadas
## dentro do Godot. A ordem faz parte da interface com os modelos treinados:
## se a mudares, tens de os treinar de novo.
##
## 0 velocidade longitudinal,
## 1 ângulo das rodas,
## 2 acelerador efetivo (suavizado),
## 3 velocidade lateral (derrapagem; positivo = para a direita),
## 4-10 raycasts (1.0 = livre, 0.0 = parede encostada), da esquerda para a direita:
## esquerda_3, esquerda_2, esquerda, frente, direita, direita_2, direita_3.
const TAMANHO: int = 11

const ESCALA_LATERAL: float = 0.1   ## velocidade lateral normalizada para 10% da velocidade máxima

var comprimento: float = 0.0   ## comprimento da linha central, em px

var _pista: Pista
var _distancias := PackedFloat32Array()


func _init(pista: Pista) -> void:
	_pista = pista
	_pista.pista_alterada.connect(invalidar)


func invalidar() -> void:
	_distancias = PackedFloat32Array()


## Comprimento da linha central, em px.
func comprimento_pista() -> float:
	if _distancias.size() != _pista.linha_central.size():
		_preparar()
	return comprimento


func _preparar() -> void:
	var linha: PackedVector2Array = _pista.linha_central
	_distancias = PackedFloat32Array()
	comprimento = 0.0
	var n := linha.size()
	for i in range(n):
		_distancias.append(comprimento)
		comprimento += linha[i].distance_to(linha[(i + 1) % n])


## progresso (px ao longo da linha central), lateral (px, com sinal), tangente e alvo.
func localizar(pos_global: Vector2) -> Dictionary:
	var linha: PackedVector2Array = _pista.linha_central
	if linha.size() < 2:
		return {"progresso": 0.0, "lateral": 0.0, "tangente": Vector2.RIGHT, "alvo": Vector2.RIGHT}
	if _distancias.size() != linha.size():
		_preparar()

	var pos: Vector2 = _pista.to_local(pos_global)
	var melhor_d: float = INF
	var melhor_i: int = 0
	var melhor_t: float = 0.0
	var melhor_p := Vector2.ZERO
	var n := linha.size()
	for i in range(n):
		var a: Vector2 = linha[i]
		var b: Vector2 = linha[(i + 1) % n]
		var ab: Vector2 = b - a
		var t: float = clampf((pos - a).dot(ab) / maxf(ab.length_squared(), 0.001), 0.0, 1.0)
		var p: Vector2 = a + ab * t
		var d: float = pos.distance_squared_to(p)
		if d < melhor_d:
			melhor_d = d
			melhor_i = i
			melhor_t = t
			melhor_p = p

	var tangente: Vector2 = (linha[(melhor_i + 1) % n] - linha[melhor_i]).normalized()
	var normal := Vector2(-tangente.y, tangente.x)
	return {
		"progresso": _distancias[mini(melhor_i, _distancias.size() - 1)] + linha[melhor_i].distance_to(linha[(melhor_i + 1) % n]) * melhor_t,
		"lateral": (pos - melhor_p).dot(normal),
		"tangente": tangente,
		"alvo": linha[(melhor_i + 15) % n] - pos,
	}


func calcular(carro: Carro) -> PackedFloat32Array:
	var vmax: float = maxf(carro.velocidade_max, 1.0)
	return PackedFloat32Array([
		clampf(carro.velocity.dot(carro.transform.x) / vmax, -1.0, 1.0),
		clampf(carro.direcao_rodas / deg_to_rad(carro.angulo_direcao), -1.0, 1.0),
		clampf(carro.acelerador_efetivo, -1.0, 1.0),
		clampf(carro.velocity.dot(carro.transform.y) / (vmax * ESCALA_LATERAL), -1.0, 1.0),
		carro.estado_sensor_left_3, carro.estado_sensor_left_2, carro.estado_sensor_left,
		carro.estado_sensor_front,
		carro.estado_sensor_right, carro.estado_sensor_right_2, carro.estado_sensor_right_3,
	])
