import pathlib, sys, tempfile, unittest
from unittest.mock import patch
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from ml.constantes import FRAMES_POR_ACAO, MODELOS, ficheiro_pesos
from ml.ambiente.carro_api import CarroAPI, CarroTreinoAPI
from ml.controladores.base_corrida import ControladorCorrida
from ml.testes.ambiente_falso import NoFalso

torch.set_num_threads(1)

CARRO = dict(estado_obs_0=.5, estado_obs_1=-.25, estado_sensor_left_2=.1, estado_sensor_left=.2,
             estado_sensor_front=.3, estado_sensor_right=.4, estado_sensor_right_2=.5,
             input_acel=0.0, input_dir=0.0, episodio_id=1)


class Controladores(unittest.TestCase):
    def test_observacao_tem_a_ordem_do_godot(self):
        self.assertEqual(CarroAPI(NoFalso(**CARRO)).observacao(), [.5, -.25, .1, .2, .3, .4, .5])

    def test_resultado_do_treino_usa_a_mesma_observacao(self):
        no = NoFalso(**CARRO, rl_motivo=1, rl_recompensa=2.0, rl_batidas=1, rl_progresso_fracao=.3,
                     rl_tempo_simulado=1.5, rl_terminado=True)
        r = CarroTreinoAPI(no).resultado()
        self.assertEqual(r["obs"], CarroAPI(no).observacao())
        self.assertEqual((r["motivo"], r["batidas"], r["terminado"]), ("batida", 1, True))

    def test_sem_modelo_nao_faz_nada(self):
        with tempfile.TemporaryDirectory() as pasta, patch("ml.controladores.base_corrida.ficheiro_pesos",
                                                         lambda nome: str(pathlib.Path(pasta) / (nome + ".zip"))):
            no = NoFalso(**CARRO)
            ControladorCorrida(no, "sac_mlp").passo()
            self.assertEqual(no.p["input_acel"], 0.0)

    def test_modelos_reais_conduzem_e_a_lstm_reinicia_a_memoria(self):
        """Usa os ZIP de ml/pesos/ (se existirem): ação válida, uma decisão a cada FRAMES_POR_ACAO ticks."""
        for nome in MODELOS:
            if not pathlib.Path(ficheiro_pesos(nome)).is_file():
                continue
            with self.subTest(modelo=nome):
                no = NoFalso(**CARRO)
                ctl = ControladorCorrida(no, nome)
                self.assertIsNotNone(ctl.politica)
                ctl.passo()
                primeira = list(ctl.acao)
                self.assertTrue(all(-1 <= a <= 1 for a in primeira))
                for _ in range(FRAMES_POR_ACAO - 1):
                    ctl.passo()
                    self.assertEqual(ctl.acao, primeira)   # mantém a ação entre decisões
                no.p["episodio_id"] = 2                   # novo episódio: volta à ação nula e à memória limpa
                ctl.passo()
                np.testing.assert_allclose(ctl.acao, primeira, atol=1e-6)


if __name__ == "__main__":
    unittest.main()
