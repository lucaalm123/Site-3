# Pitch + demo · quatro minutos

## 0:00–0:35 · Dor / slide 1

“São 16h50. O jurídico precisa encaminhar o NIM-047 para conferência final. No sistema, a minuta vigente é v3. Um e-mail diz aprovado, mas pode estar falando da v2. A pergunta não é se alguém escreveu aprovado: é se existe aprovação autorizada desta versão deste contrato.”

## 0:35–1:00 · Solução / slide 2

“O Vértice conecta o acervo a uma decisão. Ele preserva a origem, recupera os trechos pertinentes e reavalia a orientação quando a fonte muda. A Lexi aponta a diferença sem esconder o documento. A decisão final permanece humana.”

## 1:00–1:30 · Fluxo / slide 3

“Sistema de contratos e export de e-mails formam um contexto pequeno e auditável. Uma regra fictícia exige mesmo ID, versão vigente e autoridade. O motor confere aplicabilidade; um modelo real local explica. O schema e as citações são validados. DTAL, Flint e COGNICA inspiram vigência, transições e verificação, sem declarar integração ontológica.”

## 1:30–3:25 · Demo real

Abra a demo em outra aba, já com o modelo instalado. Clique Abrir caso Nimbo. Aguarde a execução e mostre a rodada A. Abra as duas fontes e feche com Esc. Mostre v3 no sistema e v3 no e-mail.

Clique Simular atualização do e-mail. Aguarde o resultado real. Mostre que só a versão citada no e-mail passou a v2, enquanto a vigente continua v3. A recomendação agora é pedir aprovação da versão atual. Clique Ver a diferença para levar o foco à fonte. Mostre a ação preparada para a diretora jurídica, sem envio.

Expanda o Inspector: MSG-018 diz aprovado e é mais recente, mas fica fora por não ter versão/ID formal. Mostre contexto enviado, modelo/execução e run_id. Expanda eventos e reenvie o evento: sem rodada duplicada. Mostre os dois snapshots preservados. Não é necessário demonstrar todo o laboratório no pitch.

## 3:25–4:00 · Prova e limite / slide 4

“As duas rodadas foram executadas com IA local e contexto registrado; os resultados observados e fontes podem ser conferidos. O valor proposto é tornar o vínculo visível e a mudança explicável para a equipe. As fontes e eventos são sintéticos e o modelo é pequeno; não medimos ganho de produtividade ou precisão. A conferência humana não sai do processo.”

## Perguntas · três minutos

- **O que a IA faz?** Explica um resultado determinístico, recebendo somente o contexto recuperado. Não decide autorização nem aciona assinatura.
- **Se a IA cair?** Fallback mantém a consulta e é rotulado separadamente; não conta como IA real.
- **Como evitam falsos vínculos?** ID, versão e papel autorizado explícitos; texto/nomes não autorizam correspondência.
- **O que muda no evento?** Revisão sintética do EML-071 cita v2. Reabre só NIM-047, com deduplicação da revisão e snapshot anterior intacto.
- **É uma integração de ontologias?** Não. São inspirações conceituais com trilha simples implementada.
- **É público?** O Devin App requer autorização. Para banca sem conta, use o vídeo e o PDF ou uma hospedagem pública do servidor preparada previamente.

## Backup

O vídeo de teste real será a alternativa se a rede falhar. Deixe o PDF do deck e a prova JSON baixados. Se precisar regravar: 1366×768, cenário reiniciado, abra A e as duas fontes, simule B, mostre diferenças, Inspector e reentrega. Não narre uma execução de fallback como IA real.

## Alternativa com revisão em lote

Para mostrar o novo fluxo sem estourar quatro minutos, use as duas rodadas observadas do deck como prova e troque a parte ao vivo pelo lote: carregue os cinco arquivos fictícios, filtre divergências e abra retenção do Nimbo (60 versus 30 dias). Mostre que a confirmação humana permanece registrada após recarregar e que atualizar a fonte sinaliza apenas dependências. O lote é determinístico; não o apresente como inferência de LLM. A IA real do caso Nimbo extrai fatos estruturados, validados antes da redação segura.
