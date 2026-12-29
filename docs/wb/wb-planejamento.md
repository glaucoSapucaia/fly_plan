# Módulo 4 (`wb`) — Planejamento

Data: 2026-12-29
Status: planejamento inicial, pré-código

---

## Objetivo do módulo

Responder à pergunta: **"a aeronave está dentro dos limites de peso e do envelope de CG
para este voo, em todas as fases?"**

O módulo fecha o cheque 1 da matriz GO/NO-GO da Fase 1 (`docs/fase1.txt`, seção 5.1),
que hoje está parcialmente coberto: o Módulo 1 (`dispatch`) valida ZFW/TOW/LW contra
MTOW/MLW/MZFW, mas não calcula centro de gravidade nem verifica o envelope
dianteiro/traseiro — os campos `arms` e `cg_envelope` já existem no cadastro e estão
vazios em todas as matrículas.

---

## Escopo MVP (Fase 1)

### 1. Dados de balanceamento consumidos

| Dado | Descrição | Fonte |
|---|---|---|
| Braços por estação | Distância do datum do fabricante ao centróide de cada estação de carga | Campo `arms` do cadastro (`dispatch/models/aircraft.py`), em polegadas |
| Envelope de CG | Polígono peso × CG permitido (dianteiro/traseiro por faixa de peso) | Campo `cg_envelope` do cadastro |
| Pesos por estação | Vazio + piloto + pax + bagagem, fornecidos pelo despacho | `Flight` do Módulo 1 |
| Combustível | Bloco a decolar e queima até o destino, do `FuelPlanner` | Módulo 1 |

Convenção de unidades: braços e CG em polegadas (origem = datum do POH/AFM), pesos em
kg. Onde o dado de origem estiver em mm ou m (jatos Embraer, por exemplo), a conversão
para polegadas acontece na entrada do cadastro, uma única vez. A exibição também mostra
mm e %MAC quando houver valor de MAC cadastrado (opcional, sem wrapper no MVP).

Chaves de estação reconhecidas em `arms` (aeronave cadastra as que possui):

| Chave | Estação |
|---|---|
| `pilot` | Piloto (e copiloto somado quando monopilotado, a critério do cadastro) |
| `pax_fwd` | Passageiros dianteiros |
| `pax_aft` | Passageiros traseiros |
| `baggage_fwd` | Bagagem dianteira |
| `baggage_aft` | Bagagem traseira |
| `fuel` | Centróide médio do combustível utilizável |

Braço ausente para estação informada: o cálculo aborta com erro explícito listando a
estação faltante — nunca assume braço zero.

### 2. Formato do envelope no cadastro

`cg_envelope` é uma lista de vértices do polígono fechado, cada vértice com peso (kg) e
CG (pol), ordenados no sentido horário ou anti-horário (o algoritmo de contenção não
depende do sentido):

```json
"cg_envelope": [
  {"weight_kg": 680,  "cg_in": 35.0},
  {"weight_kg": 680,  "cg_in": 41.0},
  {"weight_kg": 1111, "cg_in": 41.0},
  {"weight_kg": 1111, "cg_in": 47.2}
]
```

O MVP usa um único polígono válido para todas as fases (normal envelope). Polígonos
distintos por fase (zero combustível × decolagem × pouso) ficam registrados como
pendência de Fase 2.

### 3. Distribuição de cargas pelas estações

Regra determinística, sem entrada adicional do piloto:

1. Piloto → `pilot`
2. Passageiros, na ordem informada: primeiros assentos em `pax_fwd` até a lotação
   dianteira declarada pela aeronave (chave opcional `pax_fwd_seats`; default 2), o
   restante em `pax_aft`
3. Bagagem: total informado na estação `baggage_aft` quando existir; se a aeronave só
   tiver `baggage_fwd`, usa-a
4. Combustível (bloco e queima) no braço `fuel`

Aeronaves com uma única estação `pax` (braço médio): todo mundo nela. A lista de
estações efetivamente usadas sai no resultado, garantindo rastreabilidade
("PAX 3 × 75 kg → 2 fwd (braço 36 in) + 1 aft (braço 47 in)").

### 4. Cálculo do CG por fase

Para cada fase, momento total = Σ (peso × braço) e CG = momento ÷ peso:

| Fase | Peso | Cargas |
|---|---|---|
| Zero Fuel | ZFW | vazio + piloto + pax + bagagem |
| Decolagem | TOW | ZFW + bloco de combustível no braço `fuel` |
| Pouso | LW | TOW − queima até o destino, no mesmo braço `fuel` |

Os pesos vêm do `compute_weights` existente (`dispatch/services/weights.py`); o módulo
`wb` adiciona os momentos e CGs, sem duplicar as checagens de MTOW/MLW/MZFW — elas
continuam sendo a parte de limites do cheque, agora acompanhadas do veredito de
envelope. A queima de combustível usa braço médio constante (pendência de Fase 2:
consumo sequencial por tanque).

### 5. Verificação do envelope

Cada par (peso, CG) das três fases é testado contra o polígono por point-in-polygon
(algoritmo ray casting puro, sem dependência nova). Saída:

- `OK` — as três fases dentro do envelope
- `FORA_DIANTEIRO` — CG antes do limite dianteiro em pelo menos uma fase (com fase e
  valores: "CG pouso 34,2 in < envelope 35,0 in @ 980 kg")
- `FORA_TRASEIRO` — CG após o limite traseiro em pelo menos uma fase
- `SEM_ENVELOPE` — aeronave sem `arms`/`cg_envelope` cadastrados: cheque de balanceamento
  marcado como não avaliado (nunca GO silencioso — o aviso aparece no plano e a ausência
  vira pendência de cadastro)

### 6. Sugestões de correção (PRD Fase 1)

Quando peso ou envelope falham, o módulo emite sugestões nesta ordem, cada uma com o
efeito simulado:

1. **Tirar EXTRA** — recalcula CG/limites removendo todo o `extra_fuel_l`
2. **Tirar bagagem** — remove a bagagem em blocos de 10 kg até caber (ou até zerar)
3. **Remanejar pax** — move o último pax de `pax_fwd` ↔ `pax_aft` (quando a aeronave
   tem duas estações) até o CG entrar
4. **Reduzir pax** — remove pax, do último para o primeiro, até caber

Cada sugestão carrega o delta que resolve ("−1 pax de 75 kg resolve MTOW com folga de
40 kg"). O plano lista todas as que resolvem; a UI destaca a primeira.

### 7. Integração no fluxo de despacho

- `flyplan plan` ganha o bloco **Peso e Balanceamento** imediatamente após os pesos
  previstos: tabela de estações (peso, braço, momento), CG por fase com envelope mínimo/
  máximo no peso em questão, status `OK`/`FORA_*` e sugestões quando aplicável
- Exit code 2 passa a cobrir também CG fora do envelope ("peso ou balanceamento
  excedido"), mantendo o contrato atual da CLI
- Streamlit: na página Despachar, a subseção "Pesos previstos" é ampliada com a tabela de
  estações, os três CGs e o gráfico do envelope (polígono com os pontos ZFW/TOW/LW)
  usando matplotlib (adicionado ao grupo de dependências `ui`) com fallback em altair
  (que acompanha o streamlit) quando o matplotlib não estiver instalado
- `flyplan aircraft show` passa a exibir braços e envelope cadastrados
- `flyplan aircraft add` ganha etapa opcional de braços/envelope (default: pular); o
  `seed`/catálogo de modelos passa a gravar os campos quando existirem na ficha

### 8. População do cadastro (dados de amostra)

Braços e envelopes entram no cadastro por modelo, com valores de referência de POH/AFM
marcados como amostra (mesma política do ACN no Módulo 2: origem registrada, ajuste
fino pendente). Cobertura do MVP:

- Completa: C172S (aeronave de referência PR-ABC/PR-XYZ) — usada nos testes e nos casos
  manuais
- Representativa de bimotores/turboélice/jato leve: BE58 (pistão bimotor), B350
  (turboélice), LJ45 e CJ3 (jatos) — para exercitar estações fwd/aft e envelope estreito
- Demais modelos do catálogo (`app/data/aircraft/*.json`, 35 fichas): ficam com
  `arms`/`cg_envelope` vazios e o plano mostra `SEM_ENVELOPE` com aviso de cadastro
  incompleto (pendência quantificada no relatório de implementação)

---

## Estrutura de pacote planejada

```
app/wb/
├── __init__.py
├── models/
│   ├── __init__.py
│   └── balance.py     # LoadStation, CgPoint, CgEnvelope, BalanceStatus, BalanceResult
└── services/
    ├── __init__.py
    ├── envelope.py     # point_in_polygon, limites de CG no peso consultado
    └── planner.py      # BalancePlanner: estações, CG por fase, status e sugestões

app/tests/wb/
├── __init__.py
├── test_envelope.py
└── test_planner.py
```

Sem pacote `storage` e sem novo diretório de dados: os dados de balanceamento vivem no
cadastro da aeronave (`app/data/aircraft/`), mantido pelo repositório existente do
Módulo 1.

Sem CLI própria: o módulo é consumido pelo `flyplan plan` e pela página Despachar
(`dispatch/ui.py`). `pyproject.toml` adiciona `wb` à lista de pacotes do wheel.

## Integração com módulos anteriores

| Módulo | Ponto de integração |
|---|---|
| Módulo 1 (`dispatch`) | `plan` exibe bloco W&B e usa exit code 2 para CG fora do envelope; `compute_weights` continua sendo a fonte de ZFW/TOW/LW e das checagens de limite; cadastro ganha conteúdo em `arms`/`cg_envelope`; `aircraft add/show/seed` expõem os campos |
| Streamlit (`dispatch/ui.py`) | Subseção de balanceamento com tabela de estações, CG por fase e gráfico do envelope com pontos ZFW/TOW/LW; sugestões destacadas quando há falha |
| Módulo 3 (`weather`) | Sem dependência direta; a matriz consolidada GO/NO-GO (veredito único) continua registrada para a rodada do módulo `fpl` |

## Pendências registradas

| # | Item | Prioridade |
|---|---|---|
| W1 | Popular `arms`/`cg_envelope` do catálogo completo (35 fichas) | Alta |
| W2 | Envelopes distintos por fase (zero fuel × decolagem × pouso) e por configuração de flaps | Média (Fase 2) |
| W3 | Queima sequencial de combustível por tanque (CG variando com a queima, braço `fuel` médio no MVP) | Média (Fase 2) |
| W4 | Exibição em %MAC quando a aeronave cadastrar corda aerodinâmica média | Baixa |
| W5 | Load sheet como parte do briefing em PDF | Baixa (Fase 3, junto do módulo NOTAM) |

## Ordem de desenvolvimento sugerida

1. Modelos pydantic: `LoadStation`, `CgPoint`, `CgEnvelope` (validação: polígono com ≥ 3
   vértices e braços distintos de zero), `BalanceStatus`, `BalanceResult`
2. `envelope.py` — point-in-polygon e cálculo dos limites dianteiro/traseiro no peso
   consultado (interseção do polígono com a horizontal do peso)
3. `planner.py` — montagem das estações pela regra de distribuição, momentos e CG das
   três fases, status `OK`/`FORA_*`/`SEM_ENVELOPE` com mensagem por fase
4. Sugestões de correção na ordem do PRD, com simulação do efeito de cada uma
5. Dados: preencher braços/envelope das fichas C172S, BE58, B350, LJ45 e CJ3 (marcados
   como amostra) e propagar para as matrículas de teste
6. Integração: bloco W&B + exit code 2 no `flyplan plan`; `aircraft show/add/seed`
   expondo os campos; `pyproject.toml` com o pacote `wb`
7. Streamlit: tabela de estações, CG por fase, gráfico do envelope com matplotlib e
   destaque das sugestões
8. Testes: envelope (dentro/fora/borda, polígono côncavo), CG por fase contra valores de
   POH conhecidos (C172S), distribuição de pax fwd/aft, `SEM_ENVELOPE`, sugestões
   resolvendo MTOW e CG separadamente, integração do `plan` com exit code 2

## Critérios de aceite do módulo

- Plano com aeronave de braços/envelope cadastrados exibe estações, momentos e CG das
  fases zero fuel, decolagem e pouso, com status por fase
- CG fora do envelope em qualquer fase retorna `NO-GO`/exit code 2 com fase, valores e
  direção (dianteiro/traseiro)
- Aeronave sem cadastro de balanceamento exibe `SEM_ENVELOPE` com aviso explícito, sem
  travar o plano nem produzir GO silencioso
- Excedente de MTOW/MLW/MZFW ou de envelope gera sugestões na ordem EXTRA > bagagem >
  remanejar pax > reduzir pax, com o efeito simulado de cada uma
- UI mostra o gráfico do envelope com os pontos ZFW/TOW/LW plotados
- Distribuição de pax/bagagem pelas estações é determinística e rastreável na saída
- Tudo roda offline; única dependência nova é o matplotlib no grupo `ui`, com fallback
  em altair para ambientes incompletos
- 100% dos testes verdes (`uv run pytest`)
