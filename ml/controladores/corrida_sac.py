"""Condução SAC determinística, com o modelo ZIP carregado pelo stable-baselines3."""
import os
import sys
from pathlib import Path
try:
    _RAIZ = str(Path(__file__).resolve().parents[2])
except NameError:
    _RAIZ = os.getcwd()
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)
from py4godot.classes import gdclass
from py4godot.classes.Node import Node
from ml.ambiente.carro_api import CarroAPI
from ml.constantes import FRAMES_POR_ACAO, OBSERVACOES, pasta_ml
from ml.modelos.modelos_io import carregar_modelo, validar_espacos
import numpy as np

@gdclass
class corrida_sac(Node):
    def _ready(self) -> None:
        self.carro = CarroAPI(self.get_parent())
        self.rede = None
        self.frames = 0
        self.episodio = -1
        self.acao = [0.0, 0.0]
        caminho = os.environ.get("SAC_FICHEIRO_PESOS", os.path.join(pasta_ml(), "pesos", "sac_mlp.zip"))
        if not os.path.isfile(caminho):
            print("[SAC] Falta sac_mlp.zip. Executa primeiro cenas/treino_sac.tscn.", flush=True)
            self.carro.parar()
            return
        modelo = carregar_modelo("sac_mlp", caminho)
        try:
            validar_espacos(modelo, OBSERVACOES)
        except ValueError:
            raise ValueError("Modelo SAC incompatível com as observações ou ações do carro")
        self.rede = modelo
        print("[SAC] Modelo carregado: " + caminho, flush=True)

    def _physics_process(self, delta: float) -> None:
        if self.rede is None:
            return
        episodio = int(self.get_parent().get("episodio_id"))
        if episodio != self.episodio:
            self.episodio = episodio
            self.frames = 0
        if self.frames % FRAMES_POR_ACAO == 0:
            s = self.carro.sensores
            observacao = [self.carro.velocidade, self.carro.angulo_rodas,
                          s["esquerda_2"], s["esquerda"], s["frente"], s["direita"], s["direita_2"]]
            acao, _ = self.rede.predict(np.asarray(observacao, dtype=np.float32), deterministic=True)
            self.acao = np.asarray(acao).reshape(2).tolist()
        self.frames += 1
        self.carro.comando(*self.acao)
