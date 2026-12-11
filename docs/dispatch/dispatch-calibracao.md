# Módulo `dispatch` — Calibração contra voos reais

Objetivo: conferir se os números do planejador de combustível batem com a realidade antes
de fecharmos o passo 9 do plano do módulo. As tolerâncias de aceite são ±10% no combustível
total a decolar e ±5 min no EET.

## Como usar

1. Voe o trecho normalmente com a aeronave cadastrada.
2. Registre, logo após o voo:
   - combustível total embarcado na decolagem, em litros (abastecido + remanescente);
   - EET real origem→destino, em hh:mm.
3. Rode a calibração com as mesmas entradas do despacho daquele voo:

```bash
cd app
uv run flyplan calibrate --aircraft PR-ABC --from SBSP --to SBRJ \
  --eobt 2026-12-11T12:00 --rules vfr --period day --pilot 80 \
  --observed-fuel 78 --observed-eet 02:05
```

Saída: tabela planejado x observado com desvios. Exit code 0 quando dentro das
tolerâncias; exit code 4 quando fora, indicando que o cadastro precisa de ajuste.

## Registro de voos de referência

| # | Aeronave | Trecho     | EOBT | Regra/turno | Planejado (L) | Observado (L) | Planejado EET | Observado EET | Resultado |
|---|----------|------------|------|-------------|----------------|----------------|----------------|----------------|-----------|
| 1 | PR-ABC   | SBSP→SBRJ  |      | VFR dia     | 77,4           |                | 02:01          |                |           |
| 2 |          |            |      |             |                |                |                |                |           |
| 3 |          |            |      |             |                |                |                |                |           |

Preencha as colunas "Observado" com os dados dos seus voos e rode o comando
correspondente a cada linha.

## Como ajustar o cadastro quando o desvio é grande

Os parâmetros abaixo moram no cadastro da matrícula (`app/data/aircraft/<MATRICULA>.json`,
ou refaça o `flyplan aircraft add`) e são os candidatos a ajuste, nesta ordem:

1. **Consumo de cruzeiro (`cruise_lph`)**: é o maior termo do bloqueio. Se o planejado
   vier sistematicamente acima do observado em todos os trechos, reduza; se vier abaixo,
   aumente com margem conservadora.
2. **Tempo e distância de subida/descida (`climb_time_min`, `climb_distance_nm`,
   `descent_time_min`, `descent_distance_nm`)**: afetam EET e o combustível de cruzeiro
   (a distância de cruzeiro é a GC menos subida e descida).
3. **TAS de cruzeiro (`cruise_tas_kt`)**: afeta apenas o tempo de cruzeiro; corrija se o
   EET estiver desviado com combustível correto.
4. **Tempo de táxi (`taxi_time_min`) e consumo de táxi (`taxi_lph`)**: termo pequeno,
   ajuste por último.
5. **Densidade (`fuel_density_kg_per_l`)**: só altera a conversão L↔kg, não os litros.

Regra prática: calibre primeiro com 2-3 trechos longos (cruzeiro domina), depois confirme
com um trecho curto. Nunca reduza reservas ou contingência para "fechar" o número: o
mínimo RBAC 91 (30/45 min + contingência 10%) é piso regulatório, não variável de ajuste.

## Limitações conhecidas (Fase 1)

- O EET usa great-circle, sem vento e sem rota real: espera-se desvio sistemático
  positivo de tempo em trechos contra o vento e vice-versa; o vento entra na Fase 2.
- O modelo assume um único perfil de subida/descida por matrícula, independente de peso
  e nível de voo; refino posterior junto com o módulo de performance.
