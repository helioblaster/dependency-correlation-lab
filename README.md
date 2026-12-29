# Dependency Correlation Lab

Projeto de estudo desenvolvido com assistência de IA.

Dados 100% inventados. Não é trabalho profissional, monitoramento real nem prova de autoria independente do estudante.

## Problema

Em um conjunto de serviços conectados, o mesmo incidente pode produzir alertas em cascata. Um serviço com dependência indisponível pouco antes do alerta sugere uma hipótese, não prova causa. Um serviço independente ou um alerta sem evidência não permite diagnóstico automático.

## Experimente em 45–90 min

Python 3.10+, somente biblioteca padrão, sem instalação nem rede:

```sh
python correlate.py scenario.json --window 120
python -m unittest -v
```

A CLI escreve JSON em stdout. Erro de validação sai em stderr com código 2, sem relatório parcial. Na amostra, 6 eventos únicos, 1 repetido e 5 inícios DOWN: core sem explicação, relay com hipótese, api e catalog ambíguos, archive sem explicação.

### Arquitetura e contrato

- Entrada JSON: dependências são arestas do consumidor para sua dependência. DAG validado, sem ciclos ou dependências desconhecidas. Ancestrais transitivos e dependentes potenciais são conjuntos, por isso caminhos múltiplos não duplicam serviços.
- Eventos com fuso normalizados para UTC e ordenados; retried ID idêntico é ignorado, ID conflitante invalida o lote. Dois IDs de mesmo serviço/instante/estado são evidências distintas; conflito de estados invalida lote.
- Agrupa por instante e aplica UP antes de avaliar novos DOWN. UP simultâneo de uma dependência significa que não a consideramos ativa naquele instante (convenção explícita); DOWN simultâneo é ambiguidade, nunca evento anterior. DOWN repetido não reinicia episódio.
- Só o início de uma indisponibilidade gera um achado. Candidatos anteriores ainda ativos e com atraso <= janela (inclusiva) são hipóteses; múltiplos ou simultâneos tornam AMBIGUOUS. Dependências anteriores ativas mas mais velhas são registradas à parte. Sem candidato recente ou simultâneo: UNEXPLAINED. Isso não significa que a dependência antiga é inocente.
- Potencial de impacto = descendentes transitivos, não impacto confirmado. A janela e registro UP/DOWN são convenções simplificadas.

## Sua contribuição

1. Faça a leitura de dois achados, indicando os IDs que sustentam a hipótese e uma observação que a refutaria. Desenhe o grafo.
2. Implemente no resultado o impacto observado dentro de uma janela futura, em uma segunda passagem separada; nunca use esse futuro como evidência disponível no instante inicial. Acrescente casos de dependentes sem evento, simultâneos e evento posterior ao limite.
3. Implemente política explícita para recuperação simultânea (marcar como ambígua em vez de excluir candidato), com teste red/green e justifique o efeito.
4. Acrescente um limite de volume por serviço e rejeição de chaves JSON duplicadas, teste de carga determinístico; explique custo memória/tempo do grafo e ordenação.

Rode a suíte anterior e seus testes, registre uma contribuição real separada e o resultado reproduzível. Entrevista: por que timestamp anterior mais topologia não provam causa? Como o coletor lidaria com relógios divergentes?

## Limites

Sem SNMP/API, dispositivos, tráfego, dados de pessoas, protocolos de alerta ou inferência causal. Não modela perda/atraso de coleta, clock skew, importância do serviço, múltiplas fontes confiáveis, falhas intermitentes/tipos de dependência ou incidentes distribuídos. Estado aberto é apenas última informação disponível, não disponibilidade física. O exemplo oferece validação pragmática e limites de tamanho, não segurança de entrada contra todos os casos adversariais. Sem monitoramento online ou mudança automática em redes.
