# Deploy no Streamlit Community Cloud

Interface de demonstração do módulo dispatch hospedada gratuitamente no
[Streamlit Community Cloud](https://share.streamlit.io). O cliente acessa
por URL, sem instalar nada.

## Pré-requisitos

- Repositório no GitHub (público ou privado).
- Conta gratuita em [share.streamlit.io](https://share.streamlit.io)
  (login com a mesma conta do GitHub).

## Passo a passo

### 1. Garantir que o repositório está atualizado

```bash
cd /home/glauc/fly_plan
git add app/requirements.txt .streamlit/config.toml
git commit -m "chore: adiciona requirements.txt e config streamlit para deploy"
git push
```

### 2. Criar o app no Streamlit Cloud

1. Acesse [share.streamlit.io](https://share.streamlit.io) → **"New app"**.
2. Preencha:

   | Campo | Valor |
   |---|---|
   | Repository | `seu-usuario/fly_plan` |
   | Branch | `main` (ou `feat/dispatch`) |
   | Main file path | `app/dispatch/ui.py` |

3. Clique em **"Deploy"**. O build leva cerca de 1–2 minutos.

O Streamlit Cloud lê automaticamente `app/requirements.txt` porque o
arquivo está na mesma pasta que o `ui.py`.

### 3. Compartilhar com o cliente

A URL gerada tem o formato:

```
https://seu-usuario-fly-plan-appdispatchuipy-xxxxxx.streamlit.app
```

Envie essa URL. O cliente abre no browser sem login nem instalação.

## O que o cliente encontra

- **Aba "Despachar"**: seleciona a aeronave `PR-ABC` (C172 de referência),
  preenche rota/EOBT/pesos e recebe o planejamento de combustível mínimo
  RBAC 91, pesos previstos e GO/NO-GO.
- **Aba "Cadastrar aeronave"**: formulário equivalente ao `flyplan aircraft add`.
  Aeronaves cadastradas aqui ficam disponíveis na sessão atual, mas **não
  persistem** após reinicialização do app (limitação do Streamlit Cloud).

## Limitações conhecidas

| Limitação | Impacto | Próximo módulo |
|---|---|---|
| Sem persistência de disco | Aeronaves cadastradas na UI somem ao reiniciar | Fase 2 (banco de dados) |
| Base de aeródromos reduzida | Só aeródromos do arquivo `airports.py`; UnknownAirport para os demais | Módulo ROTAER |
| Sem vento e sem meteo | Cálculo great-circle, consumo fixo por fase | Módulo meteo |
| Alternativa manual no IFR | Não há sugestão automática | Módulo ROTAER |

## Atualizar o deploy

Qualquer `git push` para a branch configurada atualiza o app
automaticamente — o Streamlit Cloud observa o repositório.

## Configurações locais

O arquivo `.streamlit/config.toml` na raiz do repositório define:

- `gatherUsageStats = false` — desativa telemetria do Streamlit.
- `headless = true` — evita abrir browser automático no servidor.
- Tema claro com cor primária azul (`#1a56db`).
