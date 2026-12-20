# Módulo 2 (`airports`) — Planejamento

Data: 2026-12-20
Status: planejamento inicial, pré-código

---

## Objetivo do módulo

Responder a pergunta: **"pode decolar e pousar nessa pista com essa aeronave, nesse peso e nessa condição?"**

Entregar também a sugestão automática de alternativa IFR por raio, eliminando a pendência de alternativa manual deixada pelo Módulo 1.

---

## Escopo MVP (Fase 1)

### 1. Base de aeródromos

Dados por aeródromo brasileiro:

| Campo | Descrição |
|---|---|
| `icao` | Código ICAO (4 letras) |
| `name` | Nome do aeródromo |
| `city` / `uf` | Cidade e estado |
| `lat` / `lon` | Coordenadas decimais |
| `elevation_ft` | Elevação do aeródromo |
| `runways` | Lista de pistas (ver abaixo) |
| `iap_available` | Procedimentos de aproximação disponíveis (lista: ILS, RNP, VOR, NDB, etc.) |
| `has_fuel` | Combustível disponível |
| `has_lighting` | Balizamento noturno |
| `operating_hours` | Horário de funcionamento (string ROTAER) |
| `services` | Serviços disponíveis (lista) |
| `airac_cycle` | Ciclo AIRAC de origem dos dados |
| `airac_effective_date` | Data de entrada em vigor |

Dados por pista (`Runway`):

| Campo | Descrição |
|---|---|
| `designator` | Ex: `"10/28"`, `"18L/36R"` |
| `lda_m` | Landing Distance Available (metros) |
| `toda_m` | Take-Off Distance Available (metros) |
| `asda_m` | Accelerate-Stop Distance Available (metros) |
| `width_m` | Largura (metros) |
| `pcn` | PCN da superfície (número inteiro) |
| `surface` | Tipo: `"ASPH"`, `"CONC"`, `"GRASS"`, etc. |
| `condition` | `"dry"` / `"wet"` / `"grass"` para cálculo de fator |

### 2. Checagem de operação (Fase 1 — MVP)

Regras aplicadas no MVP, conforme escopo do produto:

- **Comprimento**: `lda_m` × fator ≥ comprimento requerido da aeronave  
  - Fator 1,25 para pista seca/asfalto  
  - Fator 1,43 para pista molhada ou grama
- **PCN × ACN**: `pcn` do aeródromo ≥ `acn` da aeronave (ver seção ACN abaixo)
- **Largura mínima**: `width_m` ≥ largura mínima da categoria da aeronave (Cat A: 18 m, B: 23 m, C: 30 m, D: 45 m)

Resultado da checagem: `OK`, `ATENÇÃO` (com margem < 10%) ou `IMPEDITIVO` (abaixo do mínimo).

Itens fora do MVP Fase 1 (registrados para Fase 2/4):
- Vento través e cauda
- TODA/ASDA detalhado
- Balizamento noturno por pista
- Accelerate-stop/go distance
- Gradiente OEI para bimotores

### 3. Sugestão automática de alternativa IFR

Busca aeródromos com IAP disponível dentro de um raio:
- Pistão: 100 NM
- Turboélice/jato: 200 NM

Critérios de elegibilidade: tem IAP compatível com o equipamento da aeronave, pista operável no peso previsto de pouso, não é o aeródromo de destino.

Retorna lista ordenada por distância. O primeiro elegível vira a alternativa sugerida.

---

## Fonte de dados — ROTAER

### Situação atual

**Não existe API pública gratuita e aberta da DECEA/AISWEB para consumo programático irrestrito dos dados ROTAER.**

Existe a **API AISWEB** (documentada em `https://aisweb.decea.mil.br/?i=publicacoes&p=api`), que cobre ROTAER, NOTAM, cartas e meteorologia — mas exige **chave de acesso via solicitação formal ao DECEA**. A API é oficial, bem documentada e cobre exatamente o que precisamos. É a fonte correta para o futuro.

### Estratégia MVP (ciclo estático hardcoded)

Para o MVP, a base de aeródromos será um arquivo JSON estático mantido no repositório:

```
app/data/airports/rotaer_<AIRAC_CYCLE>.json
```

Exemplo: `rotaer_2613.json` para o ciclo AIRAC 2613 (13º ciclo de 2026).

O arquivo será populado manualmente para os aeródromos relevantes ao perfil de uso (principais aeródromos pavimentados brasileiros, ~200 entradas para cobrir a aviação geral). O ciclo e a data de validade ficam gravados no próprio arquivo e são exibidos ao usuário em toda saída do CLI.

**Pendência registrada:** quando a base estiver desatualizada (data de validade < hoje), o sistema emite aviso visível: `⚠ ROTAER desatualizado — ciclo XXXX válido até DD/MM/AAAA. Dados podem não refletir alterações recentes.`

### Plano futuro — scraper ROTAER (módulo `scraper`)

Criar um módulo separado `scraper/` responsável por manter a base atualizada a cada ciclo AIRAC (28 dias):

**Opção A — API AISWEB (preferida)**
- Solicitar chave de acesso ao DECEA via `https://aisweb.decea.mil.br/?i=publicacoes&p=api`
- Endpoints relevantes: dados de aeródromo por ICAO (ROTAER digital), lista de aeródromos
- Atualização automática a cada ciclo, com diff para detectar mudanças relevantes (LDA, PCN, IAP)
- A chave é pessoal/por aplicação; fluxo de renovação a definir

**Opção B — scraping AISWEB (fallback)**
- Parsing do HTML/texto do ROTAER digital em `https://aisweb.decea.mil.br/?i=aerodromos&p=rotaer`
- Mais frágil (quebra com mudança de layout), mas não depende de aprovação de chave
- Usar apenas se a API formal for negada ou demorar demais

O módulo `scraper` não faz parte do Módulo 2; é uma pendência de infraestrutura com data-alvo a definir junto ao cliente.

---

## Campo ACN/ACR nas aeronaves

### Situação atual

**ACN não existe** no modelo `Aircraft` nem em nenhum dos JSONs de cadastro. O campo não foi incluído no Módulo 1.

### Por que ACN estimado por MTOW **não é seguro**

O ACN não é uma aproximação de MTOW. Ele depende de quatro variáveis estruturais:

1. Peso de operação (MTOW ou peso intermediário)
2. Geometria do trem de pouso — número de rodas, distância entre eixos
3. Pressão dos pneus
4. Tipo de subbase da pista (rígida/flexível, categorias A/B/C/D)

Dois modelos com MTOW idêntico podem ter ACN completamente diferentes se a pressão dos pneus ou a geometria do trem diferirem. A ICAO (Annex 14) exige que **os fabricantes calculem e publiquem o ACN correto no AFM/POH** de cada modelo. Não existe fórmula simplificada que derive ACN só de MTOW com precisão operacional aceitável. Usar um valor estimado daria falsa segurança — a aeronave poderia danificar uma pista que o sistema aprovaria erroneamente.

**Conclusão: ACN estimado não deve ser usado para tomada de decisão operacional.** O scraper RAB foi removido do escopo para ACN — o RAB não contém esse dado e qualquer derivação seria insegura.

### Complicação regulatória: transição ACN/PCN → ACR/PCR

O ICAO substituiu o sistema **ACN/PCN** pelo **ACR/PCR** (Amendment 15 ao Annex 14, aplicabilidade plena em 28 de novembro de 2024). O ROTAER do DECEA já está em transição: alguns aeródromos publicam o formato antigo (`PCN 13/F/D/Y/T`) e outros o novo. O sistema precisará suportar ambos os formatos durante o período de migração.

### Decisão para o MVP: segmentação por MTOW

O sistema ACN/PCN (e ACR/PCR) é obrigatório apenas para **aeronaves com massa > 5.700 kg** (Annex 14). Para aeronaves abaixo desse limite — C172, PA28, SR22, DA40, C182, e a maioria do perfil de uso do produto — a norma não exige o cálculo, e as pistas publicam PCN para suportar esse nível de carga sem necessidade de verificação individual.

| Faixa de MTOW | Abordagem |
|---|---|
| ≤ 5.700 kg | Checagem ACN/PCN não obrigatória pela norma. Campo `acn` fica como `None`, verificação pulada com nota informativa ao piloto. |
| > 5.700 kg | ACN obrigatório no cadastro da aeronave. Fonte: AFM/POH do modelo. Sem valor → despacho bloqueado com aviso explícito: `"ACN não cadastrado — verificação PCN/PCR bloqueada para aeronaves > 5700 kg"`. |

Aeronaves do cadastro atual acima do limiar: **King Air B350** (MTOW ~6.804 kg), **CJ3** (~6.291 kg), **LJ45** (~9.752 kg), **PC-24** (~8.300 kg), **Embraer EMB-121** (~6.600 kg). Essas precisarão de ACN inserido manualmente a partir do AFM antes de o Módulo 2 entrar em produção.

### Tabela de referência por modelo (`model_acn_table.json`)

Para os modelos acima de 5.700 kg do cadastro, será mantida uma tabela interna `app/data/aircraft/model_acn_table.json` populada manualmente com os valores do AFM. Essa tabela serve como default quando o piloto não cadastra o valor individualmente, com flag `acn_source: "model_table"` para distinguir do valor confirmado por matrícula (`"manual"`).

O cadastro guiado (`flyplan aircraft add`) ganhará a pergunta de ACN no bloco de performance, mas somente para aeronaves com MTOW > 5.700 kg.

### Plano futuro — scraper RAB (ANAC) para dados de matrícula

O RAB **não resolve ACN**, mas é útil para outro propósito: manter MTOW e modelo sincronizados com o registro oficial.

- URL: `https://sistemas.anac.gov.br/dadosabertos/Aeronaves/RAB/dados_aeronaves.csv`
- Atualizado diariamente, ~24 MB, contém matrícula (`MARCAS`), modelo, MTOW, categoria de operação, ano de fabricação.

O módulo `scraper/rab.py` futuro irá:
1. Baixar o CSV uma vez por dia.
2. Cruzar matrícula com o cadastro local para confirmar MTOW e modelo.
3. Se a aeronave não existir no cadastro local, pré-preencher um rascunho para o piloto completar via `flyplan aircraft add`.

ACN continuará sendo responsabilidade do piloto/operador, extraído do AFM.

---

## Estrutura de pacote planejada

```
app/airports/
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── airport.py        # Airport, Runway, AirportDatabase
│   └── runway_check.py   # RunwayCheckResult, CheckStatus
├── services/
│   ├── __init__.py
│   ├── runway.py         # RunwayChecker (LDA, PCN, largura)
│   └── alternate.py      # AlternateFinder (busca por raio + elegibilidade)
├── storage/
│   ├── __init__.py
│   └── repo.py           # AirportRepository (leitura do JSON por ciclo)
└── cli.py                # subcomandos: airport show, airport check

app/data/airports/
└── rotaer_<CICLO>.json   # base estática, um arquivo por ciclo

app/tests/airports/
├── __init__.py
├── test_models.py
├── test_runway.py
└── test_alternate.py
```

O CLI `flyplan` ganhará o grupo `airport`:
- `flyplan airport show SBSP` — exibe dados ROTAER do aeródromo
- `flyplan airport check --aircraft PR-ABC --airport SBSP [--condition wet]` — checagem de pista com resultado por item

---

## Integração com o Módulo 1

O `FuelPlanner` do Módulo 1 já usa `dispatch/services/airports.py` com 10 aeródromos hardcoded (apenas lat/lon). Com o Módulo 2:

- `dispatch/services/airports.py` passa a delegar ao `AirportRepository` do módulo `airports`
- A seed de 10 aeródromos do Módulo 1 é absorvida pela base ROTAER do Módulo 2
- O campo `alternate` do `FlightPlan` passa a ser sugerido automaticamente pelo `AlternateFinder`

---

## Pendências registradas

| # | Item | Prioridade | Bloco |
|---|---|---|---|
| P1 | Solicitar chave API AISWEB ao DECEA | Alta | Scraper |
| P2 | Definir lista de ~200 aeródromos para a base MVP hardcoded | Alta | MVP |
| P3 | Cadastrar ACN dos modelos > 5.700 kg a partir do AFM (B350, CJ3, LJ45, PC-24, EMB-121) | Alta | MVP |
| P4 | Implementar scraper ROTAER (API AISWEB ou fallback HTML) | Média | Fase futura |
| P5 | Implementar scraper RAB ANAC para sincronização de MTOW/modelo por matrícula | Baixa | Fase futura |
| P6 | Suportar formato ACR/PCR além do legado ACN/PCN no parser de dados de pista | Média | MVP |
| P7 | Checagem de vento través/cauda, TODA/ASDA, balizamento noturno, OEI | Baixa | Fase 2/4 |

---

## Ordem de desenvolvimento sugerida

1. Modelo pydantic `Airport` + `Runway` + `RunwayCheckResult`
2. Base JSON estática com os principais aeródromos (SBSP, SBGR, SBRJ, SBKP, SBSV, SBPA, SBCT, SBBR, SBCF, SBFL + ~190 adicionais)
3. `RunwayChecker`: LDA × fator, PCN × ACN, largura mínima
4. `AlternateFinder`: busca por raio + elegibilidade IFR
5. `AirportRepository`: leitura da base JSON, validação de ciclo, aviso de desatualização
6. CLI: `airport show` e `airport check`
7. Integração com `dispatch`: `FuelPlanner` passa a usar o novo repositório; `plan` sugere alternativa automaticamente
8. Testes: modelos, checagem (casos OK/ATENÇÃO/IMPEDITIVO), alternativa, CLI
