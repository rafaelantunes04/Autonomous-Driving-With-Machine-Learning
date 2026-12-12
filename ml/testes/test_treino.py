import csv, os, pathlib, sys, tempfile, unittest
from unittest.mock import patch
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
from ml.config import NUM_OBSERVACOES
import torch
from stable_baselines3 import PPO, SAC
from stable_baselines3.common.monitor import Monitor
from ml.modelos import Politica
from ml.treino.treinador import COPIAS_A_MANTER, treinar, _criar_modelo, _escolher_dispositivo
from ml.ambiente.ambiente_interno import TreinoInterrompido
from ml.config import HIPERPARAMETROS, MODELOS
from ml.treino.registos_csv import criar_callbacks_csv
from ml.testes.ambiente_falso import Ambiente

torch.set_num_threads(1)


def criar_ppo(env, nome, pasta, seed, dispositivo="auto"):
    return PPO("MlpPolicy", env, n_steps=8, batch_size=4, n_epochs=1, seed=seed, device="cpu")


def criar_sac(env, nome, pasta, seed, dispositivo="auto"):
    return SAC("MlpPolicy", env, policy_kwargs={"net_arch": [32, 32]}, learning_starts=4, buffer_size=100,
               batch_size=4, seed=seed, device="cpu")


class Treino(unittest.TestCase):
    def test_escolher_dispositivo(self):
        self.assertEqual(_escolher_dispositivo("ppo_mlp"), "cpu")
        self.assertEqual(_escolher_dispositivo("sac_mlp", "cpu"), "cpu")
        for disponivel, esperado in ((True, "cuda"), (False, "cpu")):
            with patch("torch.cuda.is_available", return_value=disponivel):
                self.assertEqual(_escolher_dispositivo("sac_mlp"), esperado)
        with self.assertRaises(ValueError):
            _escolher_dispositivo("ppo_mlp", "tpu")

    def test_criar_modelo_real(self):
        reduzidos = {n: dict(HIPERPARAMETROS[n], batch_size=4) for n in MODELOS}
        reduzidos["ppo_mlp"]["n_steps"] = reduzidos["ppo_lstm"]["n_steps"] = 8
        reduzidos["sac_mlp"].update(buffer_size=100, learning_starts=4)
        for nome in MODELOS:
            with self.subTest(modelo=nome), tempfile.TemporaryDirectory() as folder, \
                    patch.dict(HIPERPARAMETROS, reduzidos):
                modelo = _criar_modelo(Ambiente(), nome, folder, 3, "cpu")
                modelo.learn(8)
                self.assertEqual(modelo.device.type, "cpu")
                self.assertEqual(modelo.batch_size, 4)
                self.assertEqual(modelo.tensorboard_log, os.path.join(folder, "logs"))
                self.assertEqual(modelo.ep_info_buffer[0]["l"], 4)
                self.assertEqual(modelo.get_env().envs[0].info_keywords, ("seed", "is_success", "motivo"))
                modelo.get_env().close()

    def test_treino_do_zero_falhado_nao_toca_no_modelo(self):
        for erro, passo, parciais in ((TreinoInterrompido, 1, 0), (TreinoInterrompido, 3, 1), (RuntimeError, 3, 0)):
            class Falha(Ambiente):
                total = 0

                def step(self, action):
                    self.total += 1
                    if self.total >= passo:
                        raise erro()
                    return super().step(action)

            with self.subTest(erro=erro.__name__, passo=passo), tempfile.TemporaryDirectory() as folder, \
                    patch("ml.treino.treinador._criar_modelo", side_effect=criar_ppo):
                pesos = pathlib.Path(folder) / "ml/pesos"
                config = dict(modelo="ppo_mlp", passos=64, continuar=False, seed=42, guardar_cada=0)
                treinar(Ambiente(), config, folder)
                original = (pesos / "ppo_mlp.zip").read_bytes()
                for _ in range(2):
                    with self.assertRaises(erro):
                        treinar(Falha(), config, folder)
                self.assertEqual((pesos / "ppo_mlp.zip").read_bytes(), original)
                self.assertEqual(len(list(pesos.glob("*.parcial.*.zip"))), 2 * parciais)

    def test_copias_anteriores_sao_limitadas(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_ppo):
            pesos = pathlib.Path(folder) / "ml/pesos"
            config = dict(modelo="ppo_mlp", passos=8, continuar=False, seed=42, guardar_cada=1)
            for _ in range(COPIAS_A_MANTER + 3):
                treinar(Ambiente(), config, folder)
            self.assertEqual(len(list(pesos.glob("ppo_mlp.anterior.*.zip"))), COPIAS_A_MANTER)
            self.assertEqual(list(pesos.glob("*.parcial.*")), [])

    def test_csv_com_colunas_antigas_e_renomeado(self):
        with tempfile.TemporaryDirectory() as folder:
            antigo = pathlib.Path(folder) / "episodios_ppo_mlp.csv"
            antigo.write_text("execucao,episodio\n,1\n", encoding="utf-8")
            criar_callbacks_csv("ppo_mlp", folder)[0].fechar()
            self.assertTrue(antigo.read_text(encoding="utf-8").startswith("episodio,"))
            self.assertEqual(len(list(pathlib.Path(folder).glob("anteriores/episodios_ppo_mlp_*.csv"))), 1)

    def test_treino_novo_arquiva_os_csv_do_treino_anterior(self):
        with tempfile.TemporaryDirectory() as folder:
            criar_callbacks_csv("ppo_mlp", folder)[0].fechar()
            p = pathlib.Path(folder) / "episodios_ppo_mlp.csv"
            p.write_text(p.read_text(encoding="utf-8") + "linha de um treino anterior\n", encoding="utf-8")
            criar_callbacks_csv("ppo_mlp", folder)[0].fechar()   # retomar: continua o mesmo ficheiro
            self.assertIn("treino anterior", p.read_text(encoding="utf-8"))
            criar_callbacks_csv("ppo_mlp", folder, novo_treino=True)[0].fechar()
            self.assertNotIn("treino anterior", p.read_text(encoding="utf-8"))
            self.assertEqual(len(list(pathlib.Path(folder).glob("anteriores/episodios_ppo_mlp_*.csv"))), 1)

    def test_ppo_grava_em_ml_pesos_e_retoma(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_ppo):
            pesos = pathlib.Path(folder) / "ml/pesos"
            config = dict(modelo="ppo_mlp", passos=8, continuar=False, seed=42, guardar_cada=1)
            destino = treinar(Ambiente(), config, folder)
            self.assertEqual(pathlib.Path(destino), pesos / "ppo_mlp")
            self.assertTrue((pesos / "ppo_mlp.zip").is_file())
            config["continuar"] = True
            treinar(Ambiente(), config, folder)
            model = PPO.load(str(pesos / "ppo_mlp.zip"), device="cpu")
            self.assertEqual(model.num_timesteps, 16)
            politica = Politica("ppo_mlp", pesos / "ppo_mlp.zip")
            for obs in np.random.default_rng(7).uniform(-1, 1, (30, NUM_OBSERVACOES)).astype(np.float32):
                np.testing.assert_allclose(politica.prever(obs), model.predict(obs, deterministic=True)[0], atol=1e-6)

    def test_recomecar_do_zero_guarda_copia_anterior(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_ppo):
            pesos = pathlib.Path(folder) / "ml/pesos"
            config = dict(modelo="ppo_mlp", passos=8, continuar=False, seed=42, guardar_cada=0)
            treinar(Ambiente(), config, folder)
            self.assertEqual(list(pesos.glob("ppo_mlp.anterior.*.zip")), [])
            treinar(Ambiente(), config, folder)
            self.assertEqual(len(list(pesos.glob("ppo_mlp.anterior.*.zip"))), 1)
            self.assertEqual(PPO.load(str(pesos / "ppo_mlp.zip"), device="cpu").num_timesteps, 8)

    def test_sac_gestor_de_treino_e_retoma(self):
        with tempfile.TemporaryDirectory() as folder, patch("ml.treino.treinador._criar_modelo", side_effect=criar_sac):
            config = dict(modelo="sac_mlp", passos=16, continuar=False, guardar_cada=1, seed=9)
            treinar(Ambiente(), config, folder)
            name = str(pathlib.Path(folder) / "ml/pesos/sac_mlp")
            self.assertTrue(pathlib.Path(name + ".zip").is_file())
            self.assertTrue(pathlib.Path(name + ".replay.pkl").is_file())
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
            self.assertEqual(sorted(p.name for p in logs.iterdir()), ["episodios_sac_mlp.csv", "trajetorias_sac_mlp.csv", "treino_sac_mlp.csv"])
            with (logs / "episodios_sac_mlp.csv").open(encoding="utf-8", newline="") as f:
                linhas = list(csv.DictReader(f))
            self.assertGreater(len(linhas), 0)
            treinar(Ambiente(), config, folder)   # novo treino: o anterior vai para logs/anteriores/
            with (logs / "episodios_sac_mlp.csv").open(encoding="utf-8", newline="") as f:
                self.assertEqual(len(list(csv.DictReader(f))), len(linhas))
            self.assertEqual(sorted(p.name.split("_2")[0] for p in (logs / "anteriores").iterdir()),
                             ["episodios_sac_mlp", "trajetorias_sac_mlp", "treino_sac_mlp"])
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


    def test_trajetorias_e_colunas_novas_do_csv(self):
        import csv as _csv
        from ml.treino import registos_csv
        with tempfile.TemporaryDirectory() as folder, patch.object(registos_csv, "TRAJETORIA_CADA", 2):
            config = dict(modelo="ppo_mlp", passos=16, continuar=False, seed=1, guardar_cada=0)
            with patch("ml.treino.treinador._criar_modelo", side_effect=lambda env, n, p, s, d="cpu":
                       PPO("MlpPolicy", Monitor(env, info_keywords=("seed", "is_success", "motivo")),
                           n_steps=8, batch_size=4, n_epochs=1, seed=1, device="cpu")):
                treinar(Ambiente(), config, folder)
            with open(os.path.join(folder, "logs", "episodios_ppo_mlp.csv"), encoding="utf-8") as f:
                eps = list(_csv.DictReader(f))
            for coluna in ("tempo_real_episodio_s", "recompensa_por_passo", "taxa_parado"):
                self.assertIn(coluna, eps[0])
            self.assertAlmostEqual(float(eps[0]["recompensa_por_passo"]),
                                   float(eps[0]["recompensa"]) / int(eps[0]["duracao_passos"]), places=3)
            with open(os.path.join(folder, "logs", "trajetorias_ppo_mlp.csv"), encoding="utf-8") as f:
                traj = list(_csv.DictReader(f))
            self.assertTrue(traj)
            self.assertEqual({int(t["episodio"]) % 2 for t in traj}, {0})   # só os episódios pares
            ep2 = [t for t in traj if t["episodio"] == "2"]
            self.assertEqual(len(ep2), int(eps[1]["duracao_passos"]))         # um passo por linha


if __name__ == "__main__":
    unittest.main()