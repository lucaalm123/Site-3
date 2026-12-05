# Vértice · demo BLIS II

Demo jurídica sintética: reavalia o NIM-047 quando a aprovação formal muda de v3 para v2, preservando fontes e snapshots. Não assina, aprova ou envia notificações.

## Rodar

Requisitos: Linux x86_64, Python 3.10+, curl, compilador C/C++, 4 GB de RAM e 3 GB livres. Sem chave ou serviço pago. Servidor/testes determinísticos usam biblioteca padrão do Python; a explicação real roda localmente em CPU com **Qwen2.5-1.5B-Instruct Q5_K_M**, via llama.cpp. O setup compila o pacote nativo e verifica SHA-256 do modelo (~1,2 GiB):

```sh
bash scripts/setup.sh
python server.py
```

Abra `http://localhost:8000`. `PORT=8001 python server.py` muda a porta. Sem o modelo, a demo informa **IA indisponível / fallback determinístico**, que não satisfaz a prova de IA do BLIS II.

```sh
python -m unittest discover -s tests -v
python scripts/prove.py
```

O segundo comando faz inferência real e grava resultado **após executar**, em `evidence/observed.json` e `public/proof.json` (deck). Reentregas não criam novas rodadas.

## Roteiro

1. `/pitch`: quatro slides, navegação por setas e impressão em PDF. Roteiro de 4 minutos em `PITCH.md`.
2. **Abrir caso Nimbo**. A: sistema v3 + EML-071 v3 → **Pode seguir para conferência final**. Abra ambas as fontes.
3. **Simular atualização do e-mail**. B: somente a versão citada no conteúdo do EML-071 muda para v2; sistema continua v3 → **Pedir aprovação da versão atual**.
4. Expanda contexto, eventos e snapshots. MSG-018, mais recente, é excluída com motivo. **Reenviar último evento** não cria rodada.
5. Laboratório: ID diferente, mensagem sem versão, conflito e falha da IA. **Reiniciar cenário** abre sessão sem apagar auditoria anterior.

## Arquitetura

- `fixtures/nimbo.json`: dados sintéticos, regra fictícia; referência fixa **05/12/2026 16h50 America/Sao_Paulo**. Horário real de execução separado.
- `context.py`: `get_context(contract_id, as_of, snapshot_id, scenario)` seleciona vigência histórica, regra versionada, trechos/localizadores, excluídos e lacunas. Vínculo por ID/versão explícitos, nunca similaridade.
- `model.py`: motor determinístico decide aplicabilidade; modelo recebe somente o contexto selecionado e explica em JSON restringido por schema. Recomendação, schema e citações são validados. Sem chain-of-thought. Modelo pequeno não substitui análise jurídica nem tem acurácia medida.
- `server.py`: API, deduplicação por identidade do evento, SQLite com snapshots imutáveis. Sessões independentes por token aleatório no sessionStorage. Banco padrão em `~/.local/state/vertice`; `VERTICE_STATE_DIR` sobrescreve. Não é sistema multiusuário de produção.
- `public/`: frontend sem framework. ContractHeader, RecommendationPanel, EvidenceSheet, SourceViewer, ContextInspector, EventTimeline, ScenarioControl e LexiGuide são seções equivalentes da tela.
- `GET /api/context?session_id=…&snapshot_id=…&contract_id=NIM-047&as_of=…`: contexto preservado; ID/data divergentes são rejeitados. `GET /api/source` usa sessão/snapshot e `evidence_id`.
- `POST /api/reset` gera sessão. `POST /api/run`: `session_id`, `scenario`, `replay`. `GET /api/history?session_id=…` devolve trilha. Sem chamadas externas.

## Prova e limites

Hashes, uso de tokens, contexto consumido, esperado/observado e run_id ficam nos JSONs e Inspector. `execution_mode=real_model` só após retorno e validação. Fallback nunca é rotulado IA real. A recomendação é vinculada à verificação; a explicação exige revisão humana, sem garantia semântica total.

DTAL, Flint e COGNICA são **inspirações**, não integrações ontológicas/SAT-Graph. Sem crawler, aprendizado autônomo, caixa de e-mail real, avisos ou assinatura. Evento simulado. Sem métricas medidas de produtividade/precisão. **Lexi é um gato-guia autoral em JPEG (`public/lexi.jpg`)**, conforme a nova direção visual enviada por Luck. A imagem não copia a mascote de referência; os botões da guia abrem a evidência relevante sem cobrir a leitura. Assets de Design 2027 não foram copiados.

## Publicação e acessibilidade

Servidor em `0.0.0.0:$PORT`, sem modo dev/build. Devin App é autenticado pela organização e **não equivale a acesso público da banca**; para banca externa use pacote/vídeo ou hospede este servidor em infraestrutura pública apropriada. O App depende da sessão não ser arquivada/encerrada. Sem service worker ou promessa offline.

Libre Caslon Display + DM Sans locais sob licenças OFL em `public/fonts`. Tokens no CSS; base 16px e metadados/controles compactos. Teclado, foco de modais, 390px, desktop e reduced motion são alvos da prova de interface. Resultados observados de interface são registrados em gravação após execução. A guia usa uma ação por etapa, evidência próxima da orientação e mensagens explícitas de estado. As referências de UX/ROI orientam testes futuros de sucesso da tarefa, tempo e retrabalho; seus percentuais não são resultados do Vértice.