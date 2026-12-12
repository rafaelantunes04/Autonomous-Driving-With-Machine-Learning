import ast, importlib.util, pathlib, re, sys, unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


class Projeto(unittest.TestCase):
    def test_estrutura_ml_e_referencias_godot(self):
        from ml.config import pasta_do_projeto, pasta_pesos
        self.assertEqual(pathlib.Path(pasta_do_projeto()), ROOT)
        self.assertEqual(pathlib.Path(pasta_pesos()), ROOT / "ml/pesos")
        self.assertTrue((ROOT / "ml/treino/treinador.py").is_file())
        for f in [*(ROOT / "cenas").glob("*.tscn"), ROOT / "scripts/corrida/corrida.gd"]:
            for caminho in re.findall(r'res://([^"\n]+\.(?:py|gd|tscn))', f.read_text()):
                self.assertTrue((ROOT / caminho).is_file(), caminho)

    def test_imports_internos_existem(self):
        """Apanha módulos apagados/renomeados (ex.: ml.execucoes) sem precisar de torch nem do Godot."""
        for ficheiro in (ROOT / "ml").rglob("*.py"):
            for no in ast.walk(ast.parse(ficheiro.read_text(encoding="utf-8"))):
                if isinstance(no, ast.ImportFrom) and no.level == 0 and no.module and no.module.split(".")[0] == "ml":
                    modulos = [no.module]
                elif isinstance(no, ast.Import):
                    modulos = [a.name for a in no.names if a.name.split(".")[0] == "ml"]
                else:
                    continue
                for modulo in modulos:
                    self.assertIsNotNone(importlib.util.find_spec(modulo), "%s importa %s" % (ficheiro.name, modulo))

    def test_scripts_do_godot_tem_a_classe_com_o_nome_do_ficheiro(self):
        for ficheiro in (ROOT / "ml/controladores").glob("*.py"):
            texto = ficheiro.read_text(encoding="utf-8")
            if "@gdclass" in texto:
                self.assertRegex(texto, r"@gdclass\s+class %s\(Node\)" % ficheiro.stem, ficheiro.name)

    def test_logs_na_raiz_ignorados_pelo_godot(self):
        self.assertTrue((ROOT / "logs/.gdignore").is_file())

    def test_constantes_iguais_ao_godot(self):
        from ml.config import FRAMES_POR_ACAO, LIMITE_PASSOS_SEM_PROGRESSO, LIMITE_PASSOS_TOTAL, MOTIVOS, NUM_OBSERVACOES
        gd = (ROOT / "scripts/rl/treino_rl.gd").read_text(encoding="utf-8")
        for nome, valor in (("FRAMES_POR_ACAO", FRAMES_POR_ACAO), ("LIMITE_PASSOS_SEM_PROGRESSO", LIMITE_PASSOS_SEM_PROGRESSO),
                            ("LIMITE_PASSOS_TOTAL", LIMITE_PASSOS_TOTAL)):
            self.assertEqual(int(re.search(r"const %s: int = (\d+)" % nome, gd).group(1)), valor)
        obs = (ROOT / "scripts/rl/observacao_rl.gd").read_text(encoding="utf-8")
        self.assertEqual(int(re.search(r"const TAMANHO: int = (\d+)", obs).group(1)), NUM_OBSERVACOES)
        nomes = [n.strip().lower() for n in re.search(r"enum Motivo \{([^}]*)\}", gd).group(1).split(",")]
        self.assertEqual(("",) + tuple(nomes[1:]), MOTIVOS)

    def test_niveis_com_ganchos_chegam_ao_godot(self):
        """Cada parâmetro dos níveis é validado no Python e existe no carro, no TreinoRL e na Pista."""
        from ml.config import NIVEIS_PISTA
        from ml.ambiente.ambiente_interno import AmbienteInterno, PARAMS_PISTA
        carro = (ROOT / "scripts/carro/carro.gd").read_text(encoding="utf-8")
        pista = (ROOT / "scripts/pista/pista.gd").read_text(encoding="utf-8")
        api = (ROOT / "ml/ambiente/carro_api.py").read_text(encoding="utf-8")
        for nome in PARAMS_PISTA:
            self.assertIn("var rl_%s" % nome, carro)
            self.assertIn('"rl_%s"' % nome, api)
            self.assertRegex(pista, r"var %s\b" % nome)
        anterior = None
        for nivel, params in sorted(NIVEIS_PISTA.items()):
            self.assertEqual(set(params), set(PARAMS_PISTA), nivel)
            self.assertEqual(AmbienteInterno._validar_pista(params)["num_ganchos"], params["num_ganchos"])
            if anterior is not None:   # a dificuldade nunca desce de um nível para o seguinte
                self.assertGreaterEqual(params["num_ganchos"], anterior["num_ganchos"])
                self.assertGreaterEqual(params["num_pontos"], anterior["num_pontos"])
            anterior = params
        self.assertEqual(NIVEIS_PISTA[1]["num_ganchos"], 0)   # nível 1 = pistas de sempre
        for errado in ({"num_ganchos": -1}, {"num_ganchos": 1, "fator_gancho": 0.0}, {"fator_gancho": 2}):
            with self.assertRaises(ValueError):
                AmbienteInterno._validar_pista(errado)

    def test_curriculo_desce_com_janela_vazia_e_sorteia_todos_os_niveis_abaixo(self):
        import queue, threading
        from ml.config import JANELA_CURRICULO, PROB_NIVEL_ATUAL
        from ml.ambiente.ambiente_interno import AmbienteInterno
        env = AmbienteInterno(queue.Queue(), queue.Queue(), threading.Event())
        env.reset = None   # não fala com o Godot neste teste
        env._np_random = None
        import numpy as np
        env._np_random = np.random.default_rng(0)
        # Sobe com >= 75%, desce com <= 20% e a janela recomeça vazia (não reaproveita a antiga).
        for _ in range(JANELA_CURRICULO):
            env.nivel_sorteado = env.nivel_atual
            env._atualizar_curriculo(True)
        self.assertEqual(env.nivel_atual, 2)
        for _ in range(JANELA_CURRICULO):
            env.nivel_sorteado = env.nivel_atual
            env._atualizar_curriculo(False)
        self.assertEqual(env.nivel_atual, 1)
        self.assertEqual(len(env.janela), 0)
        # No nível 4, os episódios fora do nível atual vão para os níveis 1, 2 e 3.
        env.nivel_atual = 4
        sorteios = [env._sortear_nivel() for _ in range(4000)]
        self.assertEqual(set(sorteios), {1, 2, 3, 4})
        self.assertAlmostEqual(sorteios.count(4) / len(sorteios), PROB_NIVEL_ATUAL, delta=0.03)

    def test_fontes_da_avaliacao_existem(self):
        from ml.avaliacao import FONTES
        for rel in FONTES:
            self.assertTrue((ROOT / rel).is_file(), rel)

    def test_cenas_explicitas(self):
        for nome, algoritmo in (("ppo", "ppo_mlp"), ("sac", "sac_mlp"), ("ppo_lstm", "ppo_lstm")):
            texto = (ROOT / "cenas" / ("treino_" + nome + ".tscn")).read_text()
            self.assertIn("modo_treino = true", texto)
            declarado = re.search(r'^modelo_treino = "([^"]+)"', texto, re.MULTILINE)
            script = (ROOT / 'scripts/corrida/corrida.gd').read_text()
            padrao = re.search(r'var modelo_treino: String = "([^"]+)"', script)
            self.assertEqual(declarado.group(1) if declarado else padrao.group(1), algoritmo)
        # A corrida de comparação cria sempre os quatro carros (ver Corrida._iniciar_corrida).
        script = (ROOT / "scripts/corrida/corrida.gd").read_text()
        for controlador in ("controlador_teclado.gd", "corrida_ppo.py", "corrida_sac.py", "corrida_ppo_lstm.py"):
            self.assertIn(controlador, script)


    def test_pistas_reais_iguais_no_python_e_no_godot(self):
        from ml.config import PISTAS_REAIS
        gd = (ROOT / "scripts/rl/treino_rl.gd").read_text(encoding="utf-8")
        lista = re.search(r"const PISTAS_REAIS: Array\[String\] = \[([^\]]*)\]", gd).group(1)
        self.assertEqual(re.findall(r'"([^"]+)"', lista), list(PISTAS_REAIS.values()))
        for cena in PISTAS_REAIS.values():
            self.assertTrue((ROOT / cena.replace("res://", "")).is_file(), cena)
        corrida = (ROOT / "scripts/corrida/corrida.gd").read_text(encoding="utf-8")
        self.assertIn('"reais"', corrida)


    def test_pistas_geradas_com_sentido_aleatorio(self):
        gd = (ROOT / "scripts/pista/pista.gd").read_text(encoding="utf-8")
        self.assertIn("@export var sentido_aleatorio: bool = true", gd)
        self.assertIn("static func sentido_inverso(seed_: int) -> bool", gd)
        self.assertIn("elif sentido_aleatorio and sentido_inverso(semente):", gd)


    def test_fator_gancho_zero_so_sem_ganchos(self):
        from ml.ambiente.ambiente_interno import AmbienteInterno
        self.assertEqual(AmbienteInterno._validar_pista({"num_ganchos": 0, "fator_gancho": 0})["fator_gancho"], 0.0)
        with self.assertRaises(ValueError):
            AmbienteInterno._validar_pista({"num_ganchos": 1, "fator_gancho": 0})


if __name__ == "__main__":
    unittest.main()