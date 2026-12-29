# Módulo 4 (`wb`) — Plano de testes manuais (UI Streamlit)

Data: 2026-12-29
Pré-requisito: app rodando em `http://localhost:8501`

```bash
cd app
uv sync --group ui
uv run streamlit run dispatch/ui.py
```

Aeronaves de teste já presentes em `app/data/aircraft/`: `PR-ABC` (C172 de referência,
com braços e envelope cadastrados) e `PR-XYZ` (C172S idem). `C182T` serve de amostra de
ficha **sem** balanceamento.

Antes de abrir o app, sincronize o ambiente de UI para garantir o matplotlib do gráfico
do envelope (`uv sync --group ui`, acima). Sem matplotlib o gráfico não desaparece: a
página renderiza automaticamente a versão altair equivalente (caso 6.4).

As saídas esperadas abaixo foram obtidas executando os comandos equivalentes na CLI, que
consome o mesmo código da página Despachar. Marque cada caso com ✅ / ❌ / ⚠.

---

## 1. Fumaça na CLI (pré-UI)

| # | Comando | Resultado esperado |
|---|---|---|
| 1.1 | `uv run flyplan aircraft show PR-ABC` | Após o cadastro, tabelas "Braços por estação (in)" (empty 41,3; pilot 37; pax_fwd 37; pax_aft 73; baggage_aft 95; fuel 46,5 — a linha `pax_fwd_seats` não aparece) e "Envelope de CG (kg × in)" com 4 vértices entre 740 e 1111 kg e CG 35,0–47,2 in |
| 1.2 | `uv run flyplan aircraft show C182T` | Sem as tabelas de braços/envelope; aviso amarelo "⚠ cadastro sem braços/envelope de balanceamento — cheque de CG não avaliado no plano" |
| 1.3 | `uv run flyplan plan --aircraft PR-ABC --from SBSP --to SBRJ --eobt 2026-12-29T12:00 --rules vfr --period day --pilot 80 --pax 75 --bag 20`; `echo $?` | Bloco "Peso e balanceamento" com estações (vazio 680×41,3; piloto 80×37; pax dianteiros 75×37; bagagem 20×95; combustível 50,9×46,5) e fases ZFW 855,0 kg/41,78 in, TOW 905,9 kg/42,04 in, LW 865,6 kg/41,84 in, todas 🟢 OK; exit 0 |
| 1.4 | Mesmo comando com `--bag 120` | Fases ZFW/TOW/LW 🔴 FORA com "CG 48,2 in > limite traseiro 47,2 in a 880 kg (fase ZFW)" (e equivalentes para TOW/LW), sugestão em ciano "reduzir bagagem em 20 kg resolve limites e envelope" e exit code 2 |
| 1.5 | `uv run flyplan plan --aircraft LJ45 --from SBSP --to SBRJ --eobt 2026-12-29T12:00 --rules vfr --period day --pilot 80 --pax 75 --pax 70 --bag 30` | Bloco W&B do jato: momentos na casa de 10⁶ kg·in (ex.: vazio 5375×210 = 1.128.750) e fases OK entre CG 210,33–210,39 in contra limites 205,05–225,00 in; exit 0 |
| 1.6 | `uv run flyplan plan --aircraft C182T --from SBSP --to SBRJ --eobt 2026-12-29T12:00 --rules vfr --period day --pilot 80 --pax 75 --bag 10` | Bloco W&B reduzido ao aviso amarelo "cadastro sem braços/envelope de balanceamento — cheque de CG não avaliado"; plano conclui com exit 0 |

---

## 2. Página **Despachar** — bloco dentro dos limites

Preencha o formulário (aeronave `PR-ABC`, origem `SBSP`, destino `SBRJ`,
EOBT `2026-12-29T12:00`, VFR diurno) conforme cada caso.

| # | Entrada de carga | Resultado esperado |
|---|---|---|
| 2.1 | Piloto 80 / pax 75 / bagagem 20 | Após "Pesos previstos", subheader "Peso e balanceamento" com tabela de estações (Aeronave vazia, Piloto, Pax dianteiros (1), Bagagem, Combustível (decolagem)) e colunas peso/braço/momento |
| 2.2 | idem | Tabela de fases ZFW/TOW/LW com CGs 41,78 / 42,04 / 41,84 in, limites "Mín. dianteiro" ~36,6–37,6 in e "Máx. traseiro" 47,20 in, coluna Envelope 🟢 dentro nas três linhas |
| 2.3 | idem | Gráfico "Envelope de CG — ZFW / TOW / LW": polígono azul fechado e três pontos anotados dentro dele — ZFW verde, TOW vermelho, LW laranja (matplotlib). Em ambiente sem matplotlib, o mesmo título e conteúdo aparecem como gráfico altair: linha do polígono com marcadores e pontos por fase com legenda "Fase" (ZFW/TOW/LW). Um caption de erro em vez de gráfico em qualquer dos ambientes é ❌ |
| 2.4 | idem | Banner final verde "GO" (sem menção a balanceamento) e nenhuma caixa de erro/sugestão na seção |
| 2.5 | Piloto 80 / pax 75,70,65 (três linhas no campo de pax) | Estações "Pax dianteiros (1)" 75 kg e "Pax traseiros (2)" 135 kg no braço 73 in — a distribuição segue a capacidade dianteira (piloto + 1) |

## 3. Página **Despachar** — CG fora do envelope

| # | Entrada | Resultado esperado |
|---|---|---|
| 3.1 | Piloto 80 / sem pax / bagagem 120 | Tabela de fases com as três linhas 🔴 fora e mensagens de erro "• CG 48,2 in > limite traseiro 47,2 in a 880 kg (fase ZFW)" (idem TOW/LW) |
| 3.2 | idem | Caixa informativa "→ Sugestão: reduzir bagagem em 20 kg resolve limites e envelope" |
| 3.3 | idem | Banner final vermelho "NO-GO — …" incluindo o motivo de CG fora do envelope (o motivo entra na mesma lista dos limites de peso) |
| 3.4 | Piloto 80 / pax 75 / EXTRA 40 L / MTOW apertado não é configurável na UI — validar só o caminho de EXTRA via CLI (`--extra 40` em aeronave de referência) | Sugestão "retirar todo o EXTRA (40 L) resolve limites e envelope" aparece quando o EXTRA é o que estoura limite/envelope |

## 4. Página **Despachar** — cadastro sem balanceamento

| # | Aeronave | Resultado esperado |
|---|---|---|
| 4.1 | `C182T` (ficha sem braços/envelope), piloto 80 / pax 75 / bagagem 10 | Subheader "Peso e balanceamento" seguido de `st.warning` "⚠ cadastro sem braços/envelope de balanceamento — cheque de CG não avaliado"; sem tabelas de estações/fases e sem gráfico |
| 4.2 | idem | Banner final segue GO (o bloqueio de CG não se aplica a cadastro incompleto — o aviso é a saída contratada) |
| 4.3 | `PR-XYZ` (C172S com cadastro completo) | Comportamento idêntico ao caso 2.1–2.4 (gráfico e tabelas presentes) |

## 5. Limites de peso x envelope (distinção das causas)

| # | Entrada | Resultado esperado |
|---|---|---|
| 5.1 | `PR-ABC`, piloto 90 / pax 75,75,75 / bagagem 60 (ZFW acima do MZFW 1050 kg) | Seção W&B renderiza normalmente (CG pode estar OK), mas a tabela "Pesos previstos" mostra MZFW com margem negativa e o banner final é NO-GO citando "MZFW excedido em X kg"; quando a correção por bagagem/pax cabe, a sugestão correspondente aparece |
| 5.2 | `PR-XYZ`, carga pesada até aproximar MTOW 1157 kg | Coluna "Margem (kg)" do MTOW próxima de zero com plano ainda GO; gráfico do envelope permanece plotado |

## 6. Robustez da UI

| # | Cenário | Resultado esperado |
|---|---|---|
| 6.1 | Recarregar a página Despachar após cada caso | Seção W&B reaparece idêntica; dados estáticos offline |
| 6.2 | Campo de pax com linha vazia ou peso 0 | Erro de validação pré-existente do formulário (Módulo 1), antes da seção W&B — nenhuma exceção nova vinda do wb |
| 6.3 | Aeronave de ficha com envelope de menos de 3 vértices (editar manualmente uma cópia em `FLYPLAN_DATA_DIR` isolado, se quiser exercitar) | Sem crash: limites exibem "—" e o cheque trata como fora/sem dados, com mensagem clara |
| 6.4 | Rodar a UI em ambiente **sem** matplotlib (ex.: `uv run streamlit run dispatch/ui.py` em venv sincronizada só com o grupo padrão) | Seção W&B completa e, no lugar do gráfico matplotlib, o gráfico altair equivalente (mesmo título); nenhum caption "Gráfico do envelope indisponível" |

---

## Resumo do que validar com prioridade

1. Casos 2.1–2.4 (bloco completo com gráfico) e 3.1–3.3 (fora do envelope com
   sugestão e NO-GO consolidado) — cobrem o coração do módulo.
2. Caso 4.1 (SEM_ENVELOPE sem GO silencioso) e caso 5.1 (limite de peso distinto de CG
   fora, ambos convergindo para o banner NO-GO).
3. CLI 1.3–1.6 como régua de comparação numérica contra a UI.
