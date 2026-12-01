import ast, importlib.util, pathlib, re, sys, unittest
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


class Projeto(unittest.TestCase):
    def test_estrutura_ml_e_referencias_godot(self):
        from ml.constantes import pasta_do_projeto, pasta_pesos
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


if __name__ == "__main__":
    unittest.main()