# Vértice · demo BLIS II

**Demo pública:** https://d1nmd5saofxc2l.cloudfront.net/ · [Revisão em lote](https://d1nmd5saofxc2l.cloudfront.net/batch) · [Pitch](https://d1nmd5saofxc2l.cloudfront.net/pitch) · [Deck PDF — quatro slides](https://d1nmd5saofxc2l.cloudfront.net/vertice-pitch.pdf).

Landing e workspace: `/`, `/entrar` e `/app`. A demonstração contratual original continua em `/demo`; o lote e o pitch permanecem separados. Operação AWS e persistência: [DEPLOY.md](DEPLOY.md).

## Workspace e fontes oficiais

- Acesso por chave privada aleatória, armazenada no servidor somente como SHA-256. Cookie HttpOnly/SameSite=Strict e Secure em HTTPS; quem tem a chave acessa o workspace. Não há recuperação por e-mail, SSO ou gestão de membros. Criação limitada a seis por hora por origem; rascunhos vazios, sem revisão ou ajuste da IA, expiram após 24 horas. Workspaces com arquivos não expiram automaticamente.
- Upload local de bases e minutas em PDF/DOCX/TXT, até 5 MB e 20 arquivos por workspace, sem OCR. Arquivos privados não são enviados a fontes públicas nem provedores de IA. Drive e Linkana são conectores **não conectados**, sem autorização externa configurada.
- Ementas **reais** da fonte oficial [STJ](https://dadosabertos.web.stj.jus.br/group/jurisprudencia), no lote mais recente da 2ª Seção, 3ª e 4ª Turmas. Recorte limitado a 600 ementas com termos contratuais por órgão; não cobre todas as decisões. Atualização mensal declarada, com latência; não é tempo real. Publicação, disponibilidade do lote e consulta do Vértice são mostradas separadamente.
- O serviço consulta o catálogo a cada seis horas enquanto está ativo. O botão de consulta respeita um intervalo mínimo de cinco minutos, reutiliza recursos não alterados e mostra falhas parciais/indisponibilidade, sem substituir a fonte por dados fictícios. Acesso e íntegra de cada acórdão **não** foram verificados individualmente; o produto usa ementas e mantém link para conferência no STJ. DJEN e DataJud não são utilizados.
- A triagem é temática/determinística: termos compartilhados não comprovam aplicabilidade. Trechos de bases podem complementar o contexto, sem validar autoridade/vigência. Sob demanda, Qwen local seleciona pares de citações; só saída literal validada recebe o rótulo IA local. Nenhum contrato é alterado automaticamente. Revisão humana persiste; mudança de minuta, bases ou ementa cria uma nova correspondência para conferir.
- `workspaces.sqlite3` contém os arquivos e as revisões privadas; `stj-cache.json` contém somente dados públicos. Ambos ficam em `VERTICE_STATE_DIR`, fora do repositório. O serviço usa permissões restritas, mas não oferece backup automático ou administração institucional de acessos.
- O exemplo de base/minuta é fictício e identificado como tal; as ementas continuam reais. Os cenários de `/demo`, `/batch` e do pitch são integralmente fictícios e não usam os uploads privados.

A nova Lexi é um SVG articulado autoral: olhos, patas, cabeça e cauda animados; a jornada da landing muda a pose conforme o scroll. Há pausa de animação, navegação por âncoras e respeito a movimento reduzido. Os JPEG/PNG anteriores permanecem na demonstração técnica.

## Revisão em lote e Lexi animada

Abra `/batch` pela navegação do caso Nimbo. A Lexi usa PNG transparente derivado do gato autoral em JPEG: deslocamento horizontal breve, sombra discreta e alternativa instantânea com movimento reduzido. O JPEG original foi preservado.

1. Baixe `/batch-fixtures.zip`, extraia e selecione os cinco PDF/DOCX; ou use **Usar cinco arquivos fictícios**, que envia os mesmos arquivos pelo upload real.
2. Inicie a revisão. Nimbo: **60 dias** versus padrão **30 dias**; Aurora: conforme; Sol: exceção vigente e aprovada; Delta: fontes conflitantes; quinto PDF: ilegível. Falha parcial não apaga os demais resultados.
3. Filtre divergências e abra retenção do Nimbo. Citações abrem trechos conferidos na versão/hash: PDF usa página; DOCX usa parágrafo. **Contract Studio** mostra o texto extraído.
4. Registre responsável, justificativa e decisão. Recarregue: ela permanece na célula e na **Decision Memory**. Exceções exigem trecho literal, escopo exato, vigência e aprovação humana declarada.
5. Atualize o padrão **30 → 20 dias** ou revogue a fonte fictícia. Só células dependentes são sinalizadas. Reprocessar preserva a análise e a decisão de células revisadas, oferecendo uma nova conclusão para conferência explícita.
6. Exporte CSV com documento, versão, pergunta, análise, revisão, fontes e execução. Crie perguntas por tipo e termo literal: o modelo é versionado e versões anteriores continuam selecionáveis.

### Limites do lote

- **Extração e comparação determinísticas, sem LLM**; não são apresentadas como IA. A Lexi consulta retenção por regras estruturadas e aponta as células usadas.
- PDF precisa de camada de texto; DOCX usa parágrafos. Sem OCR, macros, relacionamentos externos ou layout reconstruído. Limites: dez arquivos, 5 MB cada. Parser PDF isolado com limites de memória/CPU/tempo; expansão DOCX limitada.
- Fixtures seguem esquema explícito (`Contrato`, `Versao`, `Tipo`, `Unidade`, `Jurisdicao`, campos de cláusulas). Não é extração semântica geral. Sem trecho, padrão vigente ou fontes coerentes, resposta vazia e estado específico.
- Context Atoms, autoridade, permissões e fontes institucionais são **simulados**. Sessões isoladas, sem SSO; revisores são declarados, não autenticados. Somente dados fictícios.
- SQLite em `VERTICE_STATE_DIR/batch.sqlite3`; `localStorage` guarda o identificador do lote. Exceções são reaplicadas em revisões futuras deste mesmo espaço, somente no escopo aprovado. Sem colaboração simultânea, mailbox, Linkana, assinatura ou notificações reais.
- Referência funcional: [Tabular Review da Legora](https://legora.com/product/tabular-review), sem reutilizar identidade ou assets. Fixtures regeneráveis: `python scripts/make_batch_fixtures.py`.

`python -m unittest discover -s tests -v` cobre falha parcial, citação ausente, fonte revogada, exceção fora do escopo, reanálise de célula revisada, CSV e modelos versionados.

Demo jurídica sintética: reavalia o NIM-047 quando a aprovação formal muda de v3 para v2, preservando fontes e snapshots. Não assina, aprova ou envia notificações.

## Rodar

Requisitos: Linux x86_64, Python 3.10+, curl, compilador C/C++, 6 GB de RAM e 6 GB livres. Sem chave ou serviço pago. O lote usa pypdf para PDF; DOCX e testes usam a biblioteca padrão do Python; a explicação real roda localmente em CPU com **Qwen2.5-3B-Instruct Q5_K_M**, via llama.cpp. O setup compila o pacote nativo e verifica SHA-256 do modelo (~2,3 GiB):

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

Servidor em `0.0.0.0:$PORT`, sem modo dev/build. A publicação pública usa CloudFront HTTPS e uma EC2 isolada, com systemd e SQLite em disco persistente; não depende da sessão Devin permanecer aberta. Depende dos recursos da conta AWS fornecida continuarem ativos. Não há SLA, backup automático, service worker ou promessa offline.

Libre Caslon Display + DM Sans locais sob licenças OFL em `public/fonts`. Tokens no CSS; base 16px e metadados/controles compactos. Teclado, foco de modais, 390px, desktop e reduced motion são alvos da prova de interface. Resultados observados de interface são registrados em gravação após execução. A guia usa uma ação por etapa, evidência próxima da orientação e mensagens explícitas de estado. As referências de UX/ROI orientam testes futuros de sucesso da tarefa, tempo e retrabalho; seus percentuais não são resultados do Vértice.
### Explicação segura da IA

No caso Nimbo, o modelo real extrai ID, versão vigente, decisões formais e razão estruturada a partir do contexto recuperado. Esses fatos e as citações são conferidos contra as fontes e o motor. A redação final é determinística a partir dos fatos validados, sem prosa livre não verificada que possa inverter versões. `model_audit.model_output` mostra a resposta efetivamente produzida pelo modelo. Se a extração falha, o modo é `deterministic_fallback`, não IA.

### Lotes e extração literal

O seletor permite criar lotes isolados e reabrir os anteriores sem excluir seus documentos ou decisões. Cada lote tem contexto, modelos e Decision Memory próprios nesta demo; não há sincronização institucional entre lotes ou recuperação por conta de usuário. As credenciais ficam no navegador e são enviadas em header, nunca na URL; perder os dados do navegador perde esse acesso.

A extração determinística lê campos rotulados com dois-pontos (por exemplo, `Valor: R$ 95.000,00`); não confunde `Valor da garantia` com `Valor`. Não prometemos interpretação semântica de prosa jurídica arbitrária ou reconstrução visual de PDF/DOCX.

## Identidade oficial atual

A landing é um site contínuo de produto: o pacote `Vertice_AWS_Design_System.zip` fornecido por Luck é apenas a referência visual de cores, tipografia e mascote. Não há slides, contagem, anterior/próximo ou modo Apresentar; o pitch BLIS permanece separado em `/pitch`. Os quadros oficiais ficam em `public/assets/gato/`; o design system está em `/design-system/index.html`. Entrada e workspace estendem a mesma paleta creme, rosa, vermelho, azul e marrom, sem o tema verde ou o mascote anterior. Os botões Entrar levam ao workspace funcional; a infraestrutura AWS existente foi preservada.

O seletor de arquivos informa cancelamento, rejeição/erro e salvamento confirmado em região acessível. A seleção por termos informa separadamente modelo não provisionado, biblioteca ausente, falha ao carregar/executar, resposta inválida ou citações não literais. Nenhum desses estados altera contratos ou significa ausência de decisão judicial.
