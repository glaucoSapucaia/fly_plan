# Módulo 4 (`wb`) — Relatório de Implementação

Data: 2026-12-29
Pacote: `app/wb/`
Testes: `uv run pytest` em `app/` — 132/132 verdes (22 do módulo wb)

---

## O que foi entregue

Estrutura conforme `docs/wb/wb-planejamento.md`: pacote `wb/` com `models/` e
`services/`, dados no próprio cadastro de aeronave (`arms`/`cg_envelope`, campos que já
existiam vazios no Módulo 1) e testes em `app/tests/wb/`. Sem CLI própria e sem novo
diretório de dados — o módulo é consumido pelo `flyplan plan` e pela página Despachar.

### Modelos (`wb/models/balance.py`)

- `LoadStation` — estação de carga usada no voo (rótulo, peso, braço) com momento
  calculado (kg·in)
- `CgPoint` — vértice do polígono do envelope (peso kg × CG pol), com validação de peso
  positivo
- `BalanceStatus` — `OK`, `FORA_DIANTEIRO`, `FORA_TRASEIRO`, `SEM_ENVELOPE`
- `PhaseCg` — CG de uma fase (ZFW/TOW/LW) com limites dianteiro/traseiro no peso em
  questão, flag `inside` e mensagem de falha
- `BalanceResult` — estações, fases, pesos ZFW/TOW/LW, causas, avisos e sugestões;
  propriedade `ok` exige envelope e limites aprovados (limites de peso violados nunca
  retornam `ok` verdadeiro, mesmo com envelope OK)

### Geometria do envelope (`wb/services/envelope.py`)

- `point_in_polygon` — ray casting puro, sem dependência nova; borda não é garantida
  pelo algoritmo (paridade), e o planejador trata limite igual ao CG como dentro via
  comparação com tolerância (abaixo)
- `cg_limits_at(weight, envelope)` — intersecta o polígono com a horizontal do peso
  consultado e devolve (CG dianteiro mínimo, CG traseiro máximo) interpolados
  linearmente nas arestas; pesos fora da faixa do envelope devolvem `(None, None)`

### BalancePlanner (`wb/services/planner.py`)

- Montagem das estações pela regra determinística do planejamento: vazio + piloto + pax
  distribuídos em `pax_fwd`/`pax_aft` pela capacidade declarada (`pax_fwd_seats`, sendo
  1 assento consumido pelo piloto; default 2) + bagagem em `baggage_aft`/`baggage_fwd`
  + combustível no braço `fuel`. Aeronave com braço único `pax` usa uma só estação.
  Toda a distribuição aparece na saída ("Pax dianteiros (1) / Pax traseiros (2)"),
  garantindo rastreabilidade
- CG por fase: momentos das estações sem combustível para ZFW; TOW soma o bloco no
  braço `fuel`; LW subtrai a queima até o destino no mesmo braço (braço médio, W3 fica
  para Fase 2). Os pesos vêm do `compute_weights` do Módulo 1, reaproveitado via
  parâmetro `weight_summary` para não recomputar
- Status: `OK`, `FORA_DIANTEIRO`, `FORA_TRASEIRO` com mensagem por fase ("CG 48,2 in >
  limite traseiro 47,2 in a 880 kg (fase ZFW)"), peso fora da faixa do envelope
  reportado explicitamente, e `SEM_ENVELOPE` quando falta cadastro — nunca um GO
  silencioso: o aviso aparece no plano e a ausência vira pendência de cadastro
- Braço ausente para estação informada aborta o cheque com aviso nomeando a estação em
  português ("braço ausente para estação: bagagem — cheque de CG não avaliado"),
  sem assumir braço zero
- Tolerância de borda de 0,05 in nas comparações com os limites: CG exatamente igual ao
  limite (soma de momentos em float) é aprovado, coberto por teste dedicado
- Sugestões na ordem do PRD, cada uma com o efeito simulado sobre limites e envelope:
  retirar todo o EXTRA, reduzir bagagem em blocos de 10 kg, remanejar 1 pax entre
  estações (quando a aeronave tem duas) e reduzir pax do último para o primeiro

### Dados de balanceamento (amostra)

`arms` e `cg_envelope` preenchidos nas fichas abaixo; cada envelope é construído a
partir dos pesos reais da própria ficha (peso vazio + folga até MTOW), com limites
dianteiro/traseiro de referência marcados como amostra — mesma política do ACN no
Módulo 2:

| Ficha | Braços cadastrados | Papel no módulo |
|---|---|---|
| `C172S`, `PR-ABC`, `PR-XYZ` | empty 41,3 / pilot e pax_fwd 37 / pax_aft 73 / baggage_aft 95 / fuel 46,5 (in), 2 assentos dianteiros | aeronave de referência dos testes e dos casos manuais |
| `BE58` | pilot/pax_fwd 39 / pax_aft 77 / baggage_aft 109 / fuel 61 (in) | bimotor a pistão com estações fwd/aft |
| `B350` | braços na casa de 129–210 in | turboélice, envelope estreito |
| `LJ45` | braços na casa de 205–320 in | jato leve, momentos grandes |
| `CJ3` | braços na casa de 155–240 in | jato leve, envelope deslocado |

Demais fichas do catálogo seguem sem braços/envelope e o plano exibe `SEM_ENVELOPE`
com aviso (pendência W1).

### Integração com o Módulo 1 — CLI

- `flyplan plan` ganhou o bloco **Peso e balanceamento** logo após os pesos previstos:
  tabela de estações (peso, braço, momento), tabela de fases (peso, CG, limites no peso
  em questão, status), causas em vermelho e sugestões em ciano. O exit code 2, antes
  restrito a MTOW/MLW/MZFW, agora cobre também CG fora do envelope
- `flyplan aircraft show` exibe as tabelas de braços por estação (capacidades `_seats`
  filtradas) e do envelope, e avisa quando o cadastro está sem balanceamento

Saídas reais usadas como evidência (executadas na entrega):

- `flyplan plan --aircraft PR-ABC --from SBSP --to SBRJ --rules vfr --pilot 80 --pax 75
  --bag 20`: bloco W&B com ZFW 855,0 kg / CG 41,78 in, TOW 905,9 kg / CG 42,04 in,
  LW 865,6 kg / CG 41,84 in, limites 36,55–37,57 / 47,20 in, status OK, exit 0
- Mesmo comando com `--bag 120`: fases ZFW/TOW/LW todas 🔴 FORA com "CG 48,2 in >
  limite traseiro 47,2 in", sugestão "reduzir bagagem em 20 kg resolve limites e
  envelope" e exit code 2
- `flyplan plan --aircraft LJ45 ... --pax 75 --pax 70 --bag 30`: estações do jato com
  momentos na casa de 10⁶ kg·in, fases OK entre 210,33–210,39 in contra limites
  205,05–225,00 in, exit 0
- `flyplan plan --aircraft C182T ...`: "⚠ cadastro sem braços/envelope de
  balanceamento — cheque de CG não avaliado" e exit 0 (não bloqueia, não dá GO de CG)
- `flyplan aircraft show PR-ABC`: tabelas de braços (41,3 / 37 / 73 / 95 / 46,5 in) e do
  envelope (740–1111 kg × 35,0–47,2 in)

### Interface Streamlit (`dispatch/ui.py`)

A página Despachar ganhou a seção **Peso e balanceamento** após os pesos previstos:

- tabela de estações e tabela de fases com coluna "Envelope" (🟢 dentro / 🔴 fora)
- gráfico do envelope com o polígono e os pontos ZFW (verde),
  TOW (vermelho) e LW (laranja) anotados. Renderização principal em matplotlib backend
  Agg; se o matplotlib não estiver instalado (ambiente de UI sem `uv sync --group ui`),
  a página cai automaticamente para um gráfico altair equivalente (mesmo título, polígono
  como linha e pontos por fase com legenda), nunca para um caption de erro
- `SEM_ENVELOPE` vira `st.warning` com o aviso de cadastro; fases fora do envelope
  viram `st.error` por fase e as sugestões `st.info`
- o veredito consolidado existente passa a incluir o CG fora do envelope como motivo de
  NO-GO (a lista `reasons` é a mesma que alimenta o banner vermelho da página)

Os captions da barra lateral e do rodapé foram atualizados para citar o W&B entregue.

### Ajustes feitos durante o desenvolvimento

1. **Escala dos envelopes de amostra**: a primeira versão dos envelopes de BE58/B350/
   LJ45/CJ3 usava limites de faixa incompatíveis com os braços cadastrados (CG real na
   casa de 130–210 in contra limites 16–48 in), produzindo `FORA_TRASEIRO` para toda
   carga. Corrigido recalculando cada envelope a partir dos pesos da ficha e de limites
   coerentes com os braços; o smoke de LJ45/B350/BE58/CJ3 passou a OK
2. **`BalanceResult.ok`**: passou a exigir também ausência de causas — antes, envelope
   OK com MTOW excedido retornava `ok` verdadeiro, escondendo a falha de limite
3. **Tolerância de borda**: comparações de CG contra limites usam 0,05 in para não
   reprovar carga exatamente no limite por erro de float
4. **Aviso de estação ausente**: chaves internas traduzidas para nomes de estação em
   português na mensagem
5. **Gráfico sem matplotlib**: o plano assumia matplotlib presente no grupo UI, mas o
   grupo só declarava `streamlit` — o gráfico degradava para o caption "No module named
   'matplotlib'" (identificado no primeiro ensaio do plano de testes manuais). Corrigido
   adicionando `matplotlib>=3.8` ao grupo `ui` e implementando fallback altair (já
   instalado junto ao streamlit) que renderiza o mesmo envelope com pontos por fase

## Desvios em relação ao planejamento

| Item planejado | Situação entregue |
|---|---|
| `flyplan aircraft add` pergunta braços/envelope opcionalmente | Não implementado: as fichas de amostra foram populadas diretamente e o `add` segue sem a etapa. Registrado na pendência W1 |
| Envelope único válido para todas as fases | Mantido conforme planejado; envelopes por fase seguem como W2 |
| Gráfico do envelope com pontos ZFW/TOW/LW | Entregue com matplotlib Agg (dependência adicionada ao grupo `ui`) e fallback altair quando o matplotlib falta |

## Pendências (atualização da tabela do planejamento)

| # | Item | Status |
|---|---|---|
| W1 | Popular braços/envelope do catálogo completo (35 fichas) e etapa opcional no `aircraft add` | Parcial — 6 fichas + matrículas PR-ABC/PR-XYZ preenchidas; 29 fichas em `SEM_ENVELOPE` |
| W2 | Envelopes por fase (zero fuel × decolagem × pouso) e por configuração de flaps | Aberta (Fase 2) |
| W3 | Queima sequencial por tanque (CG variável com a queima) | Aberta (Fase 2) |
| W4 | Exibição em %MAC quando houver MAC cadastrada | Aberta |
| W5 | Load sheet no briefing em PDF | Aberta (Fase 3, junto do módulo NOTAM) |

## Critérios de aceite — verificação

- Plano com cadastro completo exibe estações, momentos e CG das três fases com status:
  ✔ (casos PR-ABC e LJ45 acima; testes `test_cg_math_zfw_tow_lw` e de integração com a
  ficha C172S real)
- CG fora do envelope em qualquer fase retorna exit code 2 com fase, valores e direção:
  ✔ (`--bag 120` no PR-ABC; testes `FORA_DIANTEIRO`/`FORA_TRASEIRO`)
- Cadastro sem balanceamento exibe `SEM_ENVELOPE` com aviso explícito, sem travar o
  plano nem produzir GO de CG silencioso: ✔ (`plan --aircraft C182T`; teste dedicado)
- Excedente de peso ou envelope gera sugestões na ordem EXTRA > bagagem > remanejar pax
  > reduzir pax com efeito simulado: ✔ (testes de sugestão por categoria; caso real da
  bagagem no PR-ABC)
- UI mostra gráfico do envelope com pontos ZFW/TOW/LW: ✔ matplotlib Agg após
  `uv sync --group ui`; fallback altair validado em ambiente sem matplotlib
  (verificação manual guiada em `docs/wb/wb-testes-manuais.md`)
- Distribuição de pax/bagagem determinística e rastreável: ✔ (testes
  `test_pax_distribution_fwd_then_aft` e `test_single_pax_arm_uses_one_station`)
- Tudo offline; única dependência nova é o matplotlib no grupo `ui`, com fallback
  altair: ✔
- Testes 100% verdes: ✔ 132/132 (22 do módulo wb)
