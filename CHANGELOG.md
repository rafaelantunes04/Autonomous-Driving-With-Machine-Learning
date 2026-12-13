# Histórico de versões

## [Por publicar]

### Adicionado
- `CITATION.cff`, para o GitHub mostrar a opção "Cite this repository".
- Secção "Arquitetura" no README, com um diagrama de como o Godot, o py4godot e o Python se ligam.

## [2.0.1] — 2026-12-13 (branch `master`)

Versão A, com as melhorias comuns às duas versões. Os modelos e os resultados são os da versão 2.0.0.

### Adicionado
- Opção **Circuito** no nó `Pista`: a corrida conjunta pode correr no Mónaco, no Estoril ou em Silverstone, em qualquer sentido.
- Resultados das avaliações das versões A e B em `docs/resultados/`.
- Secção "Versões" no README, com a comparação entre a versão A e a B.

### Alterado
- Os ficheiros `.uid` do Godot passam a ser versionados, e as cenas usam os mesmos identificadores em todos os computadores.
- A avaliação passa a registar também o SHA-256 da cena do carro (`cenas/carro.tscn`).

### Corrigido
- `logs/` e `resultados/` voltam a ficar fora do Git, e a regra já não apanha `docs/resultados/`.

### Removido
- O carro "PPO (Fine-Tuned)" da corrida conjunta e o controlador `corrida_ppo_ft.py`: o PPO nunca completa o currículo, por isso não há modelo de ajuste fino e o carro ficava parado na partida.

## [2.1.0] — 2026-12-12 (versão B, branch `melhorias-treino`)

Versão alternativa, não integrada no `master`: 11 observações (sem a velocidade de rotação) e um currículo com ganchos mais suaves. O histórico completo está no CHANGELOG desse branch, e a comparação com a versão A está no README.

## [2.0.0] — 2026-12-12 (versão A)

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
