# Condução Autónoma com Aprendizagem por Reforço

[![Godot](https://img.shields.io/badge/Godot-4.7.2-478cbf?logo=godotengine&logoColor=white)](https://godotengine.org)
[![Python](https://img.shields.io/badge/Python-3.14-3776ab?logo=python&logoColor=white)](https://www.python.org)
[![Stable-Baselines3](https://img.shields.io/badge/Stable--Baselines3-2.9.2-orange)](https://github.com/DLR-RM/stable-baselines3)
[![Testes](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/actions/workflows/testes.yml/badge.svg?branch=master)](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/actions/workflows/testes.yml)
[![Licença: MIT](https://img.shields.io/badge/Licen%C3%A7a-MIT-green.svg)](LICENSE)

Simulador de corridas 2D em **Godot 4.7** onde três agentes de aprendizagem por reforço aprendem a conduzir um carro com controlo contínuo de aceleração e direção: **PPO-MLP**, **SAC-MLP** e **PPO-LSTM** (Stable-Baselines3 e SB3-Contrib). O Python corre dentro do motor de jogo através do **py4godot**, e a física, as observações e a recompensa são iguais para os três modelos.

Projeto Prático da unidade curricular **Redes Neuronais e Aprendizagem Profunda** — Licenciatura em Inteligência Artificial e Ciência de Dados, Universidade da Beira Interior (2026/2027).

**Autores:** Rafael Antunes · Bruno Vicente · Lucas Galveias · Gabriel Souza

> Este branch tem a **versão A (2.0)**, a versão principal do projeto. Existe também uma **versão B (2.1)**, com 11 observações e ganchos mais suaves, no branch [`melhorias-treino`](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/tree/melhorias-treino). As duas são comparadas na secção [Versões](#versões).

![Corrida conjunta dos agentes no circuito do Mónaco (versão A, acelerada 2×)](docs/imagens/corrida.gif)

*Corrida conjunta no Mónaco com os modelos da versão A (vídeo acelerado 2×). Painel à esquerda: classificação em tempo real, voltas, batidas e velocidade de cada carro.*

---

## Índice

- [Funcionalidades](#funcionalidades)
- [Resultados](#resultados)
- [Versões](#versões)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Utilização](#utilização)
- [Treino](#treino)
- [Avaliação](#avaliação)
- [Arquitetura](#arquitetura)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Testes](#testes)
- [Limitações](#limitações)
- [Dados de terceiros](#dados-de-terceiros)
- [Licença](#licença)

---

## Funcionalidades

![Pistas geradas nos 4 níveis e os circuitos reais do Mónaco, Estoril e Silverstone](docs/imagens/pistas.png)

- **Pistas procedimentais reproduzíveis** a partir de uma seed, com ganchos (curvas muito fechadas) e 4 níveis de dificuldade graduais. Metade das pistas é percorrida no sentido inverso, para haver tantas curvas à esquerda como à direita.
- **Aprendizagem curricular**: janela de 50 episódios; sobe de nível com ≥ 75 % de voltas concluídas e desce com ≤ 20 %; 85 % das pistas do nível atual e 15 % de revisão dos níveis abaixo. Depois do nível 4 há uma fase de **ajuste fino** de 50 000 passos com os 4 níveis sorteados por igual.
- **12 observações normalizadas**: velocidade longitudinal e lateral, ângulo das rodas, rotação, acelerador e 7 sensores de distância (RayCast2D). **2 ações contínuas**: acelerador/travão e direção.
- **Regras de episódio**: termina na primeira colisão, ao completar uma volta, ao fim de 100 passos sem progresso (carro parado) ou no limite de segurança, que é proporcional ao comprimento da pista.
- **Circuitos reais** — Mónaco, Estoril e Silverstone —, usados apenas no teste final, nos dois sentidos e a partir de 5 pontos de partida.
- **Avaliação reproduzível**: seeds reservadas para validação e teste, cópia dos modelos avaliados, identificação por SHA-256 e resultados em CSV/JSON.
- **Visualização**: corrida conjunta dos agentes, sensores visíveis, classificação e tempos em tempo real, e TensorBoard.

## Resultados

Avaliação determinística dos modelos da versão A, todos treinados com as mesmas regras (até 300 000 passos de currículo, mais 50 000 de ajuste fino no SAC).

**Taxa de voltas concluídas**

| Modelo | Validação (40 pistas) | Teste (120 pistas) | Circuitos reais (30 tentativas) |
|---|---|---|---|
| SAC-MLP | 92,5 % | 95,0 % | 100 % |
| SAC-MLP (ajuste fino) | 90,0 % | 92,5 % | 100 % |
| PPO-LSTM | 30,0 % | 24,2 % | 53,3 % |
| PPO-MLP | 25,0 % | 23,3 % | 23,3 % |

**Circuitos reais — voltas concluídas (em 10, por circuito) e tempo médio simulado**

| Modelo | Mónaco | Estoril | Silverstone |
|---|---|---|---|
| SAC-MLP (ajuste fino) | 10 · 105,8 s | 10 · 78,0 s | 10 · 176,3 s |
| SAC-MLP | 10 · 121,8 s | 10 · 87,4 s | 10 · 205,5 s |
| PPO-LSTM | 0 | 6 · 67,6 s | 10 · 155,6 s |
| PPO-MLP | 0 | 0 | 7 · 159,9 s |

![Taxa de voltas concluídas por nível no conjunto de teste, versão A](docs/imagens/teste_por_nivel.png)

- **O SAC completa o currículo e generaliza** para os três circuitos reais, que nunca viu no treino.
- **Os dois PPO ficam pelo nível 2.** Falham nos ganchos e nas curvas em S, e no Mónaco não completam nenhuma volta.
- **O ajuste fino** não altera a taxa de conclusão do SAC de forma significativa, mas torna as voltas nos circuitos reais 11 a 14 % mais rápidas.

Cada configuração corresponde a **um único treino**, por isso diferenças de poucos pontos percentuais não são conclusivas. O protocolo completo está em [`docs/avaliacao.md`](docs/avaliacao.md), e os ficheiros com os resultados (episódios, resumos e configurações) estão em [`docs/resultados/`](docs/resultados).

## Versões

O projeto tem duas versões do treino, avaliadas com o mesmo protocolo:

| | Versão A (2.0) — este branch | Versão B (2.1) |
|---|---|---|
| Código e modelos | branch `master`, etiqueta [`v2.0.0`](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/tree/v2.0.0) | branch [`melhorias-treino`](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/tree/melhorias-treino), etiqueta [`v2.1.0`](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/tree/v2.1.0) |
| Observações | 12: velocidades longitudinal, lateral e de rotação, ângulo das rodas, acelerador e 7 sensores | 11: sem a velocidade de rotação; velocidade lateral normalizada por 10 % da velocidade máxima |
| Currículo | Ganchos fechados a partir do nível 2 | Ganchos mais suaves: um só gancho aberto no nível 2 |
| Curva mais fechada (mediana, níveis 1 a 4) | 106°, 130°, 140°, 144° | 106°, 121°, 130°, 142° |

**Porquê duas versões.** Na versão A, os agentes PPO ficavam presos entre os níveis 1 e 2, onde aparecem os primeiros ganchos. A versão B tentou resolver isto com um currículo mais gradual e com observações mais simples.

![Taxa de voltas concluídas das versões A e B na validação, no teste e nos circuitos reais](docs/imagens/comparacao_versoes.png)

Nos níveis 2 a 4 as pistas são diferentes nas duas versões (a versão B tem ganchos mais suaves), por isso a validação e o teste não são uma comparação direta. **Comparação direta:** os circuitos reais e o nível 1 são iguais nas duas versões:

| Modelo | Circuitos reais (A / B) | Nível 1, teste (A / B) |
|---|---|---|
| SAC-MLP (ajuste fino) | 100 % / 100 % (A 18–22 % mais rápida) | 100 % / 100 % |
| SAC-MLP | 100 % / 83,3 % | 100 % / 100 % |
| PPO-MLP | 23,3 % / 16,7 % | 73,3 % / 40,0 % |
| PPO-LSTM | 53,3 % / 0 % | 90,0 % / 20,0 % |

A versão A tem resultados iguais ou melhores com todos os modelos, e por isso é a versão principal. Na versão B, o currículo mais gradual ajudou durante o treino: a PPO-LSTM chegou ao nível 3, o que nenhum PPO da versão A conseguiu. Mas terminou o treino de volta ao nível 1. As observações e os níveis mudaram ao mesmo tempo, por isso as diferenças não podem ser atribuídas a uma só destas alterações.

## Requisitos

| Componente | Versão |
|---|---|
| Godot | 4.7.2 (stable) |
| py4godot | 4.7-alpha-21, com Python embutido 3.14.4 |
| Sistema | Windows 10/11 (o addon instalado é a versão windows64) |
| GPU (opcional) | NVIDIA com CUDA 13.0; também corre em CPU |

As bibliotecas Python estão fixadas em [`requirements.txt`](requirements.txt) e instalam-se no Python embutido do py4godot, não no Python do sistema.

## Instalação

Todos os comandos são para PowerShell, na raiz do projeto.

**1. Clonar o repositório**

```powershell
git clone https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning.git; cd Autonomous-Driving-With-Machine-Learning
```

**2. Instalar o py4godot e as dependências** (o instalador precisa de `tqdm` no Python do sistema)

```powershell
python -m pip install tqdm
```

Com GPU NVIDIA (CUDA 13.0):

```powershell
python download_addon.py --torch-index cu130
```

Só com CPU:

```powershell
python download_addon.py --torch-index cpu
```

O instalador descarrega o py4godot para `addons/` e instala o PyTorch e o `requirements.txt` no Python embutido. Também aceita `--url` para escolher outra versão do py4godot, `--sem-deps` para não instalar dependências e `--force` para reinstalar.

**3. (Opcional) Reinstalar só as dependências**, mantendo o PyTorch já instalado:

```powershell
& ".\addons\py4godot\cpython-3.14.4-windows64\python\python.exe" -s -m pip install -r requirements.txt
```

**4. Verificar**

```powershell
& ".\addons\py4godot\cpython-3.14.4-windows64\python\python.exe" -s -m pip check
```

O parâmetro `-s` evita que o Python embutido use bibliotecas instaladas no perfil do utilizador.

## Utilização

Abre `project.godot` no Godot 4.7.2, abre a cena pretendida e corre-a com **F6**. O **F5** corre sempre a cena principal (`track.tscn`).

| Cena | Função |
|---|---|
| `cenas/track.tscn` | Corrida principal, com condução manual e pelos modelos (cena do F5) |
| `cenas/comparacao.tscn` | Corrida conjunta dos agentes. O circuito escolhe-se no nó `Pista` (**Circuito**: Mónaco, Estoril ou Silverstone; **Circuito inverso** para o outro sentido) |
| `cenas/treino_ppo.tscn` | Treino do PPO-MLP |
| `cenas/treino_sac.tscn` | Treino do SAC-MLP |
| `cenas/treino_ppo_lstm.tscn` | Treino do PPO-LSTM |
| `cenas/avaliacao.tscn` | Avaliação quantitativa (validação, teste ou circuitos reais) |
| `cenas/pista_monaco.tscn`, `pista_estoril.tscn`, `pista_silverstone.tscn` | Circuitos reais |

Os modelos usados nas corridas são lidos de `ml/pesos/`.

## Treino

1. Abre a cena de treino do modelo e seleciona o nó `Corrida`.
2. No grupo **Treino** do Inspetor define:
   - os passos (300 000 por omissão nas cenas);
   - a seed (42);
   - o dispositivo (`auto`, `cpu` ou `cuda`);
   - a velocidade da simulação (20×);
   - o intervalo de gravação (a cada 10 episódios).
3. Deixa **Treino continuar** desligado para treinar de raiz. Ligado, retoma o modelo existente e os passos passam a ser adicionais.
4. Corre com **F6**. O treino para sozinho quando atinge os passos pedidos. Se o agente dominar o nível 4 antes disso, faz a seguir a fase de ajuste fino.

| Saída | Localização |
|---|---|
| Modelos | `ml/pesos/<modelo>.zip`. O SAC grava também `sac_mlp.replay.pkl`, e o ajuste fino grava `<modelo>_fine_tuned.zip` |
| Proteção do modelo anterior | Um treino de raiz grava primeiro em `<modelo>.parcial.<data>`. O modelo antigo só é substituído no fim, e fica uma cópia `<modelo>.anterior.<data>`. São mantidas as 5 cópias mais recentes de cada tipo |
| Registos | `logs/episodios_<modelo>.csv` (um episódio por linha), `logs/treino_<modelo>.csv` (métricas de otimização) e `logs/trajetorias_<modelo>.csv` (um episódio em cada 50, passo a passo) |
| Treinos anteriores | Um treino de raiz move os CSV do treino anterior para `logs/anteriores/<nome>_<AAAAMMDD-HHMM>.csv` |
| Curvas | TensorBoard em `logs/` |

Para ver as curvas de treino no TensorBoard:

```powershell
& ".\addons\py4godot\cpython-3.14.4-windows64\python\python.exe" -s -m tensorboard.main --logdir logs
```

O PPO e o PPO-LSTM alternam entre recolher experiência e atualizar a rede. Durante as atualizações a simulação fica parada alguns segundos, o que é normal, sobretudo na LSTM.

## Avaliação

Abre `cenas/avaliacao.tscn` e, no nó `Corrida`, escolhe o **Conjunto avaliacao**:

| Conjunto | Pistas | Tentativas por modelo |
|---|---|---|
| `validacao` | 10 seeds reservadas × 4 níveis | 40 |
| `teste` | 30 seeds reservadas × 4 níveis (usar só depois de fixar os modelos) | 120 |
| `reais` | Mónaco, Estoril e Silverstone × 2 sentidos × 5 partidas | 30 |

Com `Avaliacao limite pistas = 0` são usadas todas as pistas. Um valor positivo serve só para testes rápidos.

A avaliação é determinística e não altera os modelos. A memória da LSTM é reiniciada no início de cada tentativa. Os modelos incompatíveis com as observações atuais são ignorados e ficam registados.

Cada execução cria `resultados/<conjunto>/<data-hora>/` com:

| Ficheiro | Conteúdo |
|---|---|
| `<conjunto>_<data-hora>_configuracao.json` | Seeds, regras, estado, SHA-256 dos modelos e do código |
| `<conjunto>_<data-hora>_episodios.csv` | Um episódio por linha: resultado, motivo, progresso, recompensa e tempos |
| `<conjunto>_<data-hora>_trajetorias.csv` | Posição, comandos e velocidade em cada passo |
| `<conjunto>_<data-hora>_resumo.json` | Taxas e médias por modelo: global, por nível ou por circuito |
| `modelos/` | Cópia dos modelos avaliados |

## Arquitetura

O simulador e os modelos correm no mesmo processo. O Godot trata da física, das pistas, das observações e da recompensa, em GDScript. O Python corre dentro do Godot através do **py4godot**: cada carro controlado por um modelo tem um nó Python, que comunica com o carro através da `carro_api.py`.

```mermaid
flowchart TB
    subgraph GD["Godot 4.7 — GDScript"]
        corrida["<b>corrida.gd</b><br/>corrida, treino e avaliação"]
        pista["<b>pista.gd · gerador_pista.gd</b><br/>pistas geradas e circuitos reais"]
        carro["<b>carro.gd</b><br/>física e 7 sensores RayCast2D"]
        rl["<b>observacao_rl.gd · treino_rl.gd</b><br/>12 observações, recompensa e fim do episódio"]
        hud["<b>hud.gd</b><br/>classificação em tempo real"]
    end

    subgraph PY["Nós Python dentro do Godot — py4godot"]
        ponte["<b>ponte_treino.py</b><br/>treino e avaliação"]
        ctrl["<b>corrida_*.py</b><br/>um controlador por carro"]
    end

    subgraph TH["Thread Python"]
        env["<b>ambiente_interno.py</b><br/>ambiente Gymnasium e currículo"]
        treino["<b>treinador.py</b><br/>treino e ajuste fino"]
        aval["<b>avaliacao.py</b><br/>validação, teste e circuitos reais"]
    end

    sb3["<b>Stable-Baselines3 · SB3-Contrib</b><br/>PPO, SAC e RecurrentPPO"]
    pesos[("ml/pesos/")]
    saidas[("logs/ · resultados/")]

    corrida --> pista
    corrida -->|cria os carros| carro
    corrida --> hud
    carro --> rl
    carro <-->|"carro_api.py: estado e comandos"| ponte
    carro <-->|carro_api.py| ctrl
    ponte <-->|filas de mensagens| env
    env --> treino
    env --> aval
    treino --> sb3
    treino --> pesos
    treino --> saidas
    pesos --> aval
    aval --> saidas
    pesos -->|modelos.py| ctrl
```

- **Treino:** a `corrida.gd` cria um carro com o nó `ponte_treino.py`. A ponte corre o Stable-Baselines3 numa thread à parte. Em cada passo, recebe a ação por uma fila, deixa o carro andar 4 ticks de física e devolve a observação, a recompensa e o fim do episódio, calculados no GDScript. O currículo (subir e descer de nível) está no `ambiente_interno.py`.
- **Avaliação:** usa a mesma ponte, mas corre o `avaliacao.py` em vez do `treinador.py`, sem alterar os modelos.
- **Corrida conjunta:** cada carro tem um controlador `corrida_*.py`, que carrega os pesos de `ml/pesos/` através do `modelos.py` e decide a ação a cada 4 ticks.
- **Configuração partilhada:** níveis, hiperparâmetros, limites e seeds estão em `ml/config.py`. Os valores que também existem no GDScript são verificados pelos testes.

## Estrutura do projeto

```
├── cenas/            Cenas Godot: corrida, treino, avaliação, carro e circuitos reais
├── scripts/
│   ├── carro/        Física do carro, sensores e ponte com o treino
│   ├── pista/        Gerador procedimental, geometria e pistas desenhadas
│   ├── corrida/      Gestão da corrida, do treino e da avaliação
│   ├── rl/           Observações, recompensa e regras dos episódios
│   └── ui/           HUD e classificação
├── ml/
│   ├── ambiente/     Ambiente Gymnasium e comunicação com o simulador
│   ├── controladores/ Ponte Godot/Python (treino e avaliação) e controladores das corridas
│   ├── treino/       Treino com currículo, ajuste fino e registos CSV
│   ├── testes/       Testes unitários e de integração
│   ├── pesos/        Modelos treinados
│   ├── avaliacao.py  Protocolo de avaliação
│   ├── modelos.py    Gravação, carregamento e inferência
│   └── config.py     Configuração partilhada: níveis, hiperparâmetros, limites e seeds
├── configuracoes/    Seeds reservadas para validação e teste
├── docs/             Protocolo de avaliação, resultados das duas versões, imagens do README e proposta do projeto
├── logs/             Registos de treino (fora do Git)
└── resultados/       Resultados das avaliações (fora do Git)
```

`addons/`, `.godot/`, `logs/`, `resultados/`, as replays do SAC e as cópias `.anterior` e `.parcial` dos modelos não são versionadas.

## Testes

```powershell
& ".\addons\py4godot\cpython-3.14.4-windows64\python\python.exe" -s -B -m unittest discover -s ml/testes -v
```

Os testes verificam o treino, a retoma, os registos, a avaliação e a coerência entre as constantes do Python e do GDScript, usando um ambiente falso. Correm também automaticamente no GitHub (GitHub Actions) a cada push e pull request, em Linux com Python 3.14 e PyTorch em CPU; o resultado aparece no selo **Testes** no topo deste README. Não provam que um agente conduz bem: isso é medido na avaliação.

## Limitações

- Cada modelo foi treinado uma única vez (seed 42). A variabilidade entre treinos não está medida.
- O SAC completou o currículo em cerca de 128 000 passos; os PPO usaram os 300 000 sem o completar. A comparação é feita com o mesmo limite de passos, não com a mesma quantidade de experiência útil.
- As tentativas nos circuitos reais vêm de apenas três circuitos e não são independentes entre si.
- A física é 2D e simplificada, e não há outros carros durante o treino.

## Dados de terceiros

- **Silverstone**: linha central do [TUMFTM racetrack-database](https://github.com/TUMFTM/racetrack-database) (Technical University of Munich, licença LGPL-3.0, derivada de dados do OpenStreetMap), convertida para a escala do simulador.
- **Bibliotecas**: [Godot Engine](https://godotengine.org), [py4godot](https://github.com/niklas2902/py4godot), [Stable-Baselines3](https://github.com/DLR-RM/stable-baselines3), [SB3-Contrib](https://github.com/Stable-Baselines-Team/stable-baselines3-contrib), [Gymnasium](https://gymnasium.farama.org) e [PyTorch](https://pytorch.org).

## Licença

Código distribuído sob a licença [MIT](LICENSE). O histórico de versões está em [`CHANGELOG.md`](CHANGELOG.md).
