# Módulo 3 (`weather`) — Planejamento

Data: 2026-12-29
Status: planejamento inicial, pré-código

---

## Objetivo do módulo

Responder à pergunta: **"as condições meteorológicas permitem realizar este voo?"**

O módulo entrega GO/NO-GO VFR baseado em METAR, e viabilidade de aproximação IFR por procedimento baseada em TAF. No protótipo, os dados meteo são hard-coded (strings METAR/TAF reais); a integração com REDEMET e cache vem em fase posterior.

---

## Escopo MVP (Fase 1)

### 1. Dados meteo consumidos

| Dado | Descrição |
|---|---|
| METAR | Observação mais recente do aeródromo (ou da estação mais próxima). Fonte protótipo: string hard-coded. |
| TAF | Previsão de terminal que cobre EOBT + EET + 1 h. Fonte protótipo: string hard-coded. |
| SIGMET/AIRMET | Fora do escopo MVP — registrado para Fase 2. |
| GAMET | Fora do escopo MVP — registrado para Fase 2. |
| Vento em altitude | Fora do escopo MVP — registrado para Fase 2. |

### 2. Parsing METAR

Campos extraídos do METAR:

| Campo | Uso |
|---|---|
| `station` | Código ICAO da estação |
| `time` | Hora da observação (UTC) |
| `wind_dir_deg` | Direção do vento (graus ou `VRB`) |
| `wind_speed_kt` | Velocidade do vento (kt) |
| `wind_gust_kt` | Rajada (kt), opcional |
| `vis_m` | Visibilidade predominante (metros) |
| `ceiling_ft` | Teto BKN/OVC mais baixo (ft AGL); `None` se FEW/SCT apenas |
| `weather` | Tempo presente: lista de códigos (`TS`, `RA`, `FG`, `BR`, etc.) |
| `temp_c` | Temperatura (°C) |
| `dewpoint_c` | Ponto de orvalho (°C) |
| `altimeter_hpa` | QNH (hPa) |
| `rmk_rcr` | Grupo `R` (RWYCC/condição de pista), quando presente |

O parser usa `metar-taf-parser` (já listada como dependência futura no Módulo 1). No protótipo, os objetos `ParsedMetar` são criados diretamente em Python a partir de strings hard-coded para os aeródromos do cadastro.

**Campo `rmk_rcr`:** quando o METAR inclui o grupo `R` (ex: `R28/CLRD70`), o módulo extrai RWYCC e alimenta automaticamente o campo `condition` da checagem de pista do Módulo 2, eliminando a entrada manual.

### 3. Parsing TAF

Campos extraídos do TAF:

| Campo | Uso |
|---|---|
| `station` | Código ICAO |
| `valid_from` / `valid_to` | Janela de validade (UTC) |
| `groups` | Lista de períodos: `FM`, `TEMPO`, `BECMG`, `PROB30/40` |

Por grupo, os mesmos campos do METAR (vento, visibilidade, teto, tempo presente).

Lógica de seleção do grupo ativo: para uma dada janela `[EOBT, EOBT + EET + 1h]`, o módulo retorna o conjunto de grupos TAF que se sobrepõem à janela, identificando o pior cenário (menor visibilidade, menor teto) e qualquer `PROB30 TS`.

### 4. GO/NO-GO VFR

Mínimos VFR por classe de espaço aéreo e turno (RBAC 91.155 / 91.157):

| Classe | Turno | Teto mínimo (ft) | Visibilidade mínima |
|---|---|---|---|
| C, D (controlado) | Diurno | 1.500 ft AGL | 5 km |
| C, D (controlado) | Noturno | 1.500 ft AGL | 8 km |
| G (não controlado) | Diurno ≤ 3.000 ft AGL | sem mínimo de teto | 1,5 km |
| G (não controlado) | Diurno > 3.000 ft AGL | 1.000 ft AGL | 5 km |
| G (não controlado) | Noturno | 1.500 ft AGL | 8 km |

A classe do espaço aéreo na origem e no destino é obtida do campo `airspace_class` a ser adicionado ao `Airport` no Módulo 2 (valor hardcoded na base ROTAER). Por enquanto, o protótipo assume Classe D para aeródromos com torre e Classe G para os demais.

Saída GO/NO-GO VFR:

- `GO_VFR` — condições acima dos mínimos
- `NO_GO_VFR` — com causa específica: `teto abaixo do mínimo`, `visibilidade abaixo do mínimo`, `TS/CB na área`
- `ATENÇÃO` — condições marginais (teto ou vis entre 100% e 120% do mínimo) ou `PROB30 TS`

### 5. Viabilidade de aproximação IFR

Para cada procedimento IAP disponível no aeródromo (já listados no ROTAER do Módulo 2), o sistema aplica a regra:

**Mínimos IFR por procedimento (tabela hard-coded)**

A tabela de DA/H e visibilidade mínima por procedimento e categoria de aeronave é armazenada em `app/data/weather/iap_minima.json`. No protótipo, cobre os principais aeródromos da base ROTAER.

Formato da entrada:

```json
{
  "SBSP": {
    "ILS17R": { "A": {"da_ft": 200, "vis_m": 550}, "B": {"da_ft": 200, "vis_m": 550} },
    "RNP17R": { "A": {"da_ft": 400, "vis_m": 1200}, "B": {"da_ft": 400, "vis_m": 1200} }
  }
}
```

Cruzamento TAF × mínimos:

1. Extrai o pior grupo TAF que se sobrepõe à janela `[ETA − 1h, ETA + 1h]`.
2. Para o procedimento compatível com o equipamento da aeronave (já verificado pelo `AlternateFinder` do Módulo 2):
   - Compara vis TAF com vis mínima do procedimento e categoria.
   - Compara teto TAF com DA/H do procedimento (teto ≥ DA/H + 200 ft como margem operacional).
3. Saída por procedimento:
   - `OPERÁVEL` — teto e vis acima dos mínimos com margem
   - `MARGEM MENOR` — dentro dos mínimos mas menos de 20% de folga
   - `NÃO RECOMENDADO` — teto ou vis dentro de 10% abaixo dos mínimos (PROB30/TEMPO)
   - `ABAIXO DOS MÍNIMOS` — condições abaixo dos mínimos publicados
4. Se todos os procedimentos do destino ficarem `ABAIXO DOS MÍNIMOS`:
   - Destino marcado como `FECHADO`
   - Alternativa forçada (delega ao `AlternateFinder`)
   - Aviso: `"destino fechado por meteo — alternativa recalculada"`

### 6. Integração no fluxo de despacho

O resultado meteo é incorporado ao `FlightPlan` do Módulo 1 como campos opcionais:

```python
metar_origin: ParsedMetar | None
metar_destination: ParsedMetar | None
taf_destination: ParsedTaf | None
vfr_go_nogo: GoNoGoResult | None
ifr_approach: list[ApproachResult] | None
runway_condition_from_metar: RunwayCondition | None  # alimenta RunwayChecker
```

O comando `flyplan plan` exibe o bloco meteo na saída rich após pesos e pista. O Streamlit ganha uma seção "Meteorologia" na página Despachar.

---

## Fonte de dados — estratégia por fase

### Fase protótipo (MVP atual)

Dados hard-coded em `app/data/weather/`:

```
metar_samples.json   — um METAR por aeródromo, atualizados manualmente para testes
taf_samples.json     — um TAF por aeródromo, atualizados manualmente para testes
iap_minima.json      — DA/H e vis mínima por aeródromo, procedimento e categoria
```

A data/hora do METAR hard-coded é aceita como válida sem verificação de idade no protótipo. A lógica de "emitido há X min" é implementada mas retorna sempre "dados de protótipo — atualizar antes do voo".

### Fase futura — REDEMET

- URL base: `https://redemet.decea.mil.br/api/consultarWS/`
- Endpoints: `msg=metar&localidade=SBSP`, `msg=taf&localidade=SBSP`
- Autenticação: chave API (solicitação ao DECEA via ajuda.decea.mil.br)
- Cache local: METAR válido por 1 h, TAF por 3 h; fallback ao dado anterior com aviso de idade
- Estação mais próxima: se o aeródromo não tem METAR próprio, busca por raio crescente (10, 20, 50 NM) na base ROTAER até encontrar estação ativa

---

## Estrutura de pacote planejada

```
app/weather/
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── metar.py          # ParsedMetar, RunwayConditionGroup
│   ├── taf.py            # ParsedTaf, TafGroup, TafPeriod
│   └── go_nogo.py        # GoNoGoResult, ApproachResult, GoNoGoStatus
├── services/
│   ├── __init__.py
│   ├── metar_parser.py   # parse_metar(raw: str) -> ParsedMetar
│   ├── taf_parser.py     # parse_taf(raw: str) -> ParsedTaf
│   ├── vfr_checker.py    # VfrChecker: GO/NO-GO VFR por classe e turno
│   └── ifr_checker.py    # IfrChecker: viabilidade por procedimento e categoria
├── storage/
│   ├── __init__.py
│   └── repo.py           # WeatherRepository: lê metar_samples/taf_samples + iap_minima
└── cli.py                # subcomandos: weather metar, weather taf, weather check

app/data/weather/
├── metar_samples.json    # METAR hard-coded por ICAO
├── taf_samples.json      # TAF hard-coded por ICAO
└── iap_minima.json       # DA/H e vis mínima por aeródromo, procedimento e categoria

app/tests/weather/
├── __init__.py
├── test_metar_parser.py
├── test_taf_parser.py
├── test_vfr_checker.py
└── test_ifr_checker.py
```

CLI `flyplan` ganha o grupo `weather`:
- `flyplan weather metar SBSP` — exibe METAR atual (ou sample) com decodificação em claro
- `flyplan weather taf SBSP` — exibe TAF com destaque do período ativo
- `flyplan weather check --aircraft PR-ABC --from SBSP --to SBRJ --eobt 2026-12-29T12:00 --rules vfr` — GO/NO-GO completo

---

## Integração com módulos anteriores

| Módulo | Ponto de integração |
|---|---|
| Módulo 1 (`dispatch`) | `flyplan plan` exibe bloco meteo após pesos; `FlightPlan` ganha campos meteo opcionais |
| Módulo 2 (`airports`) | `RunwayChecker` recebe `condition` automaticamente do METAR (grupo `R`) quando disponível; `AlternateFinder` é chamado quando destino fecha por meteo IFR |
| Streamlit (`dispatch/ui.py`) | Nova seção "Meteorologia" na página Despachar com METAR decodificado, GO/NO-GO VFR e tabela de aproximações IFR |

---

## Pendências registradas

| # | Item | Prioridade |
|---|---|---|
| P1 | Solicitar chave API REDEMET ao DECEA para substituir samples hard-coded | Alta |
| P2 | Popular `iap_minima.json` para os 40 aeródromos da base ROTAER (ILS, RNP, VOR) | Alta |
| P3 | Popular `metar_samples.json` e `taf_samples.json` com dados representativos para testes | Alta |
| P4 | Adicionar campo `airspace_class` ao modelo `Airport` (Módulo 2) para mínimos VFR corretos | Média |
| P5 | Parsear grupo `R` (RWYCC) do METAR para alimentar condição de pista automaticamente | Média |
| P6 | Implementar lógica de "estação mais próxima" quando aeródromo não tem METAR próprio | Média |
| P7 | SIGMET/AIRMET, GAMET e vento em altitude | Baixa (Fase 2) |
| P8 | Atualização automática e re-briefing T-6h, T-2h, T-1h | Baixa (Fase 2) |

---

## Ordem de desenvolvimento sugerida

1. Modelos pydantic: `ParsedMetar`, `ParsedTaf`, `TafGroup`, `GoNoGoResult`, `ApproachResult`
2. `metar_parser.py` — parser de string METAR para `ParsedMetar` (usar `metar-taf-parser` ou implementar regex mínimo para o MVP)
3. `taf_parser.py` — parser de string TAF para `ParsedTaf` com lista de grupos e seleção por janela de tempo
4. Dados hard-coded: `metar_samples.json`, `taf_samples.json`, `iap_minima.json`
5. `WeatherRepository` — carrega os samples por ICAO; interface idêntica à que a integração com REDEMET vai substituir
6. `VfrChecker` — GO/NO-GO VFR com tabela de mínimos por classe e turno
7. `IfrChecker` — viabilidade por procedimento, cruza TAF × `iap_minima.json` × categoria da aeronave
8. CLI: `weather metar`, `weather taf`, `weather check`
9. Integração em `dispatch/cli.py` e `dispatch/ui.py`: bloco meteo no `flyplan plan` e página Despachar
10. Testes: parser (casos com e sem teto, com TS, PROB30), VFR GO/NO-GO (cada classe/turno), IFR por procedimento (OPERÁVEL, MARGEM, FECHADO), integração com `RunwayChecker`

---

## Critérios de aceite do módulo

- METAR hard-coded é decodificado em claro (vento, visibilidade, teto, QNH, tempo presente)
- Voo VFR com teto abaixo do mínimo para a classe/turno retorna `NO_GO_VFR` com causa
- Voo VFR com condições marginais retorna `ATENÇÃO`
- Voo IFR com destino fechado por meteo força alternativa e avisa o piloto
- Voo IFR com procedimento `OPERÁVEL` e teto/vis acima dos mínimos retorna `GO`
- Grupo `R` do METAR, quando presente, alimenta condição de pista sem entrada manual
- Tudo roda offline, sem chamadas de rede (dados de protótipo)
- 100% dos testes verdes (`uv run pytest`)
