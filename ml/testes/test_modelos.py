import pathlib, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import numpy as np
import torch
from stable_baselines3 import PPO, SAC
from sb3_contrib import RecurrentPPO
from ml.constantes import MODELOS, HIPERPARAMETROS
from ml.modelos import REGISTO, Politica, extensoes, guardar, algoritmo
from ml.treino.treinador import _preparar_ficheiro
from ml.testes.ambiente_falso import Ambiente

torch.set_num_threads(1)


class Modelos(unittest.TestCase):
    def test_registo_cobre_os_tres_modelos(self):
        self.assertEqual(set(REGISTO), set(MODELOS))
        self.assertEqual(set(HIPERPARAMETROS), set(MODELOS))
        self.assertEqual(extensoes("sac_mlp"), (".zip", ".replay.pkl"))
        self.assertEqual(extensoes("ppo_lstm"), (".zip",))
        self.assertIs(algoritmo("ppo_mlp"), PPO)
        self.assertIs(algoritmo("sac_mlp"), SAC)
        self.assertIs(algoritmo("ppo_lstm"), RecurrentPPO)
        with self.assertRaises(ValueError):
            extensoes("outro")

    def test_sac_zip_politica_e_retoma(self):
        model = SAC('MlpPolicy', Ambiente(), policy_kwargs={'net_arch': [64, 64]}, learning_starts=4,
                    buffer_size=100, batch_size=4, seed=9, device='cpu')
        model.learn(16)
        self.assertGreater(model._n_updates, 0)
        rng = np.random.default_rng(2)
        with tempfile.TemporaryDirectory() as folder:
            name = str(pathlib.Path(folder) / 'sac')
            guardar(model, 'sac_mlp', name)
            self.assertFalse(pathlib.Path(name + '.json').exists())
            self.assertTrue(pathlib.Path(name + '.replay.pkl').is_file())
            politica = Politica('sac_mlp', name + '.zip')
            for _ in range(50):
                obs = rng.uniform(model.observation_space.low, model.observation_space.high).astype(np.float32)
                np.testing.assert_allclose(politica.prever(obs), model.predict(obs, deterministic=True)[0], atol=1e-6)
            restored = _preparar_ficheiro(model, 'sac_mlp', name, True)
            self.assertEqual(restored.replay_buffer.size(), model.replay_buffer.size())
            restored.learn(4, reset_num_timesteps=False)
            self.assertEqual(restored.num_timesteps, 20)

    def test_retomar_sem_ficheiros_falha_com_mensagem_clara(self):
        model = PPO("MlpPolicy", Ambiente(), n_steps=8, batch_size=4, device="cpu")
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                _preparar_ficheiro(model, "ppo_mlp", str(pathlib.Path(folder) / "ppo_mlp"), True)

    def test_lstm_reset_memoria_e_checkpoint(self):
        model = RecurrentPPO("MlpLstmPolicy", Ambiente(), n_steps=8, batch_size=4, n_epochs=1,
            policy_kwargs=dict(lstm_hidden_size=16, net_arch=dict(pi=[16], vf=[16])), seed=42, device="cpu")
        model.learn(8)
        with tempfile.TemporaryDirectory() as folder:
            path = str(pathlib.Path(folder) / "ppo_lstm")
            guardar(model, "ppo_lstm", path)
            politica = Politica("ppo_lstm", path + ".zip")
            obs = np.ones(7, dtype=np.float32)
            inicial = politica.prever(obs)
            for _ in range(3):
                politica.prever(-obs)
            politica.reiniciar()
            np.testing.assert_allclose(politica.prever(obs), inicial, atol=1e-7)
            restored = RecurrentPPO.load(path, env=Ambiente(), device="cpu")
            restored.learn(8, reset_num_timesteps=False)
            self.assertEqual(restored.num_timesteps, 16)


if __name__ == "__main__":
    unittest.main()
