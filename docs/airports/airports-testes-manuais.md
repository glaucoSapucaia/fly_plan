# Módulo 2 (`airports`) — Plano de testes manuais (UI Streamlit)

Data: 2026-12-20
Pré-requisito: app rodando em `http://localhost:8501`

```bash
cd app
uv sync --group ui
uv run streamlit run dispatch/ui.py
```

Marque cada caso com ✅ / ❌ / ⚠ enquanto testa.

---

## 1. Aviso de base desatualizada

A base ROTAER ciclo 2613 expirou em 2026-12-25, portanto hoje (2026-12-20) **ainda está vigente** — o aviso **não** deve aparecer.

> **Para simular a expiração:** edite temporariamente `rotaer_2613.json` e mude `airac_expiry_date` para ontem (2026-12-19). Recarregue a página. O aviso amarelo deve aparecer no topo de todas as páginas (Despachar e Aeródromos). Reverta após o teste.

| # | Ação | Resultado esperado |
|---|---|---|
| 1.1 | Abrir o app com data dentro da vigência | Sem aviso de desatualização; caption "Ciclo 2613 …" visível |
| 1.2 | Simular expiração (ver acima) e recarregar | Banner amarelo `⚠ ROTAER desatualizado — ciclo 2613 …` em toda página |

---

## 2. Página **Aeródromos → Consultar**

Navegue para **Aeródromos** na barra lateral e clique na aba **Consultar**.

| # | ICAO | Resultado esperado |
|---|---|---|
| 2.1 | `SBSP` | Nome "Congonhas", SP, 2631 ft, 2 pistas (17R/35L 1900 m e 17L/35R 1435 m), IAP: ILS / RNP / VOR, combustível: Sim, balizamento: Sim |
| 2.2 | `SBRJ` | Nome "Santos Dumont", RJ, 11 ft, 2 pistas (~1300 m), IAP: RNP / VOR |
| 2.3 | `SDCO` | Sorocaba — aeródromo menor; verificar se pistas e IAP aparecem sem erro |
| 2.4 | `XXXX` | Mensagem de erro vermelha: aeródromo não encontrado |
| 2.5 | Deixar campo vazio e clicar Buscar | Mensagem de erro (não crash) |

---

## 3. Página **Aeródromos → Checar pista**

Clique na aba **Checar pista**.

### 3.1 Aeronave leve (C172S) — deve passar em pista longa

| # | ICAO | Aeronave | Condição | Peso pouso | Resultado esperado |
|---|---|---|---|---|---|
| 3.1a | `SBGR` | C172S | dry | 0 | Todas as pistas 🟢 OK (pistas 3000–3700 m, muito acima do necessário) |
| 3.1b | `SBGR` | C172S | wet | 0 | Ainda 🟢 (margem grande o suficiente) |
| 3.1c | `SBSP` | C172S | dry | 0 | 🟢 (pista 17R/35L = 1900 m) |

### 3.2 Pista curta — deve gerar CAUTION ou IMPERATIVE

| # | ICAO | Aeronave | Condição | Peso pouso | Resultado esperado |
|---|---|---|---|---|---|
| 3.2a | `SBRJ` | LJ45 | dry | 0 | 🔴 IMPERATIVE em comprimento (LDA 1323 m efetivos = 1058 m; LJ45 Vref 118 kt requer ~1252 m) |
| 3.2b | `SBRJ` | C172S | wet | 0 | 🟢 OK — C172S Vref 61 kt → requer ~335 m; LDA molhado = 1323/1,43 = 925 m (margem ~176%) |
| 3.2c | `SBSP` | LJ45 | dry | 0 | 🔴 IMPERATIVE (pista 17R/35L 1900 m → efetivo 1520 m; LJ45 requer ~1252 m — 🟢 OK; pista 17L/35R 1435 m → efetivo 1148 m < 1252 m → 🔴 IMPERATIVE) |

### 3.3 PCN — aeronave pesada

| # | ICAO | Aeronave | Condição | Peso pouso | Resultado esperado |
|---|---|---|---|---|---|
| 3.3a | `SDCO` | LJ45 | dry | 0 | PCN: verificar se a pista de Sorocaba tem PCN suficiente para ACN 18 do LJ45 |
| 3.3b | `SBGR` | LJ45 | dry | 0 | PCN 80 ≥ ACN 18 → 🟢 em PCN |
| 3.3c | `SBSP` | C172S | dry | 0 | PCN: 🔴 (C172S, MTOW < 5700 kg) → item deve aparecer como ⚪ SKIPPED com nota |

### 3.4 Peso de pouso customizado

| # | ICAO | Aeronave | Condição | Peso pouso | Resultado esperado |
|---|---|---|---|---|---|
| 3.4a | `SBSP` | B350 | dry | 5000 | Distância de pouso recalculada com 5000 kg (menor que MTOW 6804 kg) — margem aumenta |
| 3.4b | `SBSP` | B350 | dry | 6900 | 🟢 OK — o checker usa apenas Vref para calcular distância (independente do peso informado); 6900 kg acima do MTOW/MLW não gera erro aqui (limitação de escopo do MVP: validação de peso de pouso contra MLW não implementada) |

### 3.5 Sem pistas cadastradas

| # | ICAO | Aeronave | Resultado esperado |
|---|---|---|---|
| 3.5a | Aeródromo sem pistas na base (se houver) | Mensagem "Nenhuma pista cadastrada" — sem crash |

---

## 4. Página **Aeródromos → Alternativas IFR**

Clique na aba **Alternativas IFR**.

| # | ICAO destino | Aeronave | Resultado esperado |
|---|---|---|---|
| 4.1 | `SBSP` | C172S (pistão) | Lista de candidatos dentro de 100 NM: espera-se SBGR, SBKP, SBJV, etc. — verificar que SBSP não aparece na lista |
| 4.2 | `SBSP` | LJ45 (jato) | Lista dentro de 200 NM: lista maior; LJ45 precisa de IAP RNP/ILS — confirmar filtro |
| 4.3 | `SBRJ` | C172S | Deve incluir SBGL; SBRJ não deve aparecer como própria alternativa |
| 4.4 | `XXXX` | C172S | Erro ou aviso: aeródromo não encontrado |
| 4.5 | `SBMN` | C172S (Manaus) | Poucos aeródromos na base na região Norte — pode retornar lista vazia; aviso esperado (não crash) |

---

## 5. Página **Despachar** — integração com Módulo 2

### 5.1 Voo VFR simples

| Campo | Valor |
|---|---|
| Aeronave | C172S |
| Origem | SBSP |
| Destino | SBRJ |
| EOBT | 2026-12-20T14:00 |
| Regra | vfr |
| Turno | day |
| Alternativa | _(vazio)_ |
| Piloto | 80 kg, sem pax, bagagem 10 kg |

**Verificar:**
- 5.1a: Resultado GO (C172S voa SDU sem problema)
- 5.1b: Tabela de combustível aparece com todas as fases
- 5.1c: Tabela de pesos aparece sem excedência
- 5.1d: Checagem de pista do destino (SBRJ) aparece inline, pistas 1289 m e 1323 m — para C172S deve ficar 🟢 ou 🟡
- 5.1e: **Sem** sugestão automática de alternativa (é VFR)

### 5.2 Voo IFR sem alternativa informada — sugestão automática

| Campo | Valor |
|---|---|
| Aeronave | C172S |
| Origem | SBSP |
| Destino | SBRJ |
| Regra | ifr |
| Turno | day |
| Alternativa | _(vazio)_ |

**Verificar:**
- 5.2a: Banner azul `🧭 Alternativa sugerida automaticamente: SBGL …` (ou outro aeródromo elegível)
- 5.2b: Tabela de resumo mostra "Alternativa (auto)" com o ICAO sugerido
- 5.2c: Combustível inclui perna de alternativa

### 5.3 Voo IFR com alternativa manual

| Campo | Valor |
|---|---|
| Aeronave | C172S |
| Destino | SBRJ |
| Alternativa | SBGL |
| Regra | ifr |

**Verificar:**
- 5.3a: Sem banner de sugestão automática
- 5.3b: Tabela mostra "Alternativa" = SBRJ → SBGL
- 5.3c: Combustível tem perna alternativa para SBGL

### 5.4 Voo IFR com aeronave pesada — LJ45

| Campo | Valor |
|---|---|
| Aeronave | LJ45 |
| Origem | SBGR |
| Destino | SBSV |
| Regra | ifr |
| Alternativa | _(vazio)_ |

**Verificar:**
- 5.4a: Sugestão automática de alternativa dentro de 200 NM de SBSV
- 5.4b: Checagem de pista de SBSV inline — LJ45 (9298 kg, ACN 18) em pista de Salvador
- 5.4c: PCN da pista aparece na checagem inline

### 5.5 Destino fora da base ROTAER

| Campo | Valor |
|---|---|
| Destino | SWXX |

**Verificar:**
- 5.5a: Mensagem de erro vermelha clara — sem crash

### 5.6 Excedência de peso — NO-GO

| Campo | Valor |
|---|---|
| Aeronave | C152 |
| Pax | 90 (duas linhas: 90 e 90) |
| Bagagem | 50 kg |

**Verificar:**
- 5.6a: Banner vermelho NO-GO com indicação do limite excedido

### 5.7 Combustível extra

| Campo | Valor |
|---|---|
| Aeronave | C172S |
| Destino | SBRJ |
| Extra | 20 L |

**Verificar:**
- 5.7a: Linha "EXTRA (piloto) 20,0 L" aparece na tabela de combustível
- 5.7b: Total a decolar aumenta em 20 L em relação ao 5.1

---

## 6. Página **Cadastrar aeronave**

| # | Ação | Resultado esperado |
|---|---|---|
| 6.1 | Preencher todos os campos com dados válidos (ex: PR-TST / DA40) e salvar | Banner verde "PR-TST (DA40) salvo em …" |
| 6.2 | Recarregar página **Despachar** | PR-TST aparece no selectbox de aeronaves |
| 6.3 | Salvar com matrícula em branco | Erro de validação — não salva |
| 6.4 | Informar ACN = 10 para aeronave com MTOW > 5700 kg | Campo salvo corretamente; checar pista usa o ACN informado |

---

## 7. Consistência entre UI e CLI

Rodando da pasta `app/`:

```bash
uv run flyplan airport show SBSP
uv run flyplan airport check SBGR --aircraft LJ45
uv run flyplan airport check SBRJ --aircraft LJ45       # deve retornar exit code 2
uv run flyplan airport alternates SBSP --aircraft C172S
```

**Verificar:**
- 7.1: Dados de SBSP na CLI batem com os exibidos na UI (elevação, pistas, IAP)
- 7.2: Status da pista em SBGR para LJ45 bate entre CLI e UI
- 7.3: `airport check SBRJ --aircraft LJ45` retorna exit code 2 (testar com `echo $?`)
- 7.4: Lista de alternativas de SBSP para C172S bate entre CLI e UI

---

## 8. Regressão — funcionalidades do Módulo 1

Certifique que nada quebrou no despacho básico após a integração com o Módulo 2.

```bash
cd app
uv run pytest --tb=short -q
```

**Resultado esperado:** 62/62 passed, 0 errors.

| # | Verificação | Resultado esperado |
|---|---|---|
| 8.1 | `uv run pytest` | 62 passed |
| 8.2 | Voo VFR SBSP→SBRJ na UI (caso 5.1) | GO, sem erro |
| 8.3 | Voo IFR SBSP→SBKP com alternativa SBGR na UI | GO, combustível com perna de alternativa |

---

## Checklist de saída

Antes de enviar ao cliente, confirme:

- [ ] Todos os casos 2.x, 3.x e 4.x executados sem crash
- [ ] Sugestão automática de alternativa IFR funcionando (5.2a)
- [ ] Checagem de pista inline no Despacho aparece (5.1d)
- [ ] NO-GO por peso funciona (5.6a)
- [ ] Exit code 2 confirmado na CLI (7.3)
- [ ] 62/62 testes verdes (8.1)
- [ ] Nenhuma exceção Python no terminal onde o Streamlit está rodando
