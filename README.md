# Condução Autónoma com Machine Learning

Projeto Godot 2D com PPO, SAC e PPO-LSTM. Python corre dentro do engine através do py4godot. A física e a recompensa são comuns aos três modelos.

## Começar

Abre `project.godot`. No painel de ficheiros abre a cena pretendida e usa **F6**:

| Cena | Função |
|---|---|
| `cenas/track.tscn` | Corrida principal: manual, PPO, SAC e PPO-LSTM (F5) |
| `cenas/treino_ppo.tscn` | Treino PPO |
| `cenas/treino_sac.tscn` | Treino SAC |
| `cenas/treino_ppo_lstm.tscn` | Treino PPO-LSTM |
| `cenas/comparacao.tscn` | Demonstração com manual, PPO verde, SAC ciano e LSTM magenta |
| `cenas/avaliacao.tscn` | Avaliação sequencial dos três modelos em pistas reservadas |

**F5 executa track.tscn**, não a cena que tens aberta. Um script Python não é uma cena executável.

## Instalação

Ambiente local verificado: Godot 4.7.2, py4godot identificado localmente como 4.7-alpha-21 e Python embutido 3.14.4. Compatibilidade do addon e engine deve ser mantida. O instalador ainda permite `--url` para escolher o ZIP; o endereço `latest` não garante a mesma release no futuro.

Na raiz do projeto, em PowerShell (uma linha por comando):

```powershell
python -m pip install tqdm
```

Para a configuração NVIDIA CUDA 13.0 testada neste computador:

```powershell
python download_addon.py --torch-index cu130
```

Para CPU:

```powershell
python download_addon.py --torch-index cpu
```

Para instalar apenas as dependências no addon existente, preservando a distribuição torch compatível já instalada:

```powershell
& ".\addons\py4godot\cpython-3.14.4-windows64\python\python.exe" -s -m pip install -r requirements.txt
```

Verificação:

```powershell
& ".\addons\py4godot\cpython-3.14.4-windows64\python\python.exe" -s -m pip check
```

O requirements principal fixa as versões observadas e não força cu126. A distribuição CUDA 13.0 é a usada na RTX 5070 Ti local. CPU/CUDA e o controlador NVIDIA têm de ser adequados ao computador; não reinstalar a cada pull. O parâmetro `-s` evita misturar bibliotecas do utilizador com as do addon.

## Treinar e continuar

Seleciona o nó `Corrida` na cena de treino. Define passos, seed, dispositivo, velocidade e intervalo de gravação. `auto` usa CPU para PPO-MLP e CUDA, se disponível, para SAC/LSTM. CUDA detetada não substitui um teste de operação na GPU. Todas as cenas começam com 100000 passos, seed 42, velocidade 10 e gravação a cada 10 episódios. A velocidade mantém o passo físico de 1/60 s.

No primeiro treino deixa **Treino continuar desativado**. Para continuar, ativa-o: o número de passos é adicional. PPO pode ultrapassar ligeiramente o pedido para terminar o bloco de recolha. SAC começa as atualizações depois de 1000 passos. PPO/LSTM alternam recolha e atualizações, podendo haver pausas visíveis.

O treino grava diretamente em `ml/pesos/`, a pasta usada pelas cenas de condução:

- PPO e LSTM: `<modelo>.zip`. SAC: `sac_mlp.zip` e `sac_mlp.replay.pkl`.
- Um treino do zero, quando já existe um modelo, grava em `<modelo>.parcial.<data>`. O modelo só é substituído se o treino chegar ao fim, ficando antes uma cópia `<modelo>.anterior.<data>`.
- Se fechares o jogo a meio de um treino do zero, o modelo anterior não muda. Para aproveitar o parcial, copia-o para o nome do modelo (no SAC, o ZIP e o replay).
- Ao continuar um treino, as gravações substituem o próprio modelo. Num erro inesperado não há gravação final, mas mantêm-se as gravações periódicas já feitas.
- São mantidas as 5 cópias `.anterior` e as 5 `.parcial` mais recentes de cada modelo.

Registos em `logs/`: `episodios_<modelo>.csv` e `treino_<modelo>.csv` (cada execução acrescenta linhas), mais as curvas do TensorBoard quando está instalado.

Retomar qualquer modelo inicia um novo episódio; não reproduz exatamente a posição, o RNG e a sequência da execução interrompida. Carregar apenas checkpoints/replays de origem conhecida. Os dois ficheiros do SAC devem pertencer à mesma gravação; não há transação atómica entre eles.

## Avaliar para o relatório

Ver `docs/avaliacao.md`. A cena `avaliacao.tscn` abre por omissão o conjunto **validacao**. O conjunto **teste** deve ser reservado para depois de fixar configurações e modelos. Não há aprendizagem durante a avaliação. A demonstração `comparacao.tscn` mantém as regras de campeonato e para todos quando há um vencedor; não é a fonte de tempos independentes do relatório.

## Organização

- `scripts/carro`, `scripts/pista`, `scripts/corrida`, `scripts/ui`: simulação e visualização.
- `scripts/rl`: observações, recompensa e regras dos episódios.
- `ml/controladores/ponte_treino.py`: ponte comum Godot/Python para treino e avaliação.
- `ml/treino/`: gestão do treino e registos CSV.
- `ml/modelos.py`: gravação, carregamento e inferência dos modelos.
- `ml/pesos/`: modelos escolhidos para condução e retoma.
- `logs/`: CSVs e TensorBoard do treino.
- `ml/config.py`: configuração partilhada (modelos, hiperparâmetros, limites, seeds e pastas).
- `ml/ambiente/`: comunicação com o simulador.
- `ml/controladores/corrida_*.py`: controladores de demonstração.
- `ml/avaliacao.py`, `configuracoes/pistas.json`: avaliação e pistas reservadas.
- `docs/Projeto Redes.pdf`: proposta original.
- `ml/testes/`: testes de treino, retoma, memória e avaliação.

O código Python pertence ao pacote `ml`. Os controladores carregados pelo Godot preparam o caminho da raiz para importar esse pacote, mesmo quando o editor é aberto fora da pasta do projeto. `addons`, `.godot` e `__pycache__` não pertencem ao Git. `logs` e `resultados` também ficam fora do Git por omissão: preservar cópias externas e publicar explicitamente os artefactos selecionados. Os ZIP de `ml/pesos` podem ser versionados se forem modelos escolhidos; o replay é ignorado pelo tamanho. O código de uma branch não leva automaticamente todos os modelos locais para os colegas.

## Testes

Usar o Python embutido, sem depender de `.validation/deps`:

```powershell
& ".\addons\py4godot\cpython-3.14.4-windows64\python\python.exe" -s -B -m unittest discover -s ml/testes -v
```

Ainda é necessário avaliar várias seeds de treino (por exemplo 42, 43 e 44), guardar cada execução e reportar variabilidade. Os testes técnicos não demonstram que o agente conduz bem.

