import importlib, pathlib, sys, tempfile, types, unittest
from unittest.mock import patch
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from ml.config import FRAMES_POR_ACAO, MODELOS, NUM_OBSERVACOES, ficheiro_pesos
from ml.modelos import carregar_modelo
from ml.ambiente.carro_api import CarroAPI, CarroTreinoAPI
from ml.testes.ambiente_falso import NoFalso

torch.set_num_threads(1)

OBS = [.5, -.25, .1, .2, .3, .4, .5, .05, -.1, .7, .3, .35]   # ordem de scripts/rl/observacao_rl.gd
CARRO = dict({"estado_obs_%d" % i: v for i, v in enumerate(OBS)},
             input_acel=0.0, input_dir=0.0, episodio_id=1)

# modelo -> módulo/classe do controlador de corrida (ml/controladores/)
CONTROLADORES = {"ppo_mlp": "corrida_ppo", "sac_mlp": "corrida_sac", "ppo_lstm": "corrida_ppo_lstm"}


def _instalar_py4godot_falso():
    """Os controladores importam py4godot, que só existe dentro do Godot: usa-se um substituto mínimo."""
    if "py4godot.classes.Node" in sys.modules:
        return

    class Node:
        def __init__(self, pai=None):
            self._pai = pai

        def get_parent(self):
            return self._pai

    pacote = types.ModuleType("py4godot")
    classes = types.ModuleType("py4godot.classes")
    modulo_node = types.ModuleType("py4godot.classes.Node")
    modulo_node.Node = Node
    classes.gdclass = lambda cls: cls
    classes.Node = modulo_node
    pacote.classes = classes
    sys.modules.update({"py4godot": pacote, "py4godot.classes": classes, "py4godot.classes.Node": modulo_node})


def criar_controlador(nome_modelo, no):
    _instalar_py4godot_falso()
    modulo = importlib.import_module("ml.controladores." + CONTROLADORES[nome_modelo])
    controlador = getattr(modulo, CONTROLADORES[nome_modelo])(no)
    controlador._ready()
    return modulo, controlador


class Controladores(unittest.TestCase):
    def test_um_controlador_por_modelo(self):
        self.assertEqual(set(CONTROLADORES), set(MODELOS))

    def test_observacao_tem_a_ordem_do_godot(self):
        self.assertEqual(len(OBS), NUM_OBSERVACOES)
        self.assertEqual(CarroAPI(NoFalso(**CARRO)).observacao(), OBS)

    def test_resultado_do_treino_usa_a_mesma_observacao(self):
        no = NoFalso(**CARRO, rl_motivo=1, rl_recompensa=2.0, rl_batidas=1, rl_progresso_fracao=.3,
                     rl_tempo_simulado=1.5, rl_terminado=True, rl_pos_x=10.0, rl_pos_y=-20.0,
                     estado_velocidade_kmh=42.0, rl_limite_passos=4800)
        r = CarroTreinoAPI(no).resultado()
        self.assertEqual(r["obs"], CarroAPI(no).observacao())
        self.assertEqual((r["motivo"], r["batidas"], r["terminado"]), ("batida", 1, True))
        self.assertEqual((r["x"], r["y"], r["velocidade_kmh"]), (10.0, -20.0, 42.0))
        no.p["rl_motivo"] = 4
        self.assertEqual(CarroTreinoAPI(no).resultado()["motivo"], "parado")

    def test_modelo_antigo_e_recusado_com_mensagem_clara(self):
        from stable_baselines3 import PPO
        import gymnasium as gym
        from ml.modelos import Politica, guardar

        class Antigo(gym.Env):   # 7 observações, como antes
            observation_space = gym.spaces.Box(-1, 1, (7,), dtype=np.float32)
            action_space = gym.spaces.Box(-1, 1, (2,), dtype=np.float32)
        with tempfile.TemporaryDirectory() as pasta:
            guardar(PPO("MlpPolicy", Antigo(), n_steps=8, batch_size=4, device="cpu"), "ppo_mlp", pasta + "/ppo_mlp")
            with self.assertRaisesRegex(ValueError, "treinado de novo"):
                Politica("ppo_mlp", pasta + "/ppo_mlp.zip")

    def test_sem_modelo_nao_faz_nada(self):
        for nome, modulo_nome in CONTROLADORES.items():
            with self.subTest(modelo=nome), tempfile.TemporaryDirectory() as pasta:
                _instalar_py4godot_falso()
                modulo = importlib.import_module("ml.controladores." + modulo_nome)
                with patch.object(modulo, "ficheiro_pesos", lambda n, p=pasta: str(pathlib.Path(p) / (n + ".zip"))):
                    no = NoFalso(**CARRO)
                    _, ctl = criar_controlador(nome, no)
                    self.assertIsNone(ctl.modelo)
                    ctl._physics_process(1 / 60)
                    self.assertEqual(no.p["input_acel"], 0.0)

    def test_modelos_reais_conduzem_e_a_lstm_reinicia_a_memoria(self):
        """Usa os ZIP de ml/pesos/ (se existirem): ação válida, uma decisão a cada FRAMES_POR_ACAO ticks."""
        for nome in MODELOS:
            if not pathlib.Path(ficheiro_pesos(nome)).is_file():
                continue
            with self.subTest(modelo=nome):
                if carregar_modelo(nome, ficheiro_pesos(nome)).observation_space.shape != (NUM_OBSERVACOES,):
                    self.skipTest("ml/pesos/%s.zip é de antes das observações novas: treinar de novo" % nome)
                no = NoFalso(**CARRO)
                _, ctl = criar_controlador(nome, no)
                self.assertIsNotNone(ctl.modelo)
                ctl._physics_process(1 / 60)
                primeira = list(ctl.acao)
                self.assertTrue(all(-1 <= a <= 1 for a in primeira))
                np.testing.assert_allclose([no.p["input_acel"], no.p["input_dir"]], primeira, atol=1e-6)
                for _ in range(FRAMES_POR_ACAO - 1):
                    ctl._physics_process(1 / 60)
                    self.assertEqual(ctl.acao, primeira)   # mantém a ação entre decisões
                no.p["episodio_id"] = 2                   # novo episódio: memória limpa
                chamadas = []
                prever = ctl.modelo.modelo.predict

                def espiar(*args, **kwargs):
                    inicio = kwargs.get("episode_start")
                    chamadas.append((kwargs.get("state"), None if inicio is None else inicio.copy()))
                    return prever(*args, **kwargs)

                with patch.object(ctl.modelo.modelo, "predict", espiar):
                    ctl._physics_process(1 / 60)
                self.assertEqual(len(chamadas), 1)
                if nome == "ppo_lstm":
                    self.assertIsNone(chamadas[0][0])
                    self.assertTrue(chamadas[0][1].all())
                np.testing.assert_allclose(ctl.acao, primeira, atol=1e-6)


if __name__ == "__main__":
    unittest.main()