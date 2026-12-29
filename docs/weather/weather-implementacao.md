# Módulo 3 (`weather`) — Relatório de Implementação

Data: 2026-12-29
Pacote: `app/weather/`
Testes: `uv run pytest` em `app/` — 110/110 verdes (48 do módulo weather)

---

## O que foi entregue

Estrutura idêntica à planejada em `docs/weather/weather-planejamento.md`: pacote
`weather/` com `models/`, `services/`, `storage/` e `cli.py`, dados de protótipo em
`app/data/weather/` e testes em `app/tests/weather/`. Todo o fluxo roda offline, sem
chamadas de rede.

### Modelos de dados (`weather/models/`)

`metar.py`:
- `ParsedMetar` — METAR/SPECI decodificado com os campos do planejamento (estação, hora
  UTC, vento direção/velocidade/rajada/variável, visibilidade, teto BKN/OVC mais baixo,
  tempo presente, temperatura, orvalho, QNH) mais os auxiliares `cavok` e `is_prototype`;
  propriedades `has_ts` e `has_cb`
- `RunwayConditionGroup` — grupo `R` do METAR (pista, condição, RWYCC, string bruta)

`taf.py`:
- `TafGroup` — um período do TAF (`BASE`, `FM`, `TEMPO`, `BECMG`, `PROB30`, `PROB40`)
  com vento/vis/teto/tempo e método `overlaps()` para seleção por janela
- `ParsedTaf` — TAF decodificado com `groups_for_window()`, `worst_ceiling_ft()`,
  `worst_vis_m()`, `has_ts_in_window()` e `has_prob30_ts()`

`go_nogo.py`:
- `GoNoGoStatus` — `GO`, `ATENÇÃO`, `NO-GO`
- `ApproachStatus` — `OPERÁVEL`, `MARGEM MENOR`, `NÃO RECOMENDADO`,
  `ABAIXO DOS MÍNIMOS`, `SEM DADOS`
- `GoNoGoResult` e `ApproachResult` com valores observados, mínimos aplicados, margens
  percentuais, causas e avisos

### Parsers (`weather/services/metar_parser.py`, `taf_parser.py`)

Parsers de regex puro, sem dependência externa. O planejamento admitia usar a lib
`metar-taf-parser` ou implementar regex mínimo para o MVP; foi escolhida a segunda
opção, então nenhuma dependência nova entrou no `pyproject.toml`. Os parsers também
entregam a decodificação em claro em português (`decode_metar_text`,
`decode_taf_text`), usada pela CLI e pela interface.

METAR: estação, hora (dia/hora/minuto com inferência de mês/ano pela data atual UTC),
vento (inclusive `VRB` e rajadas), `CAVOK`, visibilidade em metros ou SM, teto
(BKN/OVC mais baixo; FEW/SCT não contam), tokens de tempo presente, temperatura
negativa (`M05`), QNH e grupo `R` de condição de pista.

TAF: cabeçalho com emissão e janela de validade, fatiamento do corpo em grupos por
marcadores `FM`, `TEMPO`, `BECMG` e `PROB30/40`, cada grupo com as mesmas condições do
METAR, e remoção do marcador de fim `=`.

Limitações registradas dos parsers (herdadas da abordagem regex): extração de
visibilidade por heurística do primeiro grupo de 4 dígitos após o vento; extração de
RWYCC pelo primeiro dígito do bloco (aproximação — amostras do grupo `R` como
`CLRD70` são decodificadas com condição conservadora); grupos `PROB` exigem o formato
`PROB30 DDHH/DDHH`.

### VfrChecker (`weather/services/vfr_checker.py`)

Mínimos VFR por classe de espaço aéreo e turno (RBAC 91.155/91.157), conforme a
tabela do planejamento: C e D diurno 1.500 ft / 5 km, C e D noturno 1.500 ft / 8 km,
G alto 1.000 ft / 5 km diurno, G baixo diurno sem mínimo de teto e 1,5 km de vis.

Saídas: `GO`, `NO-GO` com causa específica (teto, visibilidade ou TS/CB) e `ATENÇÃO`
para condições entre 100% e 120% do mínimo ou `PROB30 TS`. Dois métodos:
`check_metar` (observação atual) e `check_taf` (pior cenário numa janela de tempo).

### IfrChecker (`weather/services/ifr_checker.py`)

Recebe a tabela completa de mínimos IAP (chaveada por ICAO) e avalia, para cada
procedimento do destino, o cruzamento TAF × mínimos × categoria da aeronave (A–D com
fallback para A):

| Status | Regra |
|---|---|
| `OPERÁVEL` | teto ≥ DA/H + 200 ft e vis ≥ mínima + 20% |
| `MARGEM MENOR` | acima dos mínimos, mas sem a folga de 200 ft / 20% |
| `NÃO RECOMENDADO` | grupos `TEMPO`/`PROB` da janela abaixo dos mínimos |
| `ABAIXO DOS MÍNIMOS` | teto < DA/H, vis < mínima ou TS na janela |
| `SEM DADOS` | aeródromo fora da tabela de mínimos ou TAF sem teto/vis na janela |

A janela de avaliação é ETA ± 1 h, fornecida pelo chamador.

### Dados de protótipo (`app/data/weather/`)

- `metar_samples.json` — 40 METAR sintéticos; cobre 27 dos 40 aeródromos da base ROTAER
- `taf_samples.json` — 10 TAF sintéticos com grupos `TEMPO`, `BECMG`, `PROB30` e TS
  (SBSP, SBGR, SBKP, SBRJ, SBGL, SBBR, SBCF, SBPA, SBCT, SBFI)
- `iap_minima.json` — DA/H e vis mínima por aeródromo, procedimento (ILS/RNP/VOR) e
  categoria A–D; cobre os 40 aeródromos da base ROTAER, sem chaves estranhas à base

As amostras foram construídas para exercitar os caminhos de decisão: CAVOK, teto
baixo, visibilidade reduzida, TS presente, grupos `TEMPO`/`PROB30` com TSRA e cenário
de destino degradado (SBPA, SBFL).

### WeatherRepository (`weather/storage/repo.py`)

Carregamento lazy dos três JSON por ICAO, parse sob demanda e interface estável
(`get_metar`, `get_taf`, `get_iap_minima`, `iap_minima_table`, `available_metars`,
`available_tafs`) — a mesma que a integração REDEMET substituirá. A variável de
ambiente `FLYPLAN_WEATHER_DIR` sobrescreve o diretório de dados, no padrão dos módulos
anteriores.

### CLI — grupo `weather`

```bash
uv run flyplan weather metar SBSP        # METAR raw + decodificação em claro
uv run flyplan weather taf SBPA           # TAF raw + grupos decodificados
uv run flyplan weather check --aircraft PR-XYZ --from SBSP --to SBRJ \
  --eobt 2026-12-29T12:00 --rules vfr --period day
uv run flyplan weather check --aircraft PR-XYZ --from SBSP --to SBKP \
  --eobt 2026-12-29T12:00 --rules ifr --period day
```

`weather check` estima o EET por distância great-circle ÷ TAS de cruzeiro (fallback de
60 min) e avalia: VFR com GO/NO-GO de origem e destino usando a classe de espaço aéreo
de cada aeródromo; IFR com a tabela de aproximações do destino na janela ETA ± 1 h.
Todas as saídas carregam o aviso de dados de protótipo.

### Integração com o Módulo 1 (`dispatch/cli.py`, `dispatch/ui.py`)

O comando `flyplan plan` passou a exibir o bloco **Meteorologia** após pesos e pista:
METAR de origem e destino, GO/NO-GO VFR do destino (VFR) ou tabela de aproximações IFR
do destino com teto/vis previstos e mínimos por procedimento (IFR). O Streamlit ganhou
a seção **Meteorologia** na página Despachar, com METAR decodificado em expander,
GO/NO-GO VFR colorido (verde/amarelo/vermelho), tabela de aproximações IFR e TAF
decodificado em expander. Falhas de meteo não bloqueiam o despacho: a seção mostra
aviso e o plano segue.

### Integração com o Módulo 2

- `Airport` ganhou o campo `airspace_class` (pendência P4 do planejamento), populado na
  base ROTAER: 33 aeródromos classe D (com torre) e 7 classe G
- O pacote `weather` entrou na lista de pacotes do wheel no `pyproject.toml`
- `dispatch/ui.py` atualizou o caption da barra lateral: meteo de protótipo entregue,
  NOTAMs remanejados para o Módulo 4

### Correções feitas na auditoria de fechamento

Durante a verificação final contra os critérios de aceite, dois defeitos de integração
form encontrados e corrigidos, com testes de regressão:

1. **Tabela IFR retornava sempre `SEM DADOS`** — os três pontos de chamada
   (`weather/cli.py`, `dispatch/cli.py`, `dispatch/ui.py`) passavam ao `IfrChecker` o
   subdicionário de um único aeródromo (`get_iap_minima(icao)`), enquanto o checker
   espera a tabela completa chaveada por ICAO. Qualquer destino IFR caía em
   `SEM DADOS`, invalidando o critério de aceite de procedimento `OPERÁVEL`. Corrigido
   com o novo método `WeatherRepository.iap_minima_table()`, usado pelos três
   chamadores, e coberto por dois testes novos que validam o formato da tabela e o
   comportamento OPERÁVEL/NÃO-DE-DADOS dos dados reais (SBKP).
2. **Comparação de datas naive × aware** — `weather check` parseava o EOBT sem fuso e
   o `flyplan plan`/UI montavam o ETA a partir de um `eobt` naive, contra grupos TAF
   conscientes de UTC; o IFR caía em `TypeError` (no `plan`, mascarado pelo aviso
   "Meteo indisponível"). Corrigido normalizando EOBT/ETA para UTC consciente nos dois
   fluxos.

Ambas as correções foram validadas executando os comandos reais: `weather check` IFR
em SBKP retorna os cinco procedimentos `OPERÁVEL`, e `flyplan plan` IFR em SBRJ com
EOBT 17:00Z retorna os três procedimentos `ABAIXO DOS MÍNIMOS` (TEMPO com `-TSRA` na
janela ETA ± 1 h).

---

## Desvios em relação ao planejamento

| Item planejado | Situação entregue |
|---|---|
| Campos meteo opcionais em `FlightPlan` (`metar_origin`, `vfr_go_nogo`, `ifr_approach`, …) | Não adicionados. A análise meteo é calculada na renderização (CLI/UI) sem transitar pelo modelo. Comportamento equivalente no protótipo; os campos só fazem sentido quando houver persistência/exportação do plano |
| Lib `metar-taf-parser` como opção de parsing | Não usada; parser regex puro conforme alternativa admitida pelo planejamento, sem dependência nova |
| Grupo `R` alimenta `RunwayChecker.condition` automaticamente | Parse e decodificação prontos (`RunwayConditionGroup`), mas a ligação com a checagem de pista do Módulo 2 ainda não existe |
| Destino IFR fechado por meteo força alternativa | Não implementado: `ApproachResult` abaixo dos mínimos é exibido, mas não dispara o `AlternateFinder` nem emite o aviso "destino fechado por meteo" |
| Mensagem "emitido há X min" para o METAR | Não implementada; o flag `is_prototype` e o aviso fixo de protótipo cobrem a comunicação ao piloto nesta fase |
| VFR com janela TAF `[EOBT, EOBT+EET+1h]` | `VfrChecker.check_taf` existe e é testado, mas os fluxos de CLI/UI avaliam apenas o METAR do destino |
| Mínimos de classe G pela altitude (`G_low`/`G_high`) | A tabela existe no checker, mas a base só registra `D`/`G`; classe `G` cai no fallback de mínimos da classe D (conservador, porém acima do mínimo real de 1,5 km diurno) |

## Pendências (atualização da tabela do planejamento)

| # | Item | Status |
|---|---|---|
| P1 | Chave API REDEMET para substituir samples | Aberta (Fase 2) |
| P2 | `iap_minima.json` cobrindo a base ROTAER | **Concluída** — 40/40 aeródromos |
| P3 | Samples representativos de METAR/TAF | **Parcial** — METAR em 27/40 aeródromos ROTAER, TAF em 10/40 |
| P4 | Campo `airspace_class` em `Airport` | **Concluída** para D/G; classe C não utilizada |
| P5 | Grupo `R` (RWYCC) → condição de pista automática | Parcial — parser pronto, integração com `RunwayChecker` pendente |
| P6 | Estação METAR mais próxima por raio | Aberta (Fase 2) |
| P7 | SIGMET/AIRMET, GAMET, vento em altitude | Aberta (Fase 2) |
| P8 | Re-briefing T-6h/T-2h/T-1h | Aberta (Fase 2) |
| P9 | Plugar `VfrChecker.check_taf` nos fluxos de despacho (janela EOBT→ETA+1h) | Nova |
| P10 | Seleção `G_low`/`G_high` por classe G + altitude de cruzeiro | Nova |
| P11 | GO/NO-GO VFR da origem no `flyplan plan` e na página Despachar (hoje só destino; `weather check` já avalia ambos) | Nova |
| P12 | Campos meteo em `FlightPlan` quando houver persistência/exportação do plano | Nova (refatoração opcional) |

## Critérios de aceite — verificação

- METAR de amostra decodificado em claro (vento, vis, teto, QNH, tempo presente): ✔
  (`weather metar SBSP`, testes de `decode_metar_text`)
- VFR com teto abaixo do mínimo retorna `NO-GO` com causa: ✔ (`plan --to SBFL` →
  "teto abaixo do mínimo (1000 ft < 1500 ft)")
- VFR marginal retorna `ATENÇÃO`: ✔ (`plan --to SBPA --period night` → avisos de teto e
  vis próximos ao mínimo)
- IFR com destino fechado por meteo força alternativa e avisa: ✖ exibição `ABAIXO DOS
  MÍNIMOS` ✔, força alternativa ✖ (pendência registrada)
- IFR com procedimento `OPERÁVEL` e teto/vis acima dos mínimos: ✔ após correção da
  tabela de mínimos (`plan --to SBKP`)
- Grupo `R` alimenta condição de pista sem entrada manual: ✖ (pendência P5)
- Fluxo todo offline: ✔
- Testes 100% verdes: ✔ 110/110 (48 do módulo weather, incluindo as regressões da
  auditoria)
