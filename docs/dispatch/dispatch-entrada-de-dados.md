# Módulo 1 — Entrada de Dados do Voo e Combustível Mínimo Automático

Projeto: fly_plan (EFB Brasil)
Fase: 1 (Módulo 1 de 10)
Status: implementado (passos 1 a 8 do plano abaixo); pendente revisão de números contra voos reais
Stack decidida: Python 3.12+ gerenciado com `uv`

## 1. Objetivo do módulo

O piloto informa a aeronave (por matrícula, já cadastrada), origem, destino, data/EOBT,
VFR ou IFR, diurno/noturno, pax com pesos e bagagem. O sistema responde:

- combustível mínimo RBAC 91 em L e kg, com autonomia hh:mm e quebra por fase;
- pesos ZFW/TOW/LW previstos, que alimentarão W&B (Módulo 6) e GO/NO-GO (Fase 1).

O piloto **não** informa combustível e **não** informa alternativa. A única entrada de
combustível é o EXTRA, opcional, somado por cima do mínimo.

## 2. Escopo dentro do módulo

Entradas:
1. Cadastro de aeronave por matrícula (CRUD local, JSON/SQLite):
   - modelo, categoria de mínimos A/B/C/D;
   - Vs, Vx, Vy, Vref, V1/Vr/V2, Vyse;
   - teto de serviço e teto monomotor (bimotor);
   - razão de subida;
   - consumo por fase: táxi, subida, cruzeiro, descida, espera (L/h);
   - TAS de cruzeiro, tempo estimado de subida e descida, distância de subida/descida;
   - MTOW, MLW, MZFW, peso vazio + braço/momento, capacidade utilizável de combustível + braço;
   - envelope de CG dianteiro/traseiro (tabela peso x braço) — usado plenamente no Módulo 6, aqui só armazenamos;
   - equipamentos e sensores (GNSS, Baro-VNAV, DME etc.) — usado pelo cheque de mínimos IFR da Fase 1.
2. Entrada do voo: ICAO origem, ICAO destino, data + EOBT (UTC), VFR/IFR, diurno/noturno, pax + pesos, bagagem, EXTRA de combustível (opcional).

Saídas:
- Distância great-circle origem-destino (NM) e EET preliminar (hh:mm);
- Combustível mínimo total (L e kg) com quebra: táxi + subida + cruzeiro + descida + [alternativa] + reserva final + contingência 10%;
- Autonomia total hh:mm;
- Pesos: decolagem estimado, pouso estimado, zero combustível; flag estoura MTOW/MLW/MZFW (detalhe do CG fica para o Módulo 6).

Fora do escopo deste módulo (fica no resto da Fase 1):
- sugestão automática de alternativa (Módulo 2 precisa da base ROTAER);
- meteo e GO/NO-GO (Módulo 3);
- FPL texto (Módulo 10);
- W&B gráfico completo (Módulo 6).

Exceção de escopo mínima: para combustível IFR (destino + alternativa + 45 min), o módulo
aceita que a alternativa seja informada manualmente nesta iteração, e calcula o bloqueio
dela por great-circle. Quando o Módulo 2 entregar a base de aeródromos, a alternativa passa
a vir da sugestão automática e a entrada manual é removida.

## 3. Regras de cálculo (RBAC 91)

### 3.1 Reserva final

- VFR diurno: 30 min de cruzeiro;
- VFR noturno: 45 min de cruzeiro;
- IFR: 45 min de cruzeiro (somado após o trecho da alternativa).

### 3.2 Trecho principal

- distância GC = haversine origem-destino;
- distância de cruzeiro = distância GC − distância de subida − distância de descida (mínimo 0);
- t_subida e t_descida vêm do cadastro da aeronave; t_cruzeiro = distância de cruzeiro / TAS;
- combustível por fase = consumo da fase (L/h) × tempo da fase;
- táxi = consumo de táxi × tempo de táxi padrão (8 min, configurável por aeródromo depois).

### 3.3 Trecho alternativa (IFR, ou VFR quando houver alternativa)

- distância GC destino-alternativa;
- mesmo modelo simplificado: subida + cruzeiro + descida com os mesmos parâmetros do cadastro;
- acrescido da reserva final de 45 min.

### 3.4 Contingência e total

- contingência = 10% do consumo do trecho principal (táxi até descida);
- mínimo total = táxi + subida + cruzeiro + descida + alternativa (se aplicável) + reserva final + contingência;
- total a decolar = mínimo + EXTRA (informado pelo piloto);
- reportar sempre em L e kg (densidade configurável, default 0,72 kg/L Jet A / 0,71 kg/L AVGAS por tipo de motor no cadastro).

### 3.5 Autonomia

- autonomia = (total a decolar − táxi) / consumo de cruzeiro, reportada em hh:mm;
- valor que depois vai para o campo de autonomia do FPL.

## 4. Estrutura do projeto (uv)

Codigo vive em `app/` na raiz do repositorio, separado por modulo. Arquivos de
ambiente/dependencias ficam na raiz de `app/` (`pyproject.toml`, `.python-version`,
`uv.lock`, `.venv`). Cada modulo e um pacote Python proprio (`dispatch`, depois `modulo2`,
...) e seus testes ficam espelhados em `app/tests/modulo<N>/`.

```
app/
  pyproject.toml          # uv: deps pydantic, typer, rich; grupo dev: pytest
  .python-version         # 3.12
  dispatch/
    __init__.py
    models/
      aircraft.py         # Aircraft, FuelProfile, WeightLimits, validacoes
      flight.py           # Flight (entrada do piloto), validacao de ICAO
    services/
      geometry.py         # haversine / great-circle em NM
      units.py            # L<->kg, hh:mm
      airports.py         # seed minima de coordenadas (substituida por ROTAER no Modulo 2)
      fuel.py             # FuelPlanner, FuelPlan, LegFuel
      weights.py          # ZFW/TOW/LW previstos + flags MTOW/MLW/MZFW
    storage/
      repo.py             # AircraftRepository: JSON por matricula
    cli.py                # typer: flyplan aircraft seed/list/show | flyplan plan
  data/
    aircraft/             # cadastro persistido, ex.: PR-ABC.json (C172 referencia)
  tests/
    dispatch/              # test_models, test_geometry, test_fuel, test_weights, test_cli
```

Comandos: `uv sync`, `uv run pytest`, `uv run flyplan plan --aircraft PR-ABC --from SBSP
--to SBRJ --eobt ... --rules vfr --period day --pilot 80 --pax 75 --bag 10`.

Bibliotecas: `pydantic` (modelos e validacao), `typer` + `rich` (CLI interativa primeiro;
web/UI so na Fase 2), `pytest`. Depois, na meteo: `httpx` + `metar-taf-parser`.

## 5. Passo a passo (status da implementação)

1. [x] Scaffold `app/` com `uv`: `pyproject.toml`, Python 3.12 travado, pacote `dispatch`,
   testes em `tests/dispatch/`. `uv run pytest` verde.
2. [x] Modelo de aeronave com validações (MTOW > vazio, MLW/MZFW coerentes, Vy > Vs,
   categoria A-D, consumo por fase).
3. [x] Cadastro persistido em `app/data/aircraft/<matricula>.json` + CLI `flyplan aircraft
   seed/list/show/add`, sendo `add` um formulário guiado com unidades explícitas,
   validação pydantic na saída e confirmação de sobrescrita; aeronave de referência
   PR-ABC (C172) semeada. O diretório do cadastro pode ser sobrescrito com a variável
   de ambiente `FLYPLAN_DATA_DIR`, permitindo CLI e testes contra cadastro isolado.
4. [x] Modelo de voo com validação de ICAO, EOBT, pax/pesos e EXTRA default 0.
5. [x] Geometria great-circle (haversine em NM) com testes contra pares conhecidos.
6. [x] Planejador de combustível: reserva 30/45 min por turno/regra, bloqueio por fase,
   trecho de alternativa sem taxi, contingência 10% do trecho principal.
7. [x] Pesos preliminares ZFW/TOW/LW com flags MTOW/MLW/MZFW e margem em kg, mais o cheque
   de capacidade utilizável de combustível.
8. [x] CLI `flyplan plan` com saída rich: distância, EET, autonomia, tabela de combustível
   por fase, EXTRA destacado e tabela de pesos.
8b. [x] Cheque de equipamento mínimo IFR (`services/equipment.py`): lista base GNSS/VOR
   com comparação case-insensitive; `flyplan plan --rules ifr` bloqueia o despacho com
   motivo claro e código de saída 3 quando falta item.
9. [~] Calibração contra voos reais: ferramenta entregue (`flyplan calibrate` +
   `docs/dispatch/dispatch-calibracao.md` com coleta, tolerâncias ±10%/±5 min e ordem de
   ajuste do cadastro). Falta preencher com os dados reais de 2-3 voos do operador.
10. [x] Fechar módulo: README de uso em `app/` com exemplos.

## 6. Critérios de aceite do módulo

- Cadastrar aeronave por matrícula uma vez e reutilizar em todos os voos;
- Voo VFR diurno retorna mínimo = trecho + 30 min de reserva;
- Voo VFR noturno retorna trecho + 45 min;
- Voo IFR retorna trecho + trecho alternativa + 45 min + contingência 10%;
- EXTRA aparece destacado e separado do mínimo, nunca somado às margens;
- Autonomia hh:mm coerente com o total embarcado;
- Se o total a decolar estourar MTOW/MLW/MZFW, sair flag vermelha com o excesso em kg
  (a correção "tirar EXTRA > tirar bagagem > remanejar pax > reduzir pax" entra junto com
  o W&B do Módulo 6);
- Tudo roda offline, sem chamadas de rede.

## 7. Riscos e mitigações

- Dados de performance dependem de preenchimento manual correto. Mitigação: formulário
  guiado com unidades explícitas e validações cruzadas (ex: Vy > Vs).
- EET por great-circle ignora vento e rota real. Mitigação: aceitável na Fase 1 conforme
  PRD; margem absorvida pela contingência de 10%; vento e rota real entram na Fase 2.
- Densidade do combustível varia com temperatura. Mitigação: densidade configurável por
  aeronave/tipo de motor, default conservador.

## 8. Continuação da Fase 1 após este módulo

Ordem sugerida:
1. Base ROTAER mínima (aeródromos, lat/lon, LDA, PCN/largura) + sugestão automática de
   alternativa (raio 100 NM pistão / 200 NM turboélice e jato) — fecha o ciclo "piloto não
   informa alternativa" e elimina a entrada manual.
2. Meteo: METAR mais próximo + TAF do EOBT (REDEMET), parsing com `metar-taf-parser`,
   GO/NO-GO VFR por classe e turno.
3. Mínimos IFR por procedimento: tabela curada por IAC + cruzamento com TAF/equipamento.
4. W&B completo com envelope e sugestões de correção.
5. Gerador de FPL ICAO texto pronto para AISWEB, fechando os critérios de aceite da Fase 1.
