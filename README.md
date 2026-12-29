# fly_plan

EFB Brasil — planejamento de voo para aviação geral brasileira, VFR e IFR, padrão DECEA/ANAC.

## Layout

- `docs/` — planos e especificações por módulo:
  - `docs/dispatch/dispatch-entrada-de-dados.md` — especificação do módulo de despacho (Fase 1);
  - `docs/dispatch/dispatch-implementacao.md` — resumo da implementação entregue (rounds 1 e 2);
  - `docs/dispatch/dispatch-calibracao.md` — coleta de voos reais e ajuste do cadastro;
  - `docs/airports/airports-planejamento.md` — planejamento do módulo de aeródromos (Módulo 2);
  - `docs/airports/airports-implementacao.md` — relatório de implementação do Módulo 2;
  - `docs/weather/weather-planejamento.md` — planejamento do módulo de meteorologia (Módulo 3);
  - `docs/weather/weather-implementacao.md` — relatório de implementação do Módulo 3;
  - `docs/weather/weather-testes-manuais.md` — plano de testes manuais do Módulo 3 (UI);
  - `docs/wb/wb-planejamento.md` — planejamento do módulo de peso e balanceamento (Módulo 4);
  - `docs/wb/wb-implementacao.md` — relatório de implementação do Módulo 4;
  - `docs/wb/wb-testes-manuais.md` — plano de testes manuais do Módulo 4 (UI);
  - `docs/fase1.txt`, `docs/completo.txt` — PRD da Fase 1 e escopo completo do produto.
- `app/` — código, um pacote por módulo de domínio, ambiente uv na própria pasta, com
  README de uso em `app/README.md`:
  - `app/dispatch/` — cadastro de aeronave, entrada do voo, combustível mínimo RBAC 91,
    pesos previstos e CLI `flyplan`;
  - `app/airports/` — base ROTAER, checagem de pista e alternativas IFR;
  - `app/weather/` — METAR/TAF de protótipo, GO/NO-GO VFR e viabilidade de aproximação IFR;
  - `app/wb/` — peso e balanceamento com CG por fase e envelope cadastrado;
  - `app/tests/dispatch/` — testes do módulo;
  - `app/data/aircraft/` — cadastro persistido por matrícula.

## Uso rápido

```bash
cd app
uv sync
uv run flyplan aircraft add          # cadastro guiado de uma matrícula
uv run flyplan aircraft list
uv run flyplan plan --aircraft PR-ABC --from SBSP --to SBRJ --eobt 2026-12-11T12:00 \
  --rules vfr --period day --pilot 80 --pax 75 --bag 10
uv run flyplan plan --aircraft PR-ABC --from SBSP --to SBKP --eobt 2026-12-11T12:00 \
  --rules ifr --period day --alternate SBGR --pilot 80

uv run flyplan weather metar SBSP
uv run flyplan weather check --aircraft PR-ABC --from SBSP --to SBRJ \
  --eobt 2026-12-29T12:00 --rules vfr --period day
```

Stack: Python 3.12 gerenciado por `uv`, `pydantic`, `typer`, `rich`, `pytest`.
