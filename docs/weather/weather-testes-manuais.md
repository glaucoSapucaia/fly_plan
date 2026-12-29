# Módulo 3 (`weather`) — Plano de testes manuais (UI Streamlit)

Data: 2026-12-29
Pré-requisito: app rodando em `http://localhost:8501`

```bash
cd app
uv sync --group ui
uv run streamlit run dispatch/ui.py
```

Aeronave de teste: `PR-XYZ` (C172S, categoria A, GNSS/VOR) já gravada em
`app/data/aircraft/PR-XYZ.json`. Alternativa: rodar `uv run flyplan aircraft seed` e
usar `PR-ABC`.

Todos os casos abaixo usam os dados de protótipo de `app/data/weather/` (METAR/TAF
sintéticos com timestamp 291200Z). As saídas esperadas foram obtidas executando os
comandos equivalentes na CLI, portanto devem bater caractere a caractere na UI.

Marque cada caso com ✅ / ❌ / ⚠ enquanto testa.

---

## 1. Fumaça na CLI (pré-UI)

Valide antes os três subcomandos do grupo `weather` — eles exercitam o mesmo código
que a página Despachar consome.

| # | Comando | Resultado esperado |
|---|---|---|
| 1.1 | `uv run flyplan weather metar SBSP` | Raw `SBSP 291200Z 15008KT 9999 FEW020 BKN080 24/18 Q1018`; decodificação com "Vento: 150° / 8 kt", "Visibilidade: > 10 km", "Teto: 8000 ft", "24°C / 18°C", "QNH: 1018 hPa"; aviso amarelo de protótipo no fim |
| 1.2 | `uv run flyplan weather metar XXXX` | Mensagem amarela "Sem METAR disponível para XXXX…" e exit code 1 |
| 1.3 | `uv run flyplan weather taf SBPA` | Raw do TAF; grupos decodificados: base (vis 4000 m, teto 1000 ft), TEMPO (vis 2000 m, teto 800 ft, raj. 30 kt), BECMG (vis 6000 m, teto 1500 ft) e segundo TEMPO (vis 8000 m, sem teto) |
| 1.4 | `uv run flyplan weather taf SBRJ` | TAF com TEMPO 2918/2921 contendo `-TSRA` e `CB` decodificados como "trovoada com chuva" e "CB" no grupo |
| 1.5 | `uv run flyplan weather check --aircraft PR-XYZ --from SBSP --to SBRJ --eobt 2026-12-29T12:00 --rules vfr --period day` | EOBT 12:00Z, ETA 13:00Z, EET 60 min; METAR de origem e destino; "Origem (SBSP) [D]: 🟢 GO" e "Destino (SBRJ) [D]: 🟢 GO" |
| 1.6 | `uv run flyplan weather check --aircraft PR-XYZ --from SBSP --to SBKP --eobt 2026-12-29T12:00 --rules ifr --period day` | Tabela IFR do SBKP com ILS15, ILS33, RNP15, RNP33 e VOR15, todos 🟢 OPERÁVEL, vis TAF 9999 m |

---

## 2. Página **Despachar** — Meteorologia VFR

Preencha o formulário da página Despachar com aeronave `PR-XYZ`, origem `SBSP`,
regras `vfr` e os EOBT indicados. A seção **Meteorologia** aparece após o bloco de
pista, com o caption "⚠ Dados de protótipo — verificar REDEMET antes do voo".

### 2.1 GO — destino bom tempo

| # | Destino | EOBT | Turno | Resultado esperado |
|---|---|---|---|---|
| 2.1a | `SBRJ` | 2026-12-29T12:00 | day | Caixa verde `🟢 GO/NO-GO VFR [D]: GO`, sem causas listadas |
| 2.1b | idem | idem | idem | Expander "METAR SBRJ (raw + decodificado)" aberto por padrão: bloco de código com o raw e texto decodificado (vento 090°/12 kt, vis > 10 km, teto 4000 ft, QNH 1015) |
| 2.1c | idem | idem | idem | METAR da origem não é exibido na UI (limitação conhecida: só o destino é avaliado na página Despachar; `weather check` na CLI avalia ambos) |

### 2.2 NO-GO — teto abaixo do mínimo

| # | Destino | EOBT | Turno | Resultado esperado |
|---|---|---|---|---|
| 2.2a | `SBFL` | 2026-12-29T12:00 | day | Caixa vermelha `🔴 GO/NO-GO VFR [D]: NO-GO` com a causa "teto abaixo do mínimo (1000 ft < 1500 ft)" (METAR SBFL traz BKN010) |
| 2.2b | idem | idem | idem | METAR SBFL decodificado no expander com vis 7000 m, tempo presente "chuva" e teto 1000 ft |

### 2.3 ATENÇÃO — marginal noturno

| # | Destino | EOBT | Turno | Resultado esperado |
|---|---|---|---|---|
| 2.3a | `SBPA` | 2026-12-29T12:00 | night | Caixa amarela `🟡 GO/NO-GO VFR [D]: ATENÇÃO` com dois avisos: "teto próximo ao mínimo (1500 ft, mínimo 1500 ft)" e "visibilidade próxima ao mínimo (8000 m, mínimo 8000 m)" (mínimos noturnos classe D: 1.500 ft / 8.000 m) |

### 2.4 Sem METAR para o destino

| # | Destino | EOBT | Resultado esperado |
|---|---|---|---|
| 2.4a | `SDCO` (sem amostra METAR/TAF) | 2026-12-29T12:00 | Seção Meteorologia aparece apenas com subheader e caption de protótipo; nenhuma caixa GO/NO-GO; o plano VFR conclui normalmente sem bloqueio por meteo |

---

## 3. Página **Despachar** — Meteorologia IFR

Use regras `ifr`, turno `day` ou `night` e informe a alternativa indicada (a sugestão
automática do Módulo 2 também serve para o teste, desde que o despacho conclua).

### 3.1 Procedimentos OPERÁVEL

| # | Origem → Destino | EOBT | Alternativa | Resultado esperado |
|---|---|---|---|---|
| 3.1a | SBSP → SBKP | 2026-12-29T12:00 | SBGR | Subheader "Aproximações IFR — SBKP" com tabela de 5 linhas (ILS15, ILS33, RNP15, RNP33, VOR15), todas "🟢 OPERÁVEL"; Teto TAF "—" (sem BKN/OVC no TAF base), Vis TAF 9999 m; mínimos 200/200/400/400/500 ft e 550/550/1200/1200/1600 m |
| 3.1b | idem | idem | idem | Expander "TAF decodificado" presente, com condição base do SBKP e grupos TEMPO/PROB30 (vis e TSRA) listados com período |

### 3.2 Destino fechado por meteo (todos abaixo dos mínimos)

| # | Origem → Destino | EOBT | Turno | Alternativa | Resultado esperado |
|---|---|---|---|---|---|
| 3.2a | SBSP → SBRJ | 2026-12-29T17:00 | night | SBGL | Tabela com RNP02L, RNP20R e VOR02L, todas "🔴 ABAIXO DOS MÍNIMOS"; Teto TAF 1200 ft e Vis TAF 5000 m para todos (TEMPO 2918/2921 com `-TSRA` e CB cai dentro da janela ETA ± 1 h) |
| 3.2b | idem | idem | idem | idem | **Comportamento atual conhecido:** não há aviso "destino fechado por meteo" nem recálculo forçado da alternativa — a alternativa permanece a informada/sugerida por pista e equipamento. Este é o ponto a validar conscientemente (pendência registrada no relatório de implementação); registre ⚠ se confirmar a ausência do aviso |

### 3.3 Sem TAF para o destino IFR

| # | Origem → Destino | EOBT | Resultado esperado |
|---|---|---|---|
| 3.3a | SBSP → SBFL | 2026-12-29T12:00 | Seção Meteorologia exibe caption e o METAR SBFL decodificado, mas não exibe subheader de aproximações nem tabela IFR (SBFL não tem TAF de amostra); plano conclui sem crash |

### 3.4 EOBT fora da validade do TAF

| # | Origem → Destino | EOBT | Resultado esperado |
|---|---|---|---|
| 3.4a | SBSP → SBKP | 2026-12-31T12:00 | Sem crash: a tabela IFR ainda é gerada (grupo BASE cobre a janela) ou os procedimentos aparecem como avaliados sobre a condição base; nenhum erro Python na página |

---

## 4. Grupo `R` do METAR (condição de pista) — verificação parcial

| # | Ação | Resultado esperado |
|---|---|---|
| 4.1 | `uv run flyplan weather metar SBGL` | METAR SBGL (amostra com grupos `R10/CLRD70` e `R28/590095`) decodificado com linhas "Pista …" indicando condição e RWYCC |
| 4.2 | UI → página Aeródromos → Checar pista, SBGL com PR-XYZ | A checagem de pista continua exigindo seleção manual seco/molhado/grama — a condição do METAR ainda não alimenta o `RunwayChecker` automaticamente (pendência P5). Registre ⚠ confirmando que a entrada manual segue necessária |

---

## 5. Robustez geral

| # | Cenário | Resultado esperado |
|---|---|---|
| 5.1 | EOBT sem fuso (`2026-12-29T12:00`) em qualquer caso acima | Interpretado como UTC; nenhuma mensagem "Meteo indisponível…" na seção (essa mensagem só pode aparecer em falha real de dados) |
| 5.2 | Destino inexistente na base ROTAER combinado com regras `vfr` | Despacho segue o fluxo do Módulo 1 (erro de aeródromo desconhecido já coberto pelos testes do módulo airports); meteo não adiciona erro novo |
| 5.3 | Recarregar a página Despachar após cada caso | Seção Meteorologia reaparece idêntica, dados de amostra estáveis (sem chamadas de rede — validar offline se desejado) |

---

## Resumo do que validar com prioridade

1. GO / NO-GO / ATENÇÃO VFR do destino com as saídas exatas das seções 2.1–2.3.
2. Tabela IFR OPERÁVEL (3.1) e destino fechado (3.2) — cobrem a correção da tabela de
   mínimos IAP feita na auditoria de fechamento.
3. Ausências esperadas, para não confundir com defeito: METAR da origem fora da UI,
   aviso de destino fechado inexistente, integração do grupo `R` pendente.
