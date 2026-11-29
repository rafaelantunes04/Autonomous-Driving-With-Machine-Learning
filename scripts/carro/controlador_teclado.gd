extends Node
class_name ControladorTeclado

## Conduz o carro com o teclado. As ações são configuráveis, para dois
## jogadores poderem ter teclas diferentes (Project Settings -> Input Map).

@export var acao_acelerar: StringName = &"ui_up"
@export var acao_travar: StringName = &"ui_down"
@export var acao_esquerda: StringName = &"ui_left"
@export var acao_direita: StringName = &"ui_right"


func _physics_process(_delta: float) -> void:
	var carro := get_parent() as Carro
	carro.aplicar_comandos(
		Input.get_axis(acao_travar, acao_acelerar),
		Input.get_axis(acao_esquerda, acao_direita))
