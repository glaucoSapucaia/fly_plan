# Módulo 1 (`dispatch`) — Ajustes Round 3

Data: 2026-12-16  
Origem: feedback do cliente (WhatsApp 14/12/2026 + arquivos `feedback_cliente/`)  
Testes: `uv run pytest` em `app/` — 35/35 verdes

---

## 1. Correção da regra de contingência (RBAC 91)

### Problema

O app calculava e exibia uma parcela de "Contingência 10%" em **todos** os voos, incluindo
VFR. O cliente identificou que isso está errado: o RBAC 91 **não exige contingência** para
aviação geral. A reserva de contingência de 10% é exigência do RBAC 121/135, que rege
operações comerciais regulares.

Referência normativa: RBAC 91.151 (VFR) e RBAC 91.167 (IFR) não preveem contingência.
A parcela existe no RBAC 121 e RBAC 135.

### Correção

**`app/dispatch/services/fuel.py`** — `FuelPlanner.plan()`:

```python
# Antes
contingency_l = 0.10 * main.total_l

# Depois
contingency_l = 0.10 * main.total_l if self.flight.rules == "ifr" else 0.0
```

> Nota: a contingência IFR foi mantida por ora como margem conservadora para aviação geral
> IFR. O cliente sinalizou que pode ser zerada também (pois o RBAC 91 não a exige nem para
> IFR), mas preferiu aguardar validação com voos reais antes de remover. Se for confirmado
> que deve ser zero, basta trocar a condição por `contingency_l = 0.0` sempre.

**`app/dispatch/cli.py`** — tabela de combustível no `plan`:

```python
# A linha só é adicionada quando o voo é IFR
if flight.rules == "ifr":
    fuel_table.add_row("Contingencia 10%", f"{fuel_plan.contingency_l:.1f}")
```

No VFR a tabela fica: Táxi → Subida → Cruzeiro → Descida → Reserva final → **Mínimo** →
(EXTRA se houver) → Total a decolar.

### Testes atualizados

**`app/tests/dispatch/test_fuel.py`**:

- `test_vfr_day_is_leg_plus_30min`: verifica `contingency_l == 0.0` e
  `minimum_l == main.total_l + reserve_l`.
- `test_vfr_night_reserve_is_45min`: verifica `contingency_l == 0.0`.
- `test_ifr_includes_alternate_and_45min`: mantém a verificação do mínimo com
  contingência no cálculo IFR.

---

## 2. Cadastro das 8 aeronaves prioritárias

O cliente enviou o arquivo `_Modelo_Desig._ICAO_Cat._Mínimos_Vs_kt_Vx_kt_.xlsx` com
dados de 8 aeronaves preenchidos como exemplo, extraídos de AFM/POH + TCDS ANAC/FAA.

Os 8 JSONs foram criados em `app/data/aircraft/`. Os campos base vêm diretamente da
planilha; os parâmetros de consumo por fase e de trecho (que a planilha não cobre) foram
derivados de POH/AFM de referência de cada modelo.

| Arquivo | Modelo | Desig. ICAO | Categoria | Motor |
|---|---|---|---|---|
| `C172S.json` | Cessna 172S Skyhawk SP | C172 | A | pistão |
| `P28A.json` | Piper PA-28-181 Archer III | P28A | A | pistão |
| `SR22T.json` | Cirrus SR22T | SR22 | A | pistão |
| `PA34.json` | Piper PA-34-220T Seneca V | PA34 | B | pistão bimotor |
| `BE58.json` | Beechcraft Baron 58 | BE58 | B | pistão bimotor |
| `BE20.json` | Beechcraft King Air B200 | BE20 | B | turboélice |
| `PC12.json` | Pilatus PC-12/47E | PC12 | B | turboélice |
| `E55P.json` | Embraer Phenom 300E | E55P | B | jato |

### Campos vindos da planilha do cliente

Vs, Vx, Vy, Vref, V1/Vr/V2, Vyse, teto de serviço, teto OEI, MTOW, MLW, peso vazio,
capacidade total de combustível, consumo de cruzeiro 75%.

### Campos derivados de POH/AFM

Consumo de táxi, subida, descida e espera (L/h); TAS de cruzeiro; tempos e distâncias de
subida/descida; MZFW (calculado a partir de MTOW e payload típico quando não constava na
planilha); densidade do combustível (0,71 kg/L AVGAS para pistão, 0,80 kg/L Jet-A1 para
turboélice e jato).

Esses parâmetros de fase são estimativas conservadoras de referência. **Cada aeronave
deve ser calibrada com 2–3 voos reais** usando `flyplan calibrate`, conforme o processo
documentado em `dispatch-calibracao.md`.

Os 17 modelos restantes foram cadastrados na mesma sessão, totalizando **34 aeronaves** em `app/data/aircraft/` (mais a PR-ABC de referência = 35 JSONs):

| Arquivo | Modelo | Desig. ICAO | Cat. | Motor |
|---|---|---|---|---|
| `C152.json` | Cessna 152 | C152 | A | pistão |
| `P28T.json` | Piper PA-28-201T Arrow IV | P28T | A | pistão |
| `P28C.json` | Piper PA-28-140 Cherokee | P28C | A | pistão |
| `C182T.json` | Cessna 182T Skylane | C182 | A | pistão |
| `C210N.json` | Cessna 210N Centurion | C210 | A | pistão |
| `PA32.json` | Piper PA-32-301 Saratoga II HP | P32R | A | pistão |
| `A36.json` | Beechcraft Bonanza A36 | BE36 | A | pistão |
| `SR22.json` | Cirrus SR22 | SR22 | A | pistão |
| `DA40.json` | Diamond DA40 NG | DA40 | A | pistão (diesel) |
| `PA31.json` | Piper PA-31-350 Navajo Chieftain | PA31 | B | pistão bimotor |
| `C310R.json` | Cessna 310R | C310 | B | pistão bimotor |
| `C402C.json` | Cessna 402C | C402 | B | pistão bimotor |
| `DA62.json` | Diamond DA62 | DA62 | B | pistão bimotor (diesel) |
| `C208B.json` | Cessna 208B Grand Caravan EX | C208 | A | turboélice |
| `C90GT.json` | Beechcraft King Air C90GTx | BE9L | B | turboélice |
| `B350.json` | Beechcraft King Air 350 | B350 | B | turboélice |
| `TBM9.json` | Daher TBM 930 | TBM9 | B | turboélice |
| `M500.json` | Piper M500 | M500 | B | turboélice |
| `M600.json` | Piper M600 SLS | M600 | B | turboélice |
| `EMB121.json` | Embraer EMB-121 Xingu | E121 | B | turboélice bimotor |
| `E50P.json` | Embraer Phenom 100EV | E50P | A | jato |
| `CJ3.json` | Cessna Citation CJ3+ | C55B | B | jato |
| `PRM1.json` | Beechcraft Premier I | PRM1 | B | jato |
| `LJ45.json` | Learjet 45XR | LJ45 | C | jato |
| `PC24.json` | Pilatus PC-24 | PC24 | B | jato |
| `HA420.json` | HondaJet HA-420 | HA4T | A | jato |

Todos os 35 JSONs (incluindo PR-ABC) foram validados pelo modelo Pydantic sem erros.

---

## 3. Estado do módulo após este round

- **`uv run pytest`**: 35/35 verdes.
- Regra de combustível VFR corrigida conforme RBAC 91.
- Cadastro inicial de aeronaves representativas dos principais segmentos (monomotor pistão
  VFR, bimotor pistão IFR, turboélice, jato leve).
- Módulo pronto para uso e calibração com voos reais.

---

## 4. Próximo passo: Módulo 2 (`airports`)

Conforme o plano original em `dispatch-implementacao.md`:

- Base ROTAER mínima: lat/lon, LDA, PCN/largura, IAP disponível.
- Sugestão automática de alternativa por raio (100 NM pistão / 200 NM turboélice e jato).
- Elimina a entrada manual de `--alternate` no IFR.
- Expande a cobertura de aeródromos além dos 10 seeds atuais em `airports.py`.
