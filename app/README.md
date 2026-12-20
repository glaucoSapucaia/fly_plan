# fly_plan — app/

Código do EFB Brasil, separado por módulo de domínio. Cada módulo é um pacote Python
próprio dentro de `app/`, com testes espelhados em `app/tests/<modulo>/`. Os arquivos de
ambiente e dependências (`pyproject.toml`, `.python-version`, `uv.lock`, `.venv`) ficam
nesta raiz de `app/`.

## Setup

Requisitos: `uv` (https://docs.astral.sh/uv/). Python 3.12 é resolvido automaticamente
conforme `app/.python-version`.

```bash
cd app
uv sync
uv run pytest            # testes unitarios (29 casos)
```

## Módulos

| Pacote         | Função                                                                     |
|----------------|----------------------------------------------------------------------------|
| `dispatch/`    | Cadastro de aeronave, entrada do voo, combustível mínimo RBAC 91, pesos previstos, cheque de equipamento IFR e calibração contra voo real. |

Próximos módulos previstos (Fase 1): `airports` (base ROTAER + sugestão automática de
alternativa), `weather` (METAR/TAF + GO/NO-GO), `wb` (peso e balanceamento completo),
`fpl` (plano de voo ICAO texto).

## CLI `flyplan`

### Cadastro de aeronave

```bash
uv run flyplan aircraft add            # formulário guiado, unidades explícitas
uv run flyplan aircraft seed          # grava a aeronave de referência PR-ABC (C172)
uv run flyplan aircraft list
uv run flyplan aircraft show PR-ABC
```

O cadastro persiste em JSON, um arquivo por matrícula, em `app/data/aircraft/`. O
diretório pode ser sobrescrito com a variável `FLYPLAN_DATA_DIR` (útil para testes e
ambientes isolados).

Campos essenciais do cadastro (mesmas perguntas do `add`): categoria de mínimos A-D,
velocidades, consumo por fase em L/h, TAS de cruzeiro, tempos/distâncias de subida e
descida, pesos vazio/MTOW/MLW/MZFW, capacidade utilizável e equipamentos (ex.: GNSS, VOR,
DME, Baro-VNAV).

### Despacho

```bash
uv run flyplan plan --aircraft PR-ABC --from SBSP --to SBRJ --eobt 2026-12-11T12:00 \
  --rules vfr --period day --pilot 80 --pax 75 --bag 10

uv run flyplan plan --aircraft PR-ABC --from SBSP --to SBKP --eobt 2026-12-11T12:00 \
  --rules ifr --period day --alternate SBGR --pilot 80 --extra 10
```

Saída: cabeçalho do voo (distância great-circle, EET, autonomia), tabela de combustível
por fase com reserva final (30/45 min conforme turno/regra), contingência de 10%, mínimo,
EXTRA destacado e total a decolar em L/kg, e tabela de pesos previstos ZFW/TOW/LW com
status contra MTOW/MLW/MZFW.

Códigos de saída do `plan`:

| Código | Motivo                                                        |
|--------|---------------------------------------------------------------|
| 0      | GO                                                            |
| 1      | aeronave inexistente ou capacidade de combustível excedida    |
| 2      | peso excedido (MTOW/MLW/MZFW)                                |
| 3      | NO-GO IFR por equipamento mínimo faltante                     |

Hoje a alternativa do IFR é entrada manual (`--alternate`); a sugestão automática chega
com o módulo `airports`.

### Calibração contra voo real

```bash
uv run flyplan calibrate --aircraft PR-ABC --from SBSP --to SBRJ \
  --eobt 2026-12-11T12:00 --rules vfr --period day --pilot 80 \
  --observed-fuel 78 --observed-eet 02:05
```

Compara planejado x observado (combustível total a decolar e EET) e falha com código 4
se os desvios excederem ±10% de combustível ou ±5 min de EET. O passo a passo de coleta e
ajuste está em `docs/dispatch/dispatch-calibracao.md`.

## Testes

`app/tests/<modulo>/` — os testes do módulo `dispatch` cobrem validações de modelo, regras
de combustível RBAC 91 (30/45 min, alternativa, contingência 10%), pesos e limites,
geometria contra pares conhecidos, equipamento mínimo IFR, cadastro guiado via CLI e
calibração. Testes de integração/e2e futuros devem ser marcados com
`@pytest.mark.integration` para ficarem fora do CI de PR.
