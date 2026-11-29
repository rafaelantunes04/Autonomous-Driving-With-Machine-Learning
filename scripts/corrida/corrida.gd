extends Node2D
class_name Corrida


@export_group("Regras")
@export var voltas_para_vencer: int = 5
@export var tempo_maximo: float = 270.0
@export var corridas_avaliacao: int = 10


@export_group("Carros e pista")
@export var colisao_entre_carros: bool = false
@export var partida_sobreposta: bool = true
@export var pista_aleatoria_por_corrida: bool = true


@export_group("Avaliação automática")
@export var modo_avaliacao: bool = false
## Zero usa todas as pistas; um valor positivo permite um teste rápido.
@export var avaliacao_limite_pistas: int = 0
@export_enum("validacao", "teste") var conjunto_avaliacao: String = "validacao"


@export_group("Treino")
@export var modo_treino: bool = false
@export_enum("ppo_mlp", "sac_mlp", "ppo_lstm")
var modelo_treino: String = "ppo_mlp"

@export var treino_passos: int = 100000
@export var treino_continuar: bool = false
@export var treino_seed: int = 42

## Guarda a cada N episódios. Zero guarda apenas no fim.
@export var treino_guardar_cada: int = 100

@export_enum("auto", "cpu", "cuda")
var treino_dispositivo: String = "auto"

## Velocidade da simulação: 1 = tempo real.
@export var velocidade_treino: float = 20.0


const ESPACO_LATERAL_GRELHA := 35.0
const ESPACO_FRONTAL_GRELHA := 45.0

var carros: Array[Carro] = []

var corrida_ativa: bool = false
var tempo_corrida: float = 0.0
var corrida_atual: int = 1
var pontuacoes: Array[int] = []

@onready var _pista: Pista = $Pista
@onready var _camera: CamaraPista = $Camera2D
@onready var _hud: HudCorrida = $HUD


# ------------------------------------------------------------------ Arranque

func _ready() -> void:
	get_viewport().size_changed.connect(_fit_camera)
	_pista.pista_alterada.connect(_ao_pista_alterada)
	_hud.continuar_clicado.connect(_iniciar_proxima_corrida)

	if modo_treino or modo_avaliacao:
		if modo_avaliacao and _pista.usa_path_manual():
			push_error("Avaliação automática requer pistas geradas pelas seeds reservadas.")
			get_tree().quit(1)
			return

		# Os episódios são geridos pelo TreinoRL: sem relógio nem fim automático da Corrida.
		set_physics_process(false)

		# Acelera a simulação mantendo o passo físico de 1/60 s.
		Engine.physics_ticks_per_second = int(60 * maxf(1.0, velocidade_treino))
		Engine.time_scale = Engine.physics_ticks_per_second / 60.0
		Engine.max_physics_steps_per_frame = 64
		Engine.max_fps = 0

		var nome := "Treino " + modelo_treino
		if modo_avaliacao:
			nome = "Avaliação " + conjunto_avaliacao

		# Um único carro, controlado pela ponte Python (treino_ppo.py serve os três algoritmos).
		Carro.instanciate(Color(0.20, 0.83, 0.49), load("res://ml/controladores/treino_ppo.py"), nome)
	else:
		# Cada linha cria um carro na pista. Para um carro não aparecer, comenta a sua linha.
		Carro.instanciate(Color.YELLOW, load("res://scripts/carro/controlador_teclado.gd"), "Manual")
		Carro.instanciate(Color(0.20, 0.83, 0.49), load("res://ml/controladores/corrida_ppo.py"), "PPO")
		Carro.instanciate(Color.CYAN, load("res://ml/controladores/corrida_sac.py"), "SAC")
		Carro.instanciate(Color.MAGENTA, load("res://ml/controladores/corrida_ppo_lstm.py"), "PPO-LSTM")

	# Liga os carros às regras, ao HUD e à câmara.
	carros.assign(get_tree().get_nodes_in_group(Carro.GRUPO))

	pontuacoes.resize(carros.size())
	pontuacoes.fill(0)

	for i in carros.size():
		carros[i].permitir_colisao_entre_carros(colisao_entre_carros)
		carros[i].estatisticas.volta_concluida.connect(_ao_concluir_volta.bind(i))

	_hud.configurar_corrida(carros, voltas_para_vencer, tempo_maximo, corridas_avaliacao)

	if not carros.is_empty():
		_camera.alvo = carros[0]

	_ao_pista_alterada()


# ------------------------------------------------------------------ Teclado e relógio

func _unhandled_input(event: InputEvent) -> void:
	if modo_treino or modo_avaliacao:
		return

	# R: gerar uma pista nova.
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_R:
		if _pista.usa_path_manual():
			print("A pista vem de um Path2D: a tecla R não gera pista nova.")
			return

		var nova_seed := randi() % 100000
		print("Seed: ", nova_seed)
		_pista.gerar(nova_seed)

	# Enter / Espaço: reiniciar na mesma pista.
	elif event.is_action_pressed("ui_accept"):
		reiniciar_corrida()


func _physics_process(delta: float) -> void:
	if not corrida_ativa:
		return

	tempo_corrida += delta

	if tempo_corrida >= tempo_maximo:
		print("Tempo limite atingido.")
		_finalizar_corrida()


# ------------------------------------------------------------------ API pública

## Reinicia os carros e as estatísticas da corrida atual.
func reiniciar_corrida() -> void:
	if carros.is_empty():
		return

	corrida_ativa = true
	tempo_corrida = 0.0

	var rotacao := _pista.global_rotation + _pista.rotacao_partida

	for i in carros.size():
		# Grelha de partida: lado a lado e uns atrás dos outros (se não partirem sobrepostos).
		var deslocamento := Vector2.ZERO
		if not partida_sobreposta:
			var lateral := (i - (carros.size() - 1) * 0.5) * ESPACO_LATERAL_GRELHA
			var frontal := -i * ESPACO_FRONTAL_GRELHA
			deslocamento = Vector2(frontal, lateral).rotated(_pista.rotacao_partida)

		var posicao := _pista.to_global(_pista.posicao_partida + deslocamento)
		carros[i].ativar(true)
		carros[i].reiniciar(posicao, rotacao)

	_hud.reiniciar_cronometro()
	_hud.ocultar_resultado()


## Uma seed explícita é respeitada; um valor negativo sorteia uma seed.
func gerar_pista(seed_: int = -1) -> void:
	if _pista.usa_path_manual():
		reiniciar_corrida()
		return

	if seed_ < 0:
		seed_ = randi() % 100000

	_pista.gerar(seed_, true)


# ------------------------------------------------------------------ Pista e câmara

## Atualiza as estatísticas e reinicia quando a pista muda.
func _ao_pista_alterada() -> void:
	for carro in carros:
		carro.estatisticas.definir_pista(_pista.linha_central, _pista)

	reiniciar_corrida()
	_fit_camera()


## Ajusta a câmara para mostrar toda a pista.
func _fit_camera() -> void:
	var linha := _pista.linha_central

	if linha.is_empty():
		return

	var rect := Rect2(linha[0], Vector2.ZERO)
	for ponto in linha:
		rect = rect.expand(ponto)
	rect = rect.grow(_pista.largura)

	var escala := get_viewport_rect().size / rect.size

	_camera.definir_vista_geral(
		_pista.to_global(rect.get_center()),
		Vector2.ONE * minf(escala.x, escala.y)
	)


# ------------------------------------------------------------------ Campeonato

func _ao_concluir_volta(numero: int, _duracao: float, indice_carro: int) -> void:
	if not corrida_ativa or numero < voltas_para_vencer:
		return

	print("Vencedor: %s" % carros[indice_carro].nome)
	_finalizar_corrida()


## Avança para a corrida seguinte ou fecha no fim do campeonato.
func _iniciar_proxima_corrida() -> void:
	if corrida_atual >= corridas_avaliacao:
		get_tree().quit()
		return

	corrida_atual += 1
	_hud.atualizar_numero_corrida(corrida_atual)

	gerar_pista(-1 if pista_aleatoria_por_corrida else _pista.semente)


func _finalizar_corrida() -> void:
	if not corrida_ativa:
		return

	corrida_ativa = false

	for carro in carros:
		carro.ativar(false)

	_hud.parar_cronometro()

	var ordem := _indices_ordenados(_vem_antes_na_corrida)

	# Carro com a melhor volta válida (melhor_volta < 0 = ainda sem volta).
	var melhor_carro := -1
	var melhor_tempo := INF
	for i in carros.size():
		var tempo := carros[i].estatisticas.melhor_volta
		if tempo >= 0.0 and tempo < melhor_tempo:
			melhor_tempo = tempo
			melhor_carro = i

	# Pontos: N para o primeiro, até 1 para o último, mais 1 pela melhor volta.
	var pontos_corrida: Array[int] = []
	pontos_corrida.resize(carros.size())
	for posicao in ordem.size():
		pontos_corrida[ordem[posicao]] = carros.size() - posicao
	if melhor_carro >= 0:
		pontos_corrida[melhor_carro] += 1

	for i in carros.size():
		pontuacoes[i] += pontos_corrida[i]

	var teste_final := corrida_atual >= corridas_avaliacao
	var titulo := "RESULTADO FINAL" if teste_final else "RESULTADO DA CORRIDA"
	var detalhe := "Teste concluído" if teste_final else "Corrida %d concluída" % corrida_atual
	var resumo := _resumo_da_corrida(ordem, pontos_corrida, melhor_carro, teste_final)

	_hud.mostrar_painel_resultado(titulo, detalhe, resumo, teste_final)


# ------------------------------------------------------------------ Pontos e classificação

## Texto apresentado no painel de resultados.
func _resumo_da_corrida(
	ordem: Array[int],
	pontos_corrida: Array[int],
	melhor_carro: int,
	teste_final: bool
) -> String:
	var resumo := "Tempo da corrida: %s\n" % EstatisticasCorrida.formatar_tempo(tempo_corrida)

	if melhor_carro >= 0:
		resumo += "Melhor volta: %s (+1 ponto)\n" % carros[melhor_carro].nome

	resumo += "CLASSIFICAÇÃO DA CORRIDA %d/%d\n" % [corrida_atual, corridas_avaliacao]

	for posicao in ordem.size():
		var indice := ordem[posicao]
		var stats := carros[indice].estatisticas

		resumo += "%d.º %s | +%d pontos | Total: %d | Melhor: %s | Batidas: %d\n" % [
			posicao + 1,
			carros[indice].nome,
			pontos_corrida[indice],
			pontuacoes[indice],
			EstatisticasCorrida.formatar_tempo(stats.melhor_volta),
			stats.batidas
		]

	if teste_final:
		resumo += "\nCLASSIFICAÇÃO FINAL DO TESTE\n"

		var ordem_pontos := _indices_ordenados(_vem_antes_nos_pontos)

		for posicao in ordem_pontos.size():
			var indice := ordem_pontos[posicao]

			resumo += "%d.º %s | %d pontos\n" % [
				posicao + 1,
				carros[indice].nome,
				pontuacoes[indice]
			]

	return resumo


## Ordena os índices dos carros com a função recebida.
func _indices_ordenados(vem_antes: Callable) -> Array[int]:
	var ordem: Array[int] = []
	ordem.assign(range(carros.size()))
	ordem.sort_custom(vem_antes)
	return ordem


## Mais voltas primeiro; em empate, melhor tempo de volta.
## Quem não tem volta válida (melhor_volta < 0) fica atrás de quem tem.
func _vem_antes_na_corrida(a: int, b: int) -> bool:
	var stats_a := carros[a].estatisticas
	var stats_b := carros[b].estatisticas

	if stats_a.voltas != stats_b.voltas:
		return stats_a.voltas > stats_b.voltas

	var tempo_a: float = stats_a.melhor_volta if stats_a.melhor_volta >= 0.0 else INF
	var tempo_b: float = stats_b.melhor_volta if stats_b.melhor_volta >= 0.0 else INF

	if tempo_a == tempo_b:
		return a < b

	return tempo_a < tempo_b


## Classificação do campeonato por pontos acumulados.
func _vem_antes_nos_pontos(a: int, b: int) -> bool:
	if pontuacoes[a] == pontuacoes[b]:
		return a < b

	return pontuacoes[a] > pontuacoes[b]
