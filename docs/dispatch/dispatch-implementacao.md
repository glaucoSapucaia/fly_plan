# Módulo 1 (`dispatch`) — Resumo da Implementação

Data: 2026-12-11
Pacote: `app/dispatch/` (nome interno `dispatch`, despacho)
Testes: `uv run pytest` em `app/` — 21/21 verdes

## O que foi entregue

Core de despacho de voo, 100% offline, sem chamadas de rede:

1. **Cadastro de aeronave por matrícula** (`models/aircraft.py`, `storage/repo.py`):
   - modelo pydantic `Aircraft` com `FuelProfile` (consumo por fase L/h, TAS de cruzeiro,
     tempos/distâncias de subida e descida, táxi, densidade do combustível) e
     `WeightLimits` (vazio, MTOW, MLW, MZFW, capacidade utilizável);
   - validações: peso vazio < MTOW, MLW e MZFW coerentes, categoria de mínimos A-D,
     Vy > Vs, consumo e capacidade positivos;
   - persistência em JSON, um arquivo por matrícula, em `app/data/aircraft/`;
   - aeronave de referência semeada: `PR-ABC` (C172) para desenvolvimento e testes.
2. **Entrada do voo** (`models/flight.py`): matrícula, origem/destino/alternativa (ICAO,
   normalizado e validado), EOBT em UTC, VFR/IFR, diurno/noturno, piloto, pax com pesos
   individuais, bagagem e EXTRA de combustível (default 0). Piloto não informa combustível
   além do EXTRA, nem alternativa (esta ainda manual só para IFR, até o módulo de
   aeródromos).
3. **Combustível mínimo RBAC 91** (`services/fuel.py`): `FuelPlanner` produz `FuelPlan`
   com bloqueio por fase (táxi, subida, cruzeiro, descida), trecho de alternativa sem novo
   táxi, reserva final (VFR diurno 30 min, VFR noturno 45 min, IFR 45 min), contingência
   de 10% sobre o trecho principal e total a decolar = mínimo + EXTRA. Saída em L e kg,
   autonomia hh:mm e EET preliminar por great-circle.
4. **Pesos previstos** (`services/weights.py`): ZFW (vazio + piloto + pax + bagagem),
   TOW (ZFW + total a decolar), LW (TOW − queima até destino), com flags e margem em kg
   contra MTOW/MLW/MZFW.
5. **Geometria e unidades** (`services/geometry.py`, `services/units.py`): haversine em
   NM, conversão L↔kg por densidade, formatação hh:mm.
6. **Seed de aeródromos** (`services/airports.py`): 10 ICAOs brasileiros com coordenadas,
   suficiente para distâncias de trecho; aeródromo ausente gera erro claro. Será substituído
   pela base ROTAER do próximo módulo.
7. **CLI** (`cli.py`, typer + rich): `flyplan aircraft seed|list|show` e
   `flyplan plan --aircraft ... --from ... --to ... --eobt ... [--rules ifr]
   [--alternate ...] [--pilot ...] [--pax ...] [--bag ...] [--extra ...]`, com saída em
   tabelas: cabeçalho do voo, combustível por fase com EXTRA destacado, pesos com status.
8. **Testes** (`app/tests/dispatch/`): modelos e validações, distâncias contra pares
   conhecidos (SBSP-SBKP e SBRJ-SBSP), regras de combustível por regra/turno (30/45 min,
   alternativa, contingência), excesso de MTOW/MZFW, integração planejador + pesos e CLI.

## Validação executada

- `uv sync` instalou o ambiente; `uv run pytest` passou 21/21 testes.
- Despacho SBSP→SBRJ VFR diurno com PR-ABC: 197 NM, EET 02:01, mínimo 77,4 L,
  autonomia 02:33, pesos com folga em MTOW/MLW/MZFW.
- Despacho IFR noturno com alternativa SBGR e EXTRA 10 L: mínimo 137,2 L; total a decolar
  147,2 L recusado corretamente por exceder os 144 L utilizáveis, com motivo impresso e
  código de saída de erro.

## Decisões tomadas

- Nome interno do pacote: `dispatch` (despacho) em vez de "modulo1"; módulos futuros usam
  nomes de domínio (`airports`, `weather`, `wb`, `fpl`, ...), com testes espelhados em
  `app/tests/<modulo>/`.
- Densidade de combustível configurável por aeronave (default 0,71 kg/L AVGAS).
- Trecho de alternativa não paga taxi novamente.
- Contingência de 10% calculada sobre o trecho principal, táxi incluso.

## Pendências do módulo

- Revisar números contra 2-3 voos reais conhecidos; ajustar tempos default de
  subida/descida/táxi se necessário.
- README de uso em `app/`.
- Alternativa de IFR ainda manual; eliminação quando o módulo de aeródromos (base ROTAER +
  sugestão automática de alternativa) existir.

## Próximo passo (continuação da Fase 1)

Módulo `airports`: base ROTAER mínima (lat/lon, LDA, PCN/largura, IAP disponível) +
sugestão automática de alternativa por raio 100 NM (pistão) / 200 NM (turboélice/jato),
fechando o ciclo "piloto não informa alternativa".
