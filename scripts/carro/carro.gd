extends CharacterBody2D
class_name Carro

# ------------------------------------------------------------------ Física
@export_group("Motor")
@export var potencia_motor: float = 560.0      ## força máxima a baixa velocidade
@export var potencia_travao: float = 800.0
@export var velocidade_max: float = 600.0
@export var velocidade_max_re: float = 150.0
@export var tempo_acelerador: float = 1.2      ## s para o acelerador ir de 0 a 100%
@export var tempo_largar: float = 0.4          ## s para largar o acelerador

@export_group("Resistências")
@export var atrito_rolamento: float = 0.5
@export var arrasto: float = 0.0006

@export_group("Direção")
@export var angulo_direcao: float = 30.0       ## ângulo máx. das rodas (graus) a baixa velocidade
@export var fator_direcao_alta: float = 0.3    ## fração do ângulo à velocidade máxima
@export var suavidade_direcao: float = 6.0     ## maior = rodas respondem mais depressa
@export var distancia_eixos: float = 60.0

@export_group("Aderência")
## Valores por segundo (independentes da framerate).
@export var aderencia_baixa: float = 12.0
@export var aderencia_alta: float = 3.0
@export var velocidade_derrapagem: float = 400.0

@export_group("Colisões")
@export var perda_impacto: float = 0.6   ## fração da velocidade perdida numa batida de frente (0-1)
@export var atrito_parede: float = 3.0   ## travagem contínua enquanto encostado (maior = trava mais)

@export_group("Velocímetro")
## Só afeta o que é mostrado, não a física.
@export var pixels_por_kmh: float = 3.0

## Emitido no primeiro frame de contacto com qualquer corpo.
signal colidiu(colisor: Node, velocidade_kmh: float)



# ------------------------------------------------------------------ Identificação
@export var nome: String = ""
@export var cor: Color = Color.WHITE
var controlador: Node   ## script que conduz o carro (filho deste nó, criado em instanciate)


# ------------------------------------------------------------------ Constantes e estado
const CENA := "res://cenas/carro.tscn"
const GRUPO := &"carros"
const CAMADA_PAREDES := 1
const CAMADA_CARROS := 2
const VELOCIDADE_PARADO := 5.0         ## px/s: abaixo disto e sem input, o carro pára de vez
const VELOCIDADE_MIN_TRAVAGEM := 10.0  ## px/s: abaixo disto o pedal para trás engata a marcha-atrás
const FATOR_MARCHA_ATRAS := 0.5        ## fração da potência do motor usada em marcha-atrás
var estatisticas: EstatisticasCorrida   ## batidas, tempo e voltas (filho deste nó)


# Comandos, ambos em [-1, 1]. Quem os escreve é o controlador (aplicar_comandos ou CarroAPI); sem controlador ficam a 0.
var input_acel: float = 0.0   ## +1 acelera, -1 trava/marcha-atrás
var input_dir: float = 0.0    ## +1 direita, -1 esquerda

var direcao_rodas: float = 0.0   ## ângulo atual das rodas (rad)

var _em_colisao: bool = false
var _acelerador: float = 0.0   ## acelerador suavizado


# ------------------------------------------------------------------ Sensores e estado lido pelo Python
# Estado dos sensores para a API (retorna um valor normalizado de 0.0 a 1.0)
# 1.0 = Sem obstáculo / Alcance máximo; 0.0 = Colisão imediata na origem do raio.
var estado_sensor_front: float:
	get: return _ler_sensor($Front_Sensor)
var estado_sensor_right: float:
	get: return _ler_sensor($Right_Sensor)
var estado_sensor_right_2: float:
	get: return _ler_sensor($Right_Sensor_2)
var estado_sensor_left: float:
	get: return _ler_sensor($Left_Sensor)
var estado_sensor_left_2: float:
	get: return _ler_sensor($Left_Sensor_2)
var estado_sensor_left_3: float:      ## raio a 90° (de lado), para ver a saída de um gancho
	get: return _ler_sensor($Left_Sensor_3)
var estado_sensor_right_3: float:
	get: return _ler_sensor($Right_Sensor_3)

## Velocidade de rotação do carro (rad/s, positivo = a virar para a direita), medida no último tick.
var velocidade_rotacao: float = 0.0
## Acelerador efetivo (suavizado), de -1 (trava/marcha-atrás) a +1. Só leitura.
var acelerador_efetivo: float:
	get: return _acelerador


## Velocidade total (qualquer direção) em km/h.
var velocidade_kmh: float:
	get:
		return velocity.length() / pixels_por_kmh

# Estado em tipos simples, para controladores externos (Python) lerem com get().
var estado_velocidade_kmh: float:   ## na direção da frente; negativo = marcha-atrás
	get:
		return velocity.dot(transform.x) / pixels_por_kmh
var estado_angulo_rodas: float:     ## graus; positivo = direita
	get:
		return rad_to_deg(direcao_rodas)
var estado_rumo: float:             ## graus, 0 a 360 (0 = +X)
	get:
		return fposmod(rotation_degrees, 360.0)


# Observações do modelo (ObservacaoRL.TAMANHO valores), calculadas uma vez por tick de física.
# O Python lê as 7 observações com get("estado_obs_N").
var _observacao_rl: ObservacaoRL
var _obs_cache := PackedFloat32Array()
var _obs_tick: int = -1
var episodio_id: int = 0


## Cria à primeira chamada o ObservacaoRL (precisa da Pista, irmã deste nó).
func _obs_helper() -> ObservacaoRL:
	if _observacao_rl == null:
		var pista := get_parent().get_node_or_null("Pista") as Pista
		if pista != null:
			_observacao_rl = ObservacaoRL.new(pista)
	return _observacao_rl


func _obs(i: int) -> float:
	var tick := Engine.get_physics_frames()
	if tick != _obs_tick:
		var helper := _obs_helper()
		if helper == null:
			return 0.0
		_obs_tick = tick
		_obs_cache = helper.calcular(self)
	return _obs_cache[i] if i < _obs_cache.size() else 0.0


## Obriga a recalcular as observações no próximo acesso (ex.: depois de um reset).
func invalidar_observacao() -> void:
	_obs_tick = -1


## estado_obs_0 ... estado_obs_6: o Python lê-os com get("estado_obs_N").
func _get(propriedade: StringName) -> Variant:
	if propriedade.begins_with("estado_obs_"):
		return _obs(int(propriedade.trim_prefix("estado_obs_")))
	return null


# Treino por reforço (usado por ponte_treino.py via py4godot). Tudo em tipos simples.
var _treino_rl: TreinoRL


func _treino() -> TreinoRL:
	if _treino_rl == null:
		var helper := _obs_helper()
		if helper != null:
			_treino_rl = TreinoRL.new(self, get_parent() as Corrida, helper)
	return _treino_rl

var rl_num_pontos: int = 12
var rl_raio_min: float = 300.0
var rl_raio_max: float = 600.0
var rl_num_ganchos: int = 0
var rl_fator_gancho: float = 0.35
var rl_pista_real: int = -1        ## índice em TreinoRL.PISTAS_REAIS; -1 = pista gerada
var rl_sentido: int = 1            ## pistas reais: 1 = sentido do desenho, -1 = ao contrário
var rl_partida: float = 0.0        ## pistas reais: ponto de partida, fração da volta (0 a 1)

var rl_reset: int = 0:                 ## escrever uma seed = nova pista + recomeçar o episódio
	set(seed_):
		var t := _treino()
		if t == null:
			return
		if rl_pista_real >= 0:
			t.reiniciar_pista_real(rl_pista_real, rl_sentido, rl_partida)
		else:
			t.reiniciar_com_nivel(seed_, rl_num_pontos, rl_raio_min, rl_raio_max,
					rl_num_ganchos, rl_fator_gancho)
var rl_avaliar: bool = false:          ## escrever true = fechar o passo (calcula recompensa/fim)
	set(_v):
		var t := _treino()
		if t != null:
			t.avaliar()
var rl_congelado: bool = false:        ## true = a física do carro pára (entre ações)
	set(v):
		rl_congelado = v
		set_physics_process(not v)
var rl_sair: bool = false:             ## escrever true = fecha o jogo
	set(_v):
		get_tree().quit()
var rl_recompensa: float:
	get: return _treino_rl.recompensa if _treino_rl != null else 0.0
var rl_terminado: bool:
	get: return _treino_rl.terminado if _treino_rl != null else false
var rl_batidas: int:
	get: return _treino_rl.batidas if _treino_rl != null else 0
var rl_progresso_fracao: float:
	get:
		return _treino_rl.progresso_fracao() if _treino_rl != null else 0.0
var rl_pos_x: float:                   ## posição do carro (px, coordenadas globais), para as trajetórias
	get: return global_position.x
var rl_pos_y: float:
	get: return global_position.y
var rl_limite_passos: int:             ## limite de segurança do episódio atual (cresce nas pistas longas)
	get: return _treino_rl.limite_total if _treino_rl != null else TreinoRL.LIMITE_PASSOS_TOTAL
var rl_tempo_simulado: float:
	get: return _treino_rl.passos * TreinoRL.FRAMES_POR_ACAO / 60.0 if _treino_rl != null else 0.0
var rl_motivo: int:                    ## ver TreinoRL.Motivo: 0 nenhum, 1 batida, 2 volta, 3 tempo, 4 parado
	get: return _treino_rl.motivo if _treino_rl != null else 0


func _physics_process(delta: float) -> void:
	var rot_antes := rotation
	velocity += _calcular_aceleracao(delta) * delta
	_calcular_direcao(delta)
	velocity = velocity.limit_length(velocidade_max)

	var vel_antes := velocity
	move_and_slide()
	velocidade_rotacao = angle_difference(rot_antes, rotation) / delta

	_detetar_colisoes(vel_antes, delta)


# ------------------------------------------------------------------ Criação

## Cria um carro completo (física, cor, controlador, estatísticas) e põe-no na
## cena atual, já no grupo "carros". Uso:
##   Carro.instanciate(Color.YELLOW, load("res://scripts/carro/controlador_teclado.gd"), "Amarelo")
##   Carro.instanciate(Color.RED, load("res://main.py"), "Python")
## `script_controlador` é o script que conduz o carro (um .gd ou um .py, filho do
## carro, que escreve input_acel/input_dir ou usa o CarroAPI). Sem script (null)
## o carro fica sem condutor. Sem nome, chama-se "Carro N".
static func instanciate(cor: Color = Color.WHITE, script_controlador: Script = null, nome: String = "") -> Carro:
	var arvore := Engine.get_main_loop() as SceneTree
	var posicao := arvore.get_nodes_in_group(GRUPO).size()   # 0 = o primeiro carro

	var carro := (load(CENA) as PackedScene).instantiate() as Carro
	carro.nome = nome if not nome.is_empty() else "Carro %d" % (posicao + 1)
	carro.cor = cor
	carro.modulate = cor
	carro.z_index = 1000 - posicao   # o primeiro carro fica por cima dos outros

	# Por omissão os carros só colidem com as paredes
	carro.collision_layer = CAMADA_CARROS
	carro.collision_mask = CAMADA_PAREDES

	if script_controlador == null:
		push_warning("Carro '%s' criado sem script de controlo: não vai andar." % carro.nome)
	else:
		carro.controlador = Node.new()
		carro.controlador.name = "Controlador"
		carro.controlador.set_script(script_controlador)
		carro.add_child(carro.controlador)

	carro.estatisticas = EstatisticasCorrida.new()
	carro.estatisticas.name = "Estatisticas"
	carro.add_child(carro.estatisticas)
	carro.estatisticas.configurar(carro)

	arvore.current_scene.add_child(carro)
	carro.add_to_group(GRUPO)
	return carro


# ------------------------------------------------------------------ API pública

## Atalho para controladores externos (RL, Python, ...). Valores em [-1, 1].
func aplicar_comandos(acelerar: float, virar: float) -> void:
	input_acel = clampf(acelerar, -1.0, 1.0)
	input_dir = clampf(virar, -1.0, 1.0)


## Liga ou desliga a física do carro e do seu controlador.
## Usado pela Corrida para congelar os carros no fim de uma corrida.
func ativar(ligado: bool) -> void:
	set_physics_process(ligado)
	if controlador != null:
		controlador.set_physics_process(ligado)


## Liga ou desliga a colisão com outros carros (as paredes colidem sempre).
func permitir_colisao_entre_carros(ativo: bool) -> void:
	collision_mask = CAMADA_PAREDES | (CAMADA_CARROS if ativo else 0)


## Coloca o carro parado numa posição/rotação global, sem herdar estado anterior.
func reiniciar(nova_posicao: Vector2, nova_rotacao: float) -> void:
	episodio_id += 1
	invalidar_observacao()
	global_position = nova_posicao
	global_rotation = nova_rotacao
	velocity = Vector2.ZERO
	velocidade_rotacao = 0.0
	_acelerador = 0.0
	direcao_rodas = 0.0
	input_acel = 0.0
	input_dir = 0.0
	_em_colisao = false
	if estatisticas != null:
		estatisticas.reiniciar()


# ------------------------------------------------------------------ Interno

## No primeiro frame de contacto emite `colidiu` e tira velocidade conforme o
## quão de frente foi a batida; enquanto encostado, vai travando continuamente.
func _detetar_colisoes(vel_antes: Vector2, delta: float) -> void:
	var n := get_slide_collision_count()
	if n > 0:
		var colisao := get_slide_collision(0)
		if not _em_colisao:
			var frontal := clampf(-vel_antes.normalized().dot(colisao.get_normal()), 0.0, 1.0)
			velocity *= 1.0 - perda_impacto * frontal
			colidiu.emit(colisao.get_collider(), vel_antes.length() / pixels_por_kmh)
		velocity *= exp(-atrito_parede * delta)
	_em_colisao = n > 0


## Calcula a aceleração: motor/travão/marcha-atrás menos as resistências.
func _calcular_aceleracao(delta: float) -> Vector2:
	var frente := transform.x
	var vel_frente := velocity.dot(frente)

	# Acelerador progressivo: sobe devagar, desce mais depressa
	var taxa := (1.0 / tempo_acelerador) if absf(input_acel) > absf(_acelerador) else (1.0 / tempo_largar)
	_acelerador = move_toward(_acelerador, input_acel, taxa * delta)

	var forca := 0.0
	if _acelerador > 0.0:
		# A força do motor cai à medida que se aproxima da velocidade máxima
		var restante := clampf(1.0 - vel_frente / velocidade_max, 0.0, 1.0)
		forca = _acelerador * potencia_motor * restante
	elif _acelerador < 0.0:
		if vel_frente > VELOCIDADE_MIN_TRAVAGEM:
			forca = _acelerador * potencia_travao  # travagem
		else:
			var restante_re := clampf(1.0 - (-vel_frente) / velocidade_max_re, 0.0, 1.0)
			forca = _acelerador * potencia_motor * FATOR_MARCHA_ATRAS * restante_re  # marcha-atrás

	# Sem input e quase parado: pára de vez
	if velocity.length() < VELOCIDADE_PARADO and absf(input_acel) < 0.01:
		velocity = Vector2.ZERO
		return Vector2.ZERO

	var aceleracao := frente * forca
	aceleracao += -velocity * atrito_rolamento
	aceleracao += -velocity * velocity.length() * arrasto
	return aceleracao


## Modelo de bicicleta: roda as rodas, calcula a nova direção do carro e faz a
## velocidade segui-la, com menos aderência quanto mais depressa se vai.
func _calcular_direcao(delta: float) -> void:
	var velocidade := velocity.length()
	if velocidade < 1.0:
		return

	# Menos ângulo nas rodas quando se vai depressa (mais estável)
	var f := clampf(velocidade / velocidade_max, 0.0, 1.0)
	var angulo_max := deg_to_rad(angulo_direcao) * lerpf(1.0, fator_direcao_alta, f)
	var alvo := input_dir * angulo_max
	direcao_rodas = lerpf(direcao_rodas, alvo, 1.0 - exp(-suavidade_direcao * delta))

	# Frente = +X, direita = ângulo positivo
	var nova_direcao := (transform.x * distancia_eixos
			+ (velocity.rotated(direcao_rodas) - velocity) * delta).normalized()

	# Aderência diminui gradualmente com a velocidade
	var grip := lerpf(aderencia_baixa, aderencia_alta,
			smoothstep(velocidade_derrapagem * 0.5, velocidade_derrapagem * 1.5, velocidade))
	var t := 1.0 - exp(-grip * delta)

	if nova_direcao.dot(velocity.normalized()) > 0.0:
		velocity = velocity.lerp(nova_direcao * minf(velocidade, velocidade_max), t)
	else:
		velocity = -nova_direcao * minf(velocidade, velocidade_max_re)  # marcha-atrás

	rotation = nova_direcao.angle()


## Lê um RayCast2D e devolve a distância normalizada (0.0 a 1.0).
func _ler_sensor(sensor: RayCast2D) -> float:
	sensor.force_raycast_update()   # sem isto a leitura pode ser do tick anterior (ex.: logo após um reset)
	if not sensor.is_colliding():
		return 1.0  # Sem obstáculo detetado
	
	var ponto := sensor.get_collision_point()
	var distancia := sensor.global_position.distance_to(ponto)
	return clampf(distancia / sensor.target_position.length(), 0.0, 1.0)
