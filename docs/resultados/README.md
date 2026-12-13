# Resultados das avaliações

Resultados das duas versões do projeto, obtidos com o protocolo de [`docs/avaliacao.md`](../avaliacao.md): avaliação determinística, sem aprendizagem, com as seeds reservadas de `configuracoes/pistas.json`. São estes os números das tabelas do relatório.

| Pasta | Versão | Onde está o código e os modelos | Avaliações |
|---|---|---|---|
| [`versao_A_2.0/`](versao_A_2.0) | **A (2.0)**: 12 observações e ganchos fechados a partir do nível 2 | branch `master`, etiqueta [`v2.0.0`](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/tree/v2.0.0) | 12/12/2026, 00:13–01:21 |
| [`versao_B_2.1/`](versao_B_2.1) | **B (2.1)**: 11 observações (sem a velocidade de rotação) e ganchos mais suaves | branch [`melhorias-treino`](https://github.com/rafaelantunes04/Autonomous-Driving-With-Machine-Learning/tree/melhorias-treino), etiqueta `v2.1.0` | 13/12/2026, 00:55–01:23 |

**Os resultados da versão B foram obtidos com o código e os modelos do branch `melhorias-treino`, não com os do `master`.** Para os reproduzir é preciso usar esse branch: os modelos da B esperam 11 observações, e os do `master` dão 12.

## Ficheiros

Cada pasta tem três avaliações: `validacao` (40 pistas por modelo), `teste` (120 pistas por modelo) e `reais` (Mónaco, Estoril e Silverstone, nos 2 sentidos e com 5 partidas, ou seja, 30 tentativas por modelo). Cada avaliação tem três ficheiros:

| Ficheiro | Conteúdo |
|---|---|
| `<conjunto>_<data-hora>_episodios.csv` | Um episódio por linha: modelo, nível/seed ou circuito/sentido/partida, resultado, motivo, progresso, recompensa e tempos |
| `<conjunto>_<data-hora>_resumo.json` | Taxas de conclusão, colisão e paragem, progresso e tempos, por modelo: global e por nível ou por circuito |
| `<conjunto>_<data-hora>_configuracao.json` | Seeds, níveis, regras, estado da avaliação e SHA-256 dos modelos e do código usados |

As trajetórias (posição, comandos e velocidade em cada passo) não estão no repositório por ocuparem 2 a 14 MB por avaliação.

## Identificação dos modelos (SHA-256, primeiros 12 caracteres)

| Modelo | Versão A | Versão B |
|---|---|---|
| `sac_mlp` | `452ed56f3737` | `61bcd8473ac5` |
| `sac_mlp_fine_tuned` | `f7145cf95ff8` | `31c38dac85d7` |
| `ppo_mlp` | `fad358f8688b` | `ba2a3ec9dc4b` |
| `ppo_lstm` | `d7adf2425454` | `146a8d1f1946` |

Na versão A, o `ppo_mlp_fine_tuned.zip` que existia era de uma versão anterior (7 observações) e foi ignorado pela avaliação (`modelos_ignorados` no ficheiro de configuração).

## Correspondência com o código

O ficheiro de configuração de cada avaliação guarda o SHA-256 dos ficheiros de código usados. Comparação com o código de cada versão:

- **Versão B:** as três avaliações correspondem exatamente ao código do branch `melhorias-treino`. Na validação, o `scripts/pista/pista.gd` ainda não tinha a linha em branco que o Godot acrescentou ao fim do ficheiro antes do teste; o conteúdo é o mesmo.
- **Versão A:** a física, as observações, a recompensa, o currículo e as pistas correspondem à etiqueta `v2.0.0`. Diferem só `ml/avaliacao.py` e `ml/treino/treinador.py`, alterados depois das avaliações apenas nos nomes dos ficheiros de resultados e no arquivo dos registos de treino. O `pista.gd` da validação difere só nas quebras de linha. Os ficheiros foram renomeados para o formato `<conjunto>_<data-hora>_<tipo>` depois de gerados.

## Comparação direta entre as versões

As pistas dos níveis 2 a 4 são diferentes nas duas versões, porque os níveis mudaram. Por isso, a comparação direta faz-se:
- nos **circuitos reais**, iguais nas duas versões (ficheiros `reais_*`);
- no **nível 1**, que não tem ganchos e gera as mesmas pistas nas duas versões (linhas com `nivel = 1` nos ficheiros `validacao_*` e `teste_*`).

Cada modelo foi treinado uma única vez por versão (seed 42).
