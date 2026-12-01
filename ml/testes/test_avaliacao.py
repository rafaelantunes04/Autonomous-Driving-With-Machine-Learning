import json, pathlib, queue, sys, tempfile, threading, unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import torch
from stable_baselines3 import PPO
from ml.modelos import guardar
from ml.avaliacao import avaliar, carregar_seeds
from ml.ambiente.ambiente_interno import AmbienteInterno
from ml.testes.ambiente_falso import Ambiente

torch.set_num_threads(1)


class Avaliacao(unittest.TestCase):
    def test_exporta_falhas_sem_inventar_tempo_conclusao(self):
        with tempfile.TemporaryDirectory() as folder:
            base = pathlib.Path(folder)
            guardar(PPO("MlpPolicy", Ambiente(), n_steps=8, batch_size=4, device="cpu"), "ppo_mlp", str(base / "ml/pesos/ppo_mlp"))
            saida = pathlib.Path(avaliar(Ambiente(), base, seeds=[1500000001, 1500000002], nomes=("ppo_mlp",)))
            resumo = json.loads((saida / "resumo.json").read_text())["ppo_mlp"]
            self.assertEqual(resumo["episodios"], 2)
            self.assertEqual(resumo["taxa_colisao"], 1)
            self.assertEqual(resumo["taxa_conclusao"], 0)
            self.assertIsNone(resumo["tempo_medio_concluidos_s"])
            self.assertEqual(len((saida / "episodios.csv").read_text().splitlines()), 3)

    def test_separacao_das_seeds(self):
        validacao = carregar_seeds(ROOT, "validacao")
        teste = carregar_seeds(ROOT, "teste")
        self.assertFalse(set(validacao) & set(teste))
        env = AmbienteInterno(queue.Queue(), queue.Queue(), threading.Event())
        with self.assertRaises(ValueError):
            env.reset(seed=validacao[0])


if __name__ == "__main__":
    unittest.main()
