import csv, os, pathlib, sys, tempfile, unittest
from unittest.mock import patch
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from stable_baselines3 import PPO, SAC
from ml.modelos import Politica
from ml.treino.treinador import treinar, ler_configuracao
from ml.treino.registos_csv import criar_callbacks_csv
from ml.testes.ambiente_falso import Ambiente

torch.set_num_threads(1)


def criar_ppo(env, nome, pasta, seed):
    return PPO("MlpPolicy", env, n_steps=8, batch_size=4, n_epochs=1, seed=seed, device="cpu")


def criar_sac(env, nome, pasta, seed):
    return SAC("MlpPolicy", env, policy_kwargs={"net_arch": [32, 32]}, learning_starts=4, buffer_size=100,
               batch_size=4, seed=seed, device="cpu")


class Treino(unittest.TestCase):
    def test_ler_configuracao_usa_as_variaveis_da_ponte(self):
        env = {"TREINO_MODELO": "sac_mlp", "TREINO_PASSOS": "123", "TREINO_CONTINUAR": "1",
               "TREINO_SEED": "7", "TREINO_GUARDAR_CADA_EPISODIOS": "5"}
        with patch.dict(os.environ, env):
            self.assertEqual(ler_configuracao(), dict(modelo="sac_mlp", passos=123, continuar=True, seed=7, guardar_cada=5))

    def test_ppo_grava_em_ml_pesos_e_retoma(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_ppo):
            pesos = pathlib.Path(folder) / "ml/pesos"
            config = dict(modelo="ppo_mlp", passos=8, continuar=False, seed=42, guardar_cada=1)
            destino = treinar(Ambiente(), config, folder)
            self.assertEqual(pathlib.Path(destino), pesos / "ppo_mlp")   # sem pastas por execução
            self.assertTrue((pesos / "ppo_mlp.zip").is_file())
            config["continuar"] = True
            treinar(Ambiente(), config, folder)
            model = PPO.load(str(pesos / "ppo_mlp.zip"), device="cpu")
            self.assertEqual(model.num_timesteps, 16)
            self.assertFalse((pesos / "ppo_mlp.json").exists())
            politica = Politica("ppo_mlp", pesos / "ppo_mlp.zip")
            for obs in np.random.default_rng(7).uniform(-1, 1, (30, 7)).astype(np.float32):
                np.testing.assert_allclose(politica.prever(obs), model.predict(obs, deterministic=True)[0], atol=1e-6)

    def test_recomecar_do_zero_guarda_copia_anterior(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_ppo):
            pesos = pathlib.Path(folder) / "ml/pesos"
            config = dict(modelo="ppo_mlp", passos=8, continuar=False, seed=42, guardar_cada=0)
            treinar(Ambiente(), config, folder)
            self.assertFalse((pesos / "ppo_mlp.anterior.zip").exists())
            treinar(Ambiente(), config, folder)
            self.assertTrue((pesos / "ppo_mlp.anterior.zip").is_file())
            self.assertEqual(PPO.load(str(pesos / "ppo_mlp.zip"), device="cpu").num_timesteps, 8)

    def test_sac_gestor_de_treino_e_retoma(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_sac):
            config = dict(modelo="sac_mlp", passos=16, continuar=False, guardar_cada=1, seed=9)
            treinar(Ambiente(), config, folder)
            name = str(pathlib.Path(folder) / "ml/pesos/sac_mlp")
            self.assertTrue(pathlib.Path(name + ".zip").is_file())
            self.assertTrue(pathlib.Path(name + ".replay.pkl").is_file())
            self.assertFalse(pathlib.Path(name + ".json").exists())
            config.update(passos=4, continuar=True)
            treinar(Ambiente(), config, folder)
            restored = SAC.load(name, device="cpu")
            self.assertEqual(restored.num_timesteps, 20)
            self.assertGreater(restored._n_updates, 0)

    def test_csvs_na_raiz_por_modelo(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_sac):
            config = dict(modelo="sac_mlp", passos=16, continuar=False, guardar_cada=0, seed=9)
            treinar(Ambiente(), config, folder)
            logs = pathlib.Path(folder) / "logs"
            self.assertEqual(sorted(p.name for p in logs.iterdir()), ["episodios_sac_mlp.csv", "treino_sac_mlp.csv"])
            with (logs / "episodios_sac_mlp.csv").open(encoding="utf-8", newline="") as f:
                linhas = list(csv.DictReader(f))
            self.assertGreater(len(linhas), 0)
            treinar(Ambiente(), config, folder)   # novo treino acrescenta linhas, não substitui
            with (logs / "episodios_sac_mlp.csv").open(encoding="utf-8", newline="") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 2 * len(linhas))
            with (logs / "treino_sac_mlp.csv").open(encoding="utf-8", newline="") as f:
                self.assertIn("tamanho_buffer", next(csv.DictReader(f)))

    def test_csv_regista_episodios_e_treino(self):
        from stable_baselines3.common.monitor import Monitor
        with tempfile.TemporaryDirectory() as folder:
            env = Monitor(Ambiente())
            modelo = criar_ppo(env, "ppo_mlp", folder, 42)
            modelo.learn(8, callback=criar_callbacks_csv("ppo_mlp", folder), log_interval=1)
            with (pathlib.Path(folder) / "episodios_ppo_mlp.csv").open(encoding="utf-8", newline="") as f:
                linhas = list(csv.DictReader(f))
            self.assertEqual([r["episodio"] for r in linhas], ["1", "2"])
            self.assertEqual(linhas[-1]["passos_totais"], "8")
            self.assertEqual(linhas[-1]["motivo"], "batida")
            self.assertEqual(linhas[-1]["batidas"], "1")
            self.assertEqual(linhas[-1]["taxa_batida"], "1.0")
            self.assertEqual(linhas[-1]["progresso_fracao"], "0.2")
            with (pathlib.Path(folder) / "treino_ppo_mlp.csv").open(encoding="utf-8", newline="") as f:
                treino = list(csv.DictReader(f))
            self.assertGreaterEqual(len(treino), 1)
            self.assertEqual(treino[-1]["passos_totais"], "8")
            self.assertIn("perda_politica", treino[-1])
            env.close()


if __name__ == "__main__":
    unittest.main()