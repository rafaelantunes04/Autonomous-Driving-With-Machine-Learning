import json, pathlib, queue, sys, tempfile, threading, unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import torch
from stable_baselines3 import PPO
from ml.modelos import guardar
from ml.config import NIVEIS_PISTA
from ml.avaliacao import avaliar, carregar_seeds, ficheiros_resultado
from ml.ambiente.ambiente_interno import AmbienteInterno
from ml.testes.ambiente_falso import Ambiente

torch.set_num_threads(1)


class Avaliacao(unittest.TestCase):
    def test_exporta_falhas_sem_inventar_tempo_conclusao(self):
        with tempfile.TemporaryDirectory() as folder:
            base = pathlib.Path(folder)
            guardar(PPO("MlpPolicy", Ambiente(), n_steps=8, batch_size=4, device="cpu"), "ppo_mlp", str(base / "ml/pesos/ppo_mlp"))
            saida = pathlib.Path(avaliar(Ambiente(), base, seeds=[1500000001, 1500000002], nomes=("ppo_mlp",)))
            resumo = json.loads((ficheiros_resultado(saida)["resumo"]).read_text())["ppo_mlp"]
            episodios = 2 * len(NIVEIS_PISTA)   # 2 pistas em cada nível
            self.assertEqual(resumo["global"]["episodios"], episodios)
            self.assertEqual(set(resumo["por_nivel"]), {"nivel_%d" % n for n in NIVEIS_PISTA})
            self.assertEqual(resumo["global"]["taxa_colisao"], 1)
            self.assertEqual(resumo["global"]["taxa_conclusao"], 0)
            self.assertIsNone(resumo["global"]["tempo_medio_concluidos_s"])
            self.assertEqual(len((ficheiros_resultado(saida)["episodios"]).read_text().splitlines()), episodios + 1)
            self.assertEqual(resumo["global"]["taxa_parado"], 0)
            # trajetorias.csv: uma linha por passo de cada episódio (o ambiente falso dá 4 passos)
            self.assertEqual(len((ficheiros_resultado(saida)["trajetorias"]).read_text().splitlines()), episodios * 4 + 1)

    def test_separacao_das_seeds(self):
        validacao = carregar_seeds(ROOT, "validacao")
        teste = carregar_seeds(ROOT, "teste")
        self.assertFalse(set(validacao) & set(teste))
        env = AmbienteInterno(queue.Queue(), queue.Queue(), threading.Event())
        with self.assertRaises(ValueError):
            env.reset(seed=validacao[0])


    def test_pistas_reais_dois_sentidos_cinco_partidas(self):
        from ml.config import PISTAS_REAIS, SENTIDOS_REAIS, PARTIDAS_REAIS
        with tempfile.TemporaryDirectory() as folder:
            base = pathlib.Path(folder)
            guardar(PPO("MlpPolicy", Ambiente(), n_steps=8, batch_size=4, device="cpu"), "ppo_mlp", str(base / "ml/pesos/ppo_mlp"))
            env = Ambiente()
            pedidos = []
            original = env.definir_pista
            env.definir_pista = lambda **p: (pedidos.append(p), original(**p))
            saida = pathlib.Path(avaliar(env, base, "reais", nomes=("ppo_mlp",)))
            n = len(PISTAS_REAIS) * len(SENTIDOS_REAIS) * len(PARTIDAS_REAIS)
            self.assertEqual(n, 30)
            self.assertEqual(len(pedidos), n)
            self.assertEqual({p["pista_real"] for p in pedidos}, set(range(len(PISTAS_REAIS))))
            self.assertEqual({p["sentido"] for p in pedidos}, {1, -1})
            resumo = json.loads((ficheiros_resultado(saida)["resumo"]).read_text())["ppo_mlp"]
            self.assertEqual(set(resumo["por_pista"]), set(PISTAS_REAIS))
            self.assertEqual(resumo["global"]["episodios"], n)
            self.assertNotIn("por_nivel", resumo)
            self.assertEqual(len((ficheiros_resultado(saida)["episodios"]).read_text().splitlines()), n + 1)
            meta = json.loads((ficheiros_resultado(saida)["configuracao"]).read_text())
            self.assertEqual((meta["estado"], meta["tentativas_por_modelo"]), ("concluido", n))
            # limite > 0: só os primeiros casos (teste rápido de integração)
            saida2 = pathlib.Path(avaliar(Ambiente(), base, "reais", nomes=("ppo_mlp",), limite=3))
            self.assertEqual(len((ficheiros_resultado(saida2)["episodios"]).read_text().splitlines()), 4)

    def test_modelo_antigo_e_ignorado_e_registado(self):
        import gymnasium as gym, numpy as np

        class Antigo(gym.Env):   # 7 observações, como antes
            observation_space = gym.spaces.Box(-1, 1, (7,), dtype=np.float32)
            action_space = gym.spaces.Box(-1, 1, (2,), dtype=np.float32)
        with tempfile.TemporaryDirectory() as folder:
            base = pathlib.Path(folder)
            # ppo_mlp antigo (7 observações) e ppo_mlp_fine_tuned novo
            guardar(PPO("MlpPolicy", Antigo(), n_steps=8, batch_size=4, device="cpu"), "ppo_mlp", str(base / "ml/pesos/ppo_mlp"))
            with self.assertRaises(ValueError):
                avaliar(Ambiente(), base, seeds=[1500000001], nomes=("ppo_mlp",))   # nada para avaliar
            guardar(PPO("MlpPolicy", Ambiente(), n_steps=8, batch_size=4, device="cpu"), "ppo_mlp",
                    str(base / "ml/pesos/ppo_mlp_fine_tuned"))
            saida = pathlib.Path(avaliar(Ambiente(), base, seeds=[1500000001], nomes=("ppo_mlp",)))
            meta = json.loads((ficheiros_resultado(saida)["configuracao"]).read_text())
            self.assertIn("ppo_mlp", meta["modelos_ignorados"])
            self.assertEqual(set(json.loads((ficheiros_resultado(saida)["resumo"]).read_text())), {"ppo_mlp_fine_tuned"})

    def test_parametros_das_pistas_reais_sao_validados(self):
        for errado in ({"pista_real": 3}, {"pista_real": -2}, {"sentido": 0}, {"partida": 1.0}):
            with self.assertRaises(ValueError):
                AmbienteInterno._validar_pista(errado)
        self.assertEqual(AmbienteInterno._validar_pista({"pista_real": 2, "sentido": -1, "partida": 0.6}),
                         {"pista_real": 2, "sentido": -1, "partida": 0.6})


    def test_nomes_dos_ficheiros_dizem_o_conjunto_e_a_data(self):
        import pathlib as pl
        f = ficheiros_resultado(pl.Path("resultados/teste/20261212-011119"))
        self.assertEqual(f["resumo"].name, "teste_20261212-011119_resumo.json")
        self.assertEqual(f["episodios"].name, "teste_20261212-011119_episodios.csv")


if __name__ == "__main__":
    unittest.main()
