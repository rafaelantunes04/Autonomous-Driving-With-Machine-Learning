import importlib, pathlib, sys, tempfile, types, unittest
from unittest.mock import patch
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from ml.config import FRAMES_POR_ACAO, MODELOS, ficheiro_pesos
from ml.ambiente.carro_api import CarroAPI, CarroTreinoAPI
from ml.testes.ambiente_falso import NoFalso

torch.set_num_threads(1)

CARRO = dict(estado_obs_0=.5, estado_obs_1=-.25, estado_obs_2=.1, estado_obs_3=.2,
             estado_obs_4=.3, estado_obs_5=.4, estado_obs_6=.5,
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
        self.assertEqual(CarroAPI(NoFalso(**CARRO)).observacao(), [.5, -.25, .1, .2, .3, .4, .5])

    def test_resultado_do_treino_usa_a_mesma_observacao(self):
        no = NoFalso(**CARRO, rl_motivo=1, rl_recompensa=2.0, rl_batidas=1, rl_progresso_fracao=.3,
                     rl_tempo_simulado=1.5, rl_terminado=True)
        r = CarroTreinoAPI(no).resultado()
        self.assertEqual(r["obs"], CarroAPI(no).observacao())
        self.assertEqual((r["motivo"], r["batidas"], r["terminado"]), ("batida", 1, True))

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