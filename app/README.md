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
uv run pytest            # testes unitarios (132 casos: dispatch, airports, weather, wb)
```

## Módulos

| Pacote         | Função                                                                     |
|----------------|----------------------------------------------------------------------------|
| `dispatch/`    | Cadastro de aeronave, entrada do voo, combustível mínimo RBAC 91, pesos previstos, cheque de equipamento IFR e calibração contra voo real. |
| `airports/`    | Base ROTAER (40 aeródromos, ciclo AIRAC), checagem de pista (comprimento, PCN, largura) e alternativas IFR por equipamento. |
| `weather/`     | METAR/TAF de protótipo com decodificação em claro, GO/NO-GO VFR por classe de espaço aéreo e turno, e viabilidade de aproximação IFR por procedimento e categoria. |
| `wb/`          | Peso e balanceamento: estações com braços, CG nas fases ZFW/TOW/LW, envelope como polígono peso×CG e sugestões de correção (EXTRA > bagagem > remanejar pax > reduzir pax). |

Próximo módulo previsto (Fase 1): `fpl` (plano de voo ICAO texto).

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
EXTRA destacado e total a decolar em L/kg, tabela de pesos previstos ZFW/TOW/LW com
status contra MTOW/MLW/MZFW, e bloco Meteorologia (Módulo 3) conforme a regra do voo.

Códigos de saída do `plan`:

| Código | Motivo                                                        |
|--------|---------------------------------------------------------------|
| 0      | GO                                                            |
| 1      | aeronave inexistente ou capacidade de combustível excedida    |
| 2      | peso excedido (MTOW/MLW/MZFW) ou CG fora do envelope          |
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

### Meteorologia (Módulo 3)

Dados de protótipo em `app/data/weather/` (METAR, TAF e mínimos IAP por
aeródromo/procedimento/categoria); sem chamadas de rede.

```bash
uv run flyplan weather metar SBSP          # METAR raw + decodificação em claro
uv run flyplan weather taf SBPA             # TAF com grupos TEMPO/BECMG/PROB decodificados
uv run flyplan weather check --aircraft PR-ABC --from SBSP --to SBRJ \
  --eobt 2026-12-29T12:00 --rules vfr --period day
uv run flyplan weather check --aircraft PR-ABC --from SBSP --to SBKP \
  --eobt 2026-12-29T12:00 --rules ifr --period day
```

O `flyplan plan` e a página Despachar do Streamlit exibem o bloco Meteorologia
(METAR do destino, GO/NO-GO VFR ou tabela de aproximações IFR) sobre os mesmos
dados. Detalhes e pendências: `docs/weather/weather-implementacao.md`; plano de
testes manuais da UI: `docs/weather/weather-testes-manuais.md`.

### Peso e balanceamento (Módulo 4)

Braços por estação e envelope de CG (polígono peso×CG) vivem no cadastro da aeronave
(`arms`/`cg_envelope`, em polegadas); fichas de amostra preenchidas: C172S, PR-ABC,
PR-XYZ, BE58, B350, LJ45 e CJ3. Fichas sem cadastro exibem `SEM_ENVELOPE` com aviso.

```bash
uv run flyplan aircraft show PR-ABC     # braços e envelope cadastrados
uv run flyplan plan --aircraft PR-ABC --from SBSP --to SBRJ \
  --eobt 2026-12-29T12:00 --rules vfr --period day --pilot 80 --pax 75 --bag 20
```

O `flyplan plan` exibe o bloco "Peso e balanceamento" (estações, CG de ZFW/TOW/LW
contra os limites do envelope) e retorna exit code 2 quando o CG sai do envelope, com
sugestões de correção na ordem EXTRA > bagagem > remanejar pax > reduzir pax. A página
Despachar do Streamlit plota o envelope com os pontos ZFW/TOW/LW. Detalhes:
`docs/wb/wb-implementacao.md`; testes manuais: `docs/wb/wb-testes-manuais.md`.

## Testes

`app/tests/<modulo>/` — os testes do módulo `dispatch` cobrem validações de modelo, regras
de combustível RBAC 91 (30/45 min, alternativa, contingência 10%), pesos e limites,
geometria contra pares conhecidos, equipamento mínimo IFR, cadastro guiado via CLI e
calibração. Os módulos `airports` (ROTAER, checagem de pista, alternativas), `weather`
(parsers METAR/TAF, GO/NO-GO VFR, viabilidade IAP, tabela de mínimos real) e `wb`
(envelope de CG, CG por fase, sugestões de correção, fichas reais de amostra) têm
suites próprias espelhadas na mesma estrutura. Testes de integração/e2e futuros devem ser
marcados com `@pytest.mark.integration` para ficarem fora do CI de PR.
