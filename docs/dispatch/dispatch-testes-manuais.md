# Testes Manuais — Módulo 1 (dispatch)

Documento para validação do app como usuário final. Cada caso descreve o que preencher
no formulário e o que o resultado correto deve mostrar. Execute pelo Streamlit
(`uv run streamlit run dispatch/ui.py`) ou pela CLI (`uv run flyplan plan ...`).

**Aeródromos disponíveis nesta fase** (base completa chega no Módulo 2):

| ICAO | Nome |
|---|---|
| SBSP | Congonhas, São Paulo |
| SBKP | Viracopos, Campinas |
| SBGR | Guarulhos, São Paulo |
| SBRJ | Santos Dumont, Rio de Janeiro |
| SBGL | Galeão, Rio de Janeiro |
| SBCF | Confins, Belo Horizonte |
| SBRP | Ribeirão Preto |
| SBPS | Porto Seguro |
| SBUL | Uberlândia |
| SBFI | Foz do Iguaçu |

---

## Caso 1 — VFR diurno simples (C172S, Congonhas → Santos Dumont)

Voo de instrução ou passeio curto. Resultado esperado: GO, reserva de 30 min, sem
contingência, sem alternativa.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | C172S |
| Origem | SBSP |
| Destino | SBRJ |
| EOBT (UTC) | 2026-12-16T13:00 |
| Regra | vfr |
| Turno | day |
| Alternativa | *(deixar em branco)* |
| Piloto (kg) | 80 |
| Pax (kg, um por linha) | 75 |
| Bagagem (kg) | 10 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- Distância: ~197 NM
- EET: ~01:36
- Combustível: linha "Contingencia 10%" **não aparece**
- Reserva final: 30 min
- Mínimo ≈ táxi + subida + cruzeiro + descida + reserva 30 min
- Pesos: GO (C172S com 80+75+10 kg está abaixo do MTOW de 1157 kg)
- Status final: **GO**

**CLI equivalente:**
```bash
uv run flyplan plan --aircraft C172S --from SBSP --to SBRJ \
  --eobt 2026-12-16T13:00 --rules vfr --period day \
  --pilot 80 --pax 75 --bag 10
```

---

## Caso 2 — VFR noturno (SR22, Campinas → Ribeirão Preto)

Voo noturno exige 45 min de reserva. Resultado esperado: GO, reserva de 45 min.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | SR22 |
| Origem | SBKP |
| Destino | SBRP |
| EOBT (UTC) | 2026-12-16T23:00 |
| Regra | vfr |
| Turno | night |
| Alternativa | *(deixar em branco)* |
| Piloto (kg) | 85 |
| Pax (kg) | 80 |
| Bagagem (kg) | 15 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- Distância: ~112 NM
- Reserva final: **45 min** (noturno)
- Linha "Contingencia 10%" **não aparece**
- Status final: **GO**

**CLI equivalente:**
```bash
uv run flyplan plan --aircraft SR22 --from SBKP --to SBRP \
  --eobt 2026-12-16T23:00 --rules vfr --period night \
  --pilot 85 --pax 80 --bag 15
```

---

## Caso 3 — IFR com alternativa (Baron 58, Guarulhos → Confins, alternativa Uberlândia)

Voo IFR bimotor. Resultado esperado: GO, trecho de alternativa exibido, reserva 45 min,
contingência 10% aparece.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | BE58 |
| Origem | SBGR |
| Destino | SBCF |
| EOBT (UTC) | 2026-12-17T10:00 |
| Regra | ifr |
| Turno | day |
| Alternativa | SBUL |
| Piloto (kg) | 85 |
| Pax (kg, um por linha) | 80 |
| Bagagem (kg) | 20 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- Distância SBGR→SBCF: ~290 NM
- Linha **"Alternativa (ar)"** presente na tabela de combustível
- Linha **"Contingencia 10%"** presente (IFR)
- Reserva final: 45 min
- Status final: **GO**

**CLI equivalente:**
```bash
uv run flyplan plan --aircraft BE58 --from SBGR --to SBCF \
  --eobt 2026-12-17T10:00 --rules ifr --period day \
  --alternate SBUL --pilot 85 --pax 80 --bag 20
```

---

## Caso 4 — IFR sem alternativa (deve bloquear)

Verificar que o app rejeita voo IFR sem alternativa.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | BE58 |
| Origem | SBGR |
| Destino | SBCF |
| EOBT (UTC) | 2026-12-17T10:00 |
| Regra | ifr |
| Turno | day |
| Alternativa | *(deixar em branco)* |
| Piloto (kg) | 85 |
| Pax (kg) | 80 |
| Bagagem (kg) | 20 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- Mensagem de erro: *"voo IFR exige aeródromo de alternativa"*
- Status final: **NO-GO**

---

## Caso 5 — IFR sem equipamento mínimo (deve bloquear)

Verificar o cheque de equipamento IFR. O Cherokee (P28C) foi cadastrado apenas com `VOR`,
sem `GNSS`.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | P28C |
| Origem | SBSP |
| Destino | SBRJ |
| EOBT (UTC) | 2026-12-16T14:00 |
| Regra | ifr |
| Turno | day |
| Alternativa | SBGR |
| Piloto (kg) | 80 |
| Pax (kg) | *(vazio)* |
| Bagagem (kg) | 5 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- Mensagem: *"equipamento mínimo IFR faltante: GNSS"*
- Status final: **NO-GO**

---

## Caso 6 — MTOW excedido (deve bloquear)

Cessna 152 é a aeronave mais leve (MTOW 757 kg, peso vazio 500 kg). A margem útil para
carga + combustível é de apenas 257 kg. Com piloto pesado, pax e bagagem acima dessa
margem o TOW estoura.

> **Como calcular manualmente:** peso vazio (500) + piloto (110) + pax (95) + bagagem (40)
> = ZFW de 745 kg. Somando o combustível mínimo (~15 kg para SBSP→SBKP) o TOW chega a
> ~760 kg — acima do MTOW de 757 kg.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | C152 |
| Origem | SBSP |
| Destino | SBKP |
| EOBT (UTC) | 2026-12-16T13:00 |
| Regra | vfr |
| Turno | day |
| Alternativa | *(deixar em branco)* |
| Piloto (kg) | 110 |
| Pax (kg) | 95 |
| Bagagem (kg) | 40 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- ZFW = 500 + 110 + 95 + 40 = 745 kg → já perto do MTOW (757 kg)
- TOW = ZFW + combustível mínimo → estoura MTOW
- Tabela de pesos mostra **MTOW excedido** com margem negativa
- Status final: **NO-GO**

**CLI equivalente:**
```bash
uv run flyplan plan --aircraft C152 --from SBSP --to SBKP \
  --eobt 2026-12-16T13:00 --rules vfr --period day \
  --pilot 110 --pax 95 --bag 40
```

---

## Caso 7 — Turboélice IFR longa distância (King Air B200, Guarulhos → Porto Seguro)

Voo típico executivo IFR. Verificar que o cálculo de consumo turboélice (Jet-A1,
densidade 0,80 kg/L) está correto e o total a decolar está dentro da capacidade (2458 L).

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | BE20 |
| Origem | SBGR |
| Destino | SBPS |
| EOBT (UTC) | 2026-12-17T08:00 |
| Regra | ifr |
| Turno | day |
| Alternativa | SBGL |
| Piloto (kg) | 85 |
| Pax (kg, um por linha) | 80 (repita para 4 pax) |
| Bagagem (kg) | 60 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- Distância SBGR→SBPS: ~720 NM
- Trecho de alternativa (SBPS→SBGL) presente
- Total a decolar em kg usa densidade 0,80 kg/L
- Status final: **GO** (a capacidade é 2458 L — folgada para este trecho)

**CLI equivalente:**
```bash
uv run flyplan plan --aircraft BE20 --from SBGR --to SBPS \
  --eobt 2026-12-17T08:00 --rules ifr --period day \
  --alternate SBGL --pilot 85 --pax 80 --pax 80 --pax 80 --pax 80 --bag 60
```

---

## Caso 8 — Jato leve IFR (Phenom 300E, Congonhas → Foz do Iguaçu)

Voo jato com alternativa em Campinas. Verificar bloqueio por fase e autonomia longa.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | E55P |
| Origem | SBSP |
| Destino | SBFI |
| EOBT (UTC) | 2026-12-17T09:00 |
| Regra | ifr |
| Turno | day |
| Alternativa | SBKP |
| Piloto (kg) | 85 |
| Pax (kg, um por linha) | 80 |
| Bagagem (kg) | 20 |
| EXTRA (L) | 0 |

**Resultado esperado:**

- Distância SBSP→SBFI: ~610 NM
- Combustível em Jet-A1 (densidade 0,80 kg/L)
- Contingência 10% presente (IFR)
- Total a decolar bem abaixo da capacidade (2850 L)
- Status final: **GO**

---

## Caso 9 — Aeródromo fora da base (deve informar erro claro)

Verificar a mensagem de erro quando o aeródromo não está na base local.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | C172S |
| Origem | SBSP |
| Destino | SBVT *(Vitória — fora da base atual)* |
| EOBT (UTC) | 2026-12-16T13:00 |
| Regra | vfr |
| Turno | day |
| Alternativa | *(vazio)* |
| Piloto (kg) | 80 |

**Resultado esperado:**

- Mensagem: *"aeródromo SBVT não consta na base local; base completa (ROTAER) chega no Módulo 2"*
- Nenhum cálculo exibido

---

## Caso 10 — EXTRA de combustível destacado

Verificar que o EXTRA aparece separado do mínimo e não inflaciona a reserva.

**Formulário:**

| Campo | Valor |
|---|---|
| Aeronave | C172S |
| Origem | SBSP |
| Destino | SBKP |
| EOBT (UTC) | 2026-12-16T14:00 |
| Regra | vfr |
| Turno | day |
| Alternativa | *(vazio)* |
| Piloto (kg) | 80 |
| Pax (kg) | *(vazio)* |
| Bagagem (kg) | 0 |
| EXTRA (L) | 20 |

**Resultado esperado:**

- Linha **"EXTRA (piloto)"** aparece separada, abaixo do Mínimo
- "Total a decolar" = Mínimo + 20 L
- A autonomia aumenta em relação ao mesmo voo sem EXTRA
- Status final: **GO**

---

## O que registrar em cada teste

Para cada caso executado, anote:

| Campo | O que registrar |
|---|---|
| Data/hora | Momento do teste |
| Resultado obtido | GO / NO-GO / erro |
| Distância (NM) | Valor exibido |
| EET | Valor exibido |
| Mínimo (L) | Valor exibido |
| Total a decolar (L) | Valor exibido |
| Divergência | Se o resultado diferiu do esperado, descreva |

Se o resultado divergir do esperado, anote o valor obtido e abra um item de ajuste antes
de avançar para o Módulo 2.
