# Obras paradas e sinais de superfaturamento — NEXO

Objetivo: achar obras que merecem revisão humana (paradas, atrasadas,
aditivos altos, pago acima do avanço físico) e montar dossiê para
representação ao TCE/MP. **Sinal não é prova de crime nem de
superfaturamento.** Toda denúncia exige conferência documental na fonte.

## Fontes oficiais
- PNCP (contratos de obra/engenharia) — coletor `coletar_obras_pncp`, semanal.
- CEIS/CNEP (CGU) — cruzamento empresa sancionada via `analisar_obras`.
- Próximas, em fases: TCEs estaduais, Transferegov/ObrasGov (convênios e
  andamento físico), conforme API pública estável e cota.

## Regras transparentes (backend/core/obras.py)
| Regra | Pontos | O que conferir |
|---|---|---|
| Obra paralisada na fonte | 25 | motivo, prazo, pagamentos no período |
| Prazo vencido sem conclusão | 10–25 | cronograma, aditivos de prazo |
| 3+ aditivos | 15 | justificativas e limites legais |
| Aditivos ≥25% do contratado | 20 | objeto e preços unitários |
| Pago >100% do contratado | 25 | aditivo não lançado ou erro da fonte |
| Pago − avanço físico ≥30 p.p. | 25 | medições e notas |
| Sem movimentação 180+ dias | 15 | atualização da fonte |
| Empresa em CEIS/CNEP | 30 | vigência/abrangência vs contrato |
| Dispensa/inexigibilidade | 10 | fundamentação e preço de referência |
| Concentração no órgão (5+) | 10 | conjunto de contratos |

Score = soma limitada a 100. Status de revisão: novo → em revisão →
dossiê pronto → denunciado/descartado.

## API
- `GET /api/obras/?uf=RJ&status=stopped&score_min=40&q=escola`
- `GET /api/obras/<id>/` sinais + evidências (SHA-256)
- `GET /api/obras/<id>/dossie/` dossiê Markdown exportável
- `GET /api/casos-investigaveis/` fila alertas + obras + cota do banco

## Comandos (um por vez)
```
python manage.py coletar_obras_pncp --dias 7
python manage.py analisar_obras
```
