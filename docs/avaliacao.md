# Protocolo de avaliação

Executa `cenas/avaliacao.tscn` com F6. A cena usa a mesma ponte de ações do treino, um carro e um modelo de cada vez. As pistas são recriadas com a mesma seed para PPO, SAC e PPO-LSTM. A política é determinística; a memória da LSTM é reiniciada em cada pista. São lidos os ZIP dos três modelos da pasta `ml/pesos/`. A avaliação copia os modelos para a pasta de resultados antes de os usar, evitando que um treino concorrente altere uma política durante a medição.

## Conjuntos

Metade das pistas geradas é percorrida no sentido inverso (escolhido pela seed: `Pista.sentido_inverso`, reproduzível; 10 das 20 primeiras seeds de validação). Sem isto o gerador dava 80-90 % de curvas à esquerda; agora a divisão é ~50/50, mais perto das pistas reais (28-37 % à direita num sentido). Avaliações feitas antes desta alteração não são comparáveis com as novas.

`configuracoes/pistas.json` define 10 pistas de validação e 30 de teste com seeds distintas, acima de 2**30. O treino automático escolhe seeds abaixo de 2**30 e rejeita uma seed inicial reservada. As pistas de validação podem ser usadas para afinar; não usar as de teste até fixar as escolhas. A separação numérica não prova que duas seeds gerem geometrias muito diferentes. Um histórico antigo sem registos completos não permite excluir toda a exposição anterior. Não usar Path2D manual nesta cena.

### Teste final nas pistas reais (`conjunto = reais`)

O conjunto `reais` usa o Mónaco, o Estoril e Silverstone (`PISTAS_REAIS` em `ml/config.py`, pela mesma ordem de `TreinoRL.PISTAS_REAIS`). Estas pistas nunca entram no treino nem na validação: servem só para o teste final de generalização. Cada pista é corrida nos dois sentidos (`SENTIDOS_REAIS`) e a partir de 5 pontos de partida (0, 20, 40, 60 e 80 % da volta, `PARTIDAS_REAIS`), ou seja, 30 tentativas por modelo. O limite de segurança é escalado ao comprimento da pista (pelo menos 4800 passos; Silverstone ~8190), para não cortar uma volta lenta mas válida. A regra de paragem (100 passos sem progresso) é a mesma. A linha central de Silverstone vem do TUMFTM/racetrack-database (TU München, LGPL-3.0, dados do OpenStreetMap), à escala do Mónaco do projeto. Modelos com um número de observações diferente são ignorados e ficam listados em `modelos_ignorados` no `…_configuracao.json`.

`Avaliacao limite pistas = 0` usa todas as pistas. Um valor positivo usa apenas as primeiras N para testar a integração; não tratar esses testes curtos como resultados finais. O conjunto efetivamente usado fica no ficheiro de configuração.

## Regras comuns

Um episódio termina na primeira colisão, ao completar uma volta, se a volta não avançar durante 100 passos (~6,7 s, motivo `parado`, uma falha; no treino a penalização é 15, que descontada pelos 100 passos de espera pesa no momento da decisão o mesmo que uma colisão), ou, por segurança, aos 4800 passos (motivo `tempo`, um corte que não conta como falha no treino). Cada modelo é avaliado nos 4 níveis de `NIVEIS_PISTA` (`ml/config.py`), com as mesmas seeds em todos os níveis. Cada ação corresponde a quatro ticks físicos de 1/60 s. A contagem de colisões é a da regra RL, sem os filtros visuais de velocidade/intervalo do campeonato. Colisões têm prioridade sobre conclusão se ocorrerem no mesmo passo. Não existem outros carros para interferir.

Esta regra mede concluir uma volta sem colisões, não a capacidade de recuperar depois de bater nem uma corrida de cinco voltas. O manual do campeonato não participa. Modelos treinados com outras versões da física/recompensa devem ser identificados ou novamente treinados para uma comparação controlada.

## Saídas

`resultados/<conjunto>/<data-hora>/` guarda (cada ficheiro começa por `<conjunto>_<data-hora>_`, por exemplo `teste_20261212-011119_resumo.json`, para continuar identificável fora da pasta):

- `…_configuracao.json`: seeds, estado completo/incompleto, código e modelos identificados por SHA-256.
- `modelos/`: cópia dos três artefactos usados.
- `…_episodios.csv`: modelo, nível e seed (pistas geradas) ou pista, sentido e partida (pistas reais), sucesso, motivo, batidas, passos, progresso, recompensa, tempo simulado e tempo real.
- `…_trajetorias.csv`: uma linha por passo de cada episódio: posição (x, y), acelerador, direção, velocidade, progresso e recompensa. Serve para desenhar as trajetórias e ver onde e como cada modelo trava, curva, para ou bate.
- `…_resumo.json`: por modelo, `global` e `por_nivel` (pistas geradas) ou `por_pista` (pistas reais), com taxas de conclusão/colisão/paragem (`taxa_parado`), progresso médio, recompensa média e desvio entre pistas, tempo médio/mediano apenas dos episódios concluídos.

Falhas não recebem tempo de conclusão zero: o campo fica vazio e a média dos concluídos fica null quando não há sucessos. Comparar sempre o tempo juntamente com a taxa de conclusão para não favorecer modelos que só concluem pistas fáceis. O desvio entre pistas não é a variabilidade entre seeds de treino. O tempo real inclui comunicação e inferência e não substitui o tempo simulado de condução.

Precisão de trajetória ainda não tem métrica definida. Não chamamos "precisão" ao progresso. Para estudá-la será preciso definir, por exemplo, erro lateral médio, e decidir se centragem é de facto desejável para o objetivo de rapidez. Não há ainda gráficos automáticos nem intervalos de confiança entre treinos.

Para gravar os resultados noutra pasta, define a variável de ambiente `AVALIACAO_PASTA_SAIDA` (por omissão, `resultados/`).

## Integridade

A avaliação identifica por SHA-256 os modelos e o código efetivamente usados. O gerador tenta até 300 variantes e pode avisar se não encontrar uma pista válida; essas ocorrências devem ser tratadas antes de aceitar um resultado final.

## Registos de treino

`logs/` guarda os CSV do treino em curso de cada modelo (`episodios_<modelo>.csv`, `treino_<modelo>.csv`, `trajetorias_<modelo>.csv`) e os registos do TensorBoard. Retomar um treino ou fazer o fine-tuning continua os mesmos ficheiros. Um treino novo (sem `treino_continuar`) move os CSV do treino anterior para `logs/anteriores/<nome>_<AAAAMMDD-HHMM>.csv`, com a data em que esse treino começou.
