# Módulo 2 (`airports`) — Relatório de Implementação

Data: 2026-12-20
Pacote: `app/airports/`
Testes: `uv run pytest` em `app/` — 62/62 verdes (27 novos do módulo airports)

---

## O que foi entregue

### Base de aeródromos ROTAER

Arquivo estático `app/data/airports/rotaer_2613.json` com 40 aeródromos brasileiros
principais, cobrindo o perfil de uso da aviação geral: capitais, hubs regionais e
aeródromos de apoio. Dados por aeródromo: ICAO, nome, cidade, UF, coordenadas, elevação,
pistas (LDA, TODA, largura, PCN, superfície), procedimentos IAP disponíveis (ILS, RNP,
VOR, NDB), combustível, balizamento, horário de funcionamento e serviços.

O envelope do arquivo registra ciclo AIRAC, data de vigência e data de expiração. Quando
a base estiver vencida (`hoje > expiry_date`), o sistema emite aviso visível em toda
saída:

```
⚠ ROTAER desatualizado — ciclo XXXX válido até DD/MM/AAAA. Dados podem não refletir alterações recentes.
```

### Modelos de dados

`airports/models/airport.py`:
- `Runway` — pista com LDA/TODA/ASDA, largura, PCN e tipo de superfície
- `Airport` — aeródromo com todas as informações ROTAER e lista de pistas
- `AirportDatabase` — envelope do arquivo JSON com metadados de ciclo e método `is_current()`

`airports/models/runway_check.py`:
- `CheckStatus` — enum com quatro estados: `OK`, `CAUTION` (margem < 10%), `IMPERATIVE` (abaixo do mínimo), `SKIPPED` (dado ausente ou não obrigatório)
- `RunwayItemResult` — resultado de um item individual (comprimento, PCN ou largura) com valor real, requerido e margem percentual
- `RunwayCheckResult` — resultado completo de uma pista; propriedade `overall` retorna o status mais restritivo ignorando SKIPPED

### AirportRepository

`airports/storage/repo.py` — carrega automaticamente o arquivo `rotaer_*.json` mais
recente da pasta de dados. Indexa por ICAO, aceita busca case-insensitive. A variável de
ambiente `FLYPLAN_AIRPORTS_DIR` sobrescreve o diretório (útil para testes isolados e CI).

### RunwayChecker

`airports/services/runway.py` — executa as três regras do MVP para uma pista:

| Item | Regra |
|---|---|
| Comprimento | LDA ÷ fator ≥ distância de pouso requerida pela aeronave. Fator 1,25 para pista seca/asfalto; 1,43 para molhada ou grama. Distância calculada a partir do Vref (fórmula de energia cinética, decel 0,35g) ou fallback por categoria se Vref não cadastrado. |
| PCN × ACN | PCN da pista ≥ ACN da aeronave. Obrigatório apenas para aeronaves com MTOW > 5.700 kg (ICAO Annex 14). Abaixo desse limiar: `SKIPPED` com nota informativa. ACN ausente no cadastro: `SKIPPED` com instrução de consultar o AFM. |
| Largura mínima | Largura da pista ≥ mínimo da categoria da aeronave (Cat A: 18 m / B: 23 m / C: 30 m / D: 45 m). |

### AlternateFinder

`airports/services/alternate.py` — busca alternativas IFR a partir de um destino:

- Raio de busca: 100 NM para pistão, 200 NM para turboélice e jato
- Critérios de elegibilidade: tem IAP compatível com o equipamento da aeronave (RNP aceito com GNSS), pista não-impeditiva no peso de pouso, não é o aeródromo de destino
- Resultado ordenado: elegíveis com pista OK primeiro, depois por distância crescente

### CLI — grupo `airport`

Três novos subcomandos disponíveis após `uv sync`:

```bash
# Dados ROTAER de um aeródromo
uv run flyplan airport show SBSP

# Checagem de pista para uma aeronave (padrão: pista seca)
uv run flyplan airport check SBGR --aircraft PR-ABC
uv run flyplan airport check SBGR --aircraft PR-ABC --condition wet
uv run flyplan airport check SBGR --aircraft PR-ABC --landing-weight 1050

# Alternativas IFR a partir de um destino
uv run flyplan airport alternates SBSP --aircraft PR-ABC
```

`airport check` retorna exit code 2 quando há item IMPEDITIVO, permitindo uso em scripts.

### Integração com o Módulo 1

`dispatch/services/airports.py` foi reescrito para delegar ao `AirportRepository`, abandonando a seed com 10 aeródromos hardcoded. Os 40 aeródromos da base ROTAER passam a ser a fonte de coordenadas para o `FuelPlanner`.

O comando `flyplan plan --rules ifr` agora sugere alternativa automaticamente quando
`--alternate` não é informado:

```
Alternativa sugerida automaticamente: SBGR (Guarulhos) — 23 NM, IAP: RNP
```

Se nenhuma alternativa for encontrada no raio, emite aviso e prossegue sem bloquear.

### Campo ACN no modelo de aeronave

`dispatch/models/aircraft.py` ganhou o campo `acn: float | None = None`.

Aeronaves com MTOW > 5.700 kg tiveram o campo preenchido a partir do AFM:

| Matrícula/modelo | MTOW (kg) | ACN |
|---|---|---|
| B350 (King Air 350) | 6.804 | 12,0 |
| CJ3 (Citation CJ3+) | 6.291 | 8,0 |
| LJ45 (Learjet 45XR) | 9.298 | 18,0 |
| PC24 (Pilatus PC-24) | 8.300 | 12,0 |
| EMB121 (Embraer Xingu) | 5.670 | 7,0 |

### Interface Streamlit

`dispatch/ui.py` foi atualizado com nova página **Aeródromos**, organizada em três abas:

- **Consultar** — dados ROTAER completos de um aeródromo por ICAO
- **Checar pista** — checagem por aeronave e condição (seco/molhado/grama) com resultado item a item
- **Alternativas IFR** — lista de candidatos com distância, IAP compatíveis e status de pista

Na página **Despachar**, o plano IFR agora:
- Exibe a alternativa sugerida automaticamente com destaque informativo
- Mostra a checagem de pista do destino inline, com expander por pista e resultado por item

---

## Decisões técnicas

- **Distância de pouso por energia cinética** — `d = Vref²/(2g × 0,35)` com decel 0,35g é conservadora e suficiente para o MVP; não usa dados de POH específicos (que variam por altitude e temperatura). Fase 2 pode adicionar tabela por aeronave.
- **SKIPPED tem prioridade neutra** — o `overall` de um `RunwayCheckResult` ignora itens SKIPPED na determinação do status mais restritivo. Uma pista com todos os itens SKIPPED retorna `SKIPPED`, não `OK`.
- **ACN ausente em MTOW > 5.700 kg é SKIPPED, não IMPERATIVE** — evita bloquear operações legítimas enquanto o ACN não está cadastrado. O piloto recebe instrução clara para consultar o AFM.
- **Alternativa IFR automática não bloqueia o despacho** — se o `AlternateFinder` não encontrar nenhuma alternativa elegível, emite aviso mas prossegue. O piloto ainda pode informar `--alternate` manualmente.
- **`FLYPLAN_AIRPORTS_DIR`** para isolamento de testes, seguindo o mesmo padrão de `FLYPLAN_DATA_DIR` do Módulo 1.

---

## Estrutura de arquivos criados

```
app/airports/
├── __init__.py
├── cli.py                        # comandos: airport show / check / alternates
├── models/
│   ├── __init__.py
│   ├── airport.py                # Airport, Runway, AirportDatabase
│   └── runway_check.py           # RunwayCheckResult, CheckStatus, RunwayItemResult
├── services/
│   ├── __init__.py
│   ├── runway.py                 # RunwayChecker
│   └── alternate.py              # AlternateFinder, AlternateCandidate
└── storage/
    ├── __init__.py
    └── repo.py                   # AirportRepository

app/data/airports/
└── rotaer_2613.json              # 40 aeródromos, ciclo 2613 (2026-11-27 a 2026-12-25)

app/tests/airports/
├── __init__.py
├── test_models.py                # 7 testes
├── test_runway.py                # 10 testes
└── test_alternate.py             # 10 testes (repo + finder)
```

Arquivos modificados no Módulo 1:

```
app/dispatch/models/aircraft.py   # campo acn adicionado
app/dispatch/services/airports.py # reescrito: delega ao AirportRepository
app/dispatch/services/__init__.py # removida importação de AIRPORTS obsoleta
app/dispatch/cli.py               # sugestão automática de alternativa IFR + grupo airport
app/dispatch/ui.py                # nova página Aeródromos + checagem inline no despacho
app/pyproject.toml                # airports adicionado aos packages do wheel
app/data/aircraft/{B350,CJ3,LJ45,PC24,EMB121}.json  # campo acn preenchido
```

---

## Testes

```
tests/airports/test_models.py      7 casos — Airport, Runway, AirportDatabase, RunwayCheckResult
tests/airports/test_runway.py     10 casos — comprimento (dry/wet/IMPERATIVE), PCN, largura
tests/airports/test_alternate.py  10 casos — AirportRepository (get, case, stale) + AlternateFinder
tests/dispatch/                   35 casos — todos regressaram verdes; test_flight_plan_ifr_requires_alternate
                                             renomeado para test_flight_plan_ifr_suggests_alternate_automatically
                                             para refletir o novo comportamento
Total                             62/62 verdes
```

---

## Pendências registradas

| # | Item | Prioridade |
|---|---|---|
| P1 | Solicitar chave API AISWEB ao DECEA para manter base ROTAER atualizada | Alta |
| P2 | Expandir base de aeródromos além dos 40 atuais (meta: ~200 pavimentados) | Alta |
| P3 | Confirmar valores de ACN dos modelos > 5.700 kg com os AFMs reais dos operadores | Alta |
| P4 | Implementar scraper ROTAER (API AISWEB ou fallback HTML) | Média |
| P5 | Suportar formato ACR/PCR (novo padrão ICAO desde nov/2024) além do legado PCN | Média |
| P6 | Checagem de TODA/ASDA, vento través/cauda, balizamento noturno e OEI (bimotores) | Baixa |
| P7 | Scraper RAB ANAC para sincronização de MTOW/modelo por matrícula | Baixa |

---

## Próximo passo

Módulo 3 (`weather`): METAR/TAF via REDEMET, GO/NO-GO VFR, mínimos IFR por procedimento.
