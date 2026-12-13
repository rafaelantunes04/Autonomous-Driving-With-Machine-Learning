# Histórico de versões

## [2.1.0] — 2026-12-12

Simplificação e reorganização das observações dos modelos.

### Alterado
- Observações reduzidas de 12 para 11.
- Nova ordem: velocidade longitudinal, ângulo das rodas, acelerador, velocidade lateral e 7 sensores de distância, da esquerda para a direita.
- A velocidade lateral passou a ser normalizada por 10 % da velocidade máxima (antes 50 %).
- A avaliação passa a identificar também a cena do carro, onde estão definidos os sensores.
- Ganchos mais suaves: o nível 2 tem um só gancho aberto, o nível 3 fica como o antigo nível 2 e o nível 4 perto do antigo nível 3 (mediana da curva mais fechada: 106°, 121°, 130° e 142°).
- Os ficheiros `.uid` do Godot passam a ser versionados, para as cenas não mudarem de cada vez que são gravadas noutro computador.

### Removido
- A velocidade de rotação nas observações, por ser praticamente dedutível da velocidade e do ângulo das rodas.
- O carro "PPO (Fine-Tuned)" da corrida conjunta e o controlador `corrida_ppo_ft.py`: o PPO nunca completa o currículo, por isso não há modelo de ajuste fino e o carro ficava parado na partida.

### Corrigido
- O ângulo das rodas é normalizado pelo ângulo de direção definido no carro, em vez de um valor fixo de 30°.
- A validação dos níveis aceita `fator_gancho = 0` em níveis sem ganchos (o treino falhava no nível 1).
- `logs/` e `resultados/` voltam a ficar fora do Git.

### Compatibilidade
- Os modelos treinados com versões anteriores não são compatíveis e têm de ser treinados de novo.

## [2.0.0] — 2026-12-12 (branch `melhorias-treino`)

Revisão do treino e da avaliação a partir dos resultados da versão 1.0.0.

### Adicionado
- Ganchos (curvas muito fechadas) no gerador de pistas.
- Metade das pistas geradas percorrida no sentido inverso, para equilibrar as curvas à esquerda e à direita.
- Circuito de Silverstone, a juntar ao Mónaco e ao Estoril.
- Teste final nos três circuitos reais, nos dois sentidos e a partir de 5 pontos de partida (conjunto `reais`).
- Observações: 12 em vez de 7, com dois sensores laterais novos, velocidade lateral, velocidade de rotação e acelerador.
- Regra de paragem: o episódio termina ao fim de 100 passos sem progresso, com penalização.
- Registo das trajetórias, passo a passo, no treino e na avaliação.
- Taxa de paragem (`taxa_parado`) nos resumos da avaliação.
- Opção **Circuito** no nó `Pista`: a corrida conjunta pode correr no Mónaco, no Estoril ou em Silverstone, em qualquer sentido, sem precisar de uma cena por circuito.

### Alterado
- Os 4 níveis do currículo passaram a ser graduais, com ganchos a partir do nível 2.
- A janela de sucesso do currículo é limpa ao descer de nível, e as pistas de revisão são sorteadas entre todos os níveis abaixo.
- O PPO e o PPO-LSTM passaram a usar gSDE, para uma exploração mais estável.
- O limite de segurança de cada episódio é proporcional ao comprimento da pista.
- Os ficheiros de cada avaliação passaram a chamar-se `<conjunto>_<data-hora>_<tipo>`.
- Um treino de raiz move os CSV do treino anterior para `logs/anteriores/`.
- Os modelos incompatíveis com as observações atuais são ignorados na avaliação e ficam registados.

### Corrigido
- O cálculo da velocidade de rotação nas observações.
- Os ficheiros CSV que ficavam abertos quando um treino era interrompido.

### Removido
- A cena `comparacao_silverstone.tscn`, que não era usada.

## [1.0.0] — 2026-12-11 (commit `5917406`)

Versão descrita no primeiro relatório.

- Simulador 2D em Godot com pistas procedimentais e os circuitos do Mónaco e do Estoril.
- Modelos PPO-MLP, SAC-MLP e PPO-LSTM com 7 observações e 2 ações contínuas.
- Currículo de 4 níveis e ajuste fino de 50 000 passos.
- Avaliação nos conjuntos de validação e de teste, com seeds reservadas.
- Corrida conjunta dos agentes e classificação em tempo real.
