# Publicação AWS da demo

URLs: [início](https://d1nmd5saofxc2l.cloudfront.net/), [entrada](https://d1nmd5saofxc2l.cloudfront.net/entrar), [workspace](https://d1nmd5saofxc2l.cloudfront.net/app), [caso Nimbo](https://d1nmd5saofxc2l.cloudfront.net/demo), [lote](https://d1nmd5saofxc2l.cloudfront.net/batch), [pitch](https://d1nmd5saofxc2l.cloudfront.net/pitch) e [PDF de quatro slides](https://d1nmd5saofxc2l.cloudfront.net/vertice-pitch.pdf).

## Recursos isolados, us-east-1

| Recurso | Identificador |
| --- | --- |
| EC2 Ubuntu x86_64, c6i.2xlarge | `i-01a4a63d9e436a6bf` |
| Security group | `sg-0bebe859b2573b87a` |
| Elastic IP | `eipalloc-06e03f92e2fdf5cdf` / `44.223.235.152` |
| CloudFront | `E5OPC4O4VY9TM` |

Os ambientes de IDE existentes não são parte desta publicação. CloudFront redireciona HTTP para HTTPS, encaminha os métodos/headers necessários à API e não armazena respostas em cache. O origin usa a porta 8000. O timeout de leitura é 120 segundos: a inferência é local em CPU, não um serviço de IA hospedado.

## Runtime e atualização

- Aplicação em `/opt/vertice`; unit reproduzível em `deploy/vertice.service`.
- Processo não-root `ubuntu`, reinício por systemd e `VERTICE_STATE_DIR=/var/lib/vertice`.
- SQLite de auditoria, lote e workspaces fica fora do código e sobrevive a reinícios/atualizações do pacote. `workspaces.sqlite3` contém documentos privados; `stj-cache.json` contém somente a fonte pública. `StateDirectoryMode=0700` e `UMask=0077` restringem os arquivos ao usuário do serviço.
- Qwen 3B em `/home/ubuntu/.cache/vertice`; limite de quatro threads, sem exceder as CPUs disponíveis. Sem chave de provedor de IA.
- Na unit AWS, `VERTICE_PRELOAD_MODEL=1` aquece o modelo antes de abrir HTTP, evitando que a primeira chamada atravesse o timeout do CloudFront. Não cria rodada ou snapshot de usuário; sem modelo, o fallback continua disponível. Durante inicialização, a prontidão é confirmada por `/api/health`, não apenas pelo PID do serviço.
- Preparação segue `scripts/setup.sh`; Ubuntu com Python gerenciado pelo sistema precisa permitir a instalação **no usuário** (`PIP_BREAK_SYSTEM_PACKAGES=1`), como nesta instância dedicada.

Atualizações transferem um `git archive HEAD` para a instância, extraem em `/opt/vertice` e reiniciam `vertice.service`. Após mudar a unit, instale-a em `/etc/systemd/system/vertice.service` e execute `sudo systemctl daemon-reload` antes do reinício. Não copiar bancos SQLite para dentro do pacote. O serviço usa `/usr/bin/python3`; instalar dependências com outro Python não atualiza esse runtime. CloudFront precisa encaminhar cookies e `Set-Cookie` sem cache para o login privado funcionar.

Com acesso administrativo já configurado, as verificações são:

```sh
sudo systemctl is-active vertice
sudo journalctl -u vertice --no-pager -n 30
curl --fail http://127.0.0.1:8000/api/health
curl --fail https://d1nmd5saofxc2l.cloudfront.net/api/health
```

SSH é somente administração, não faz parte do uso da demo. A chave privada e as credenciais temporárias não ficam neste repositório; autorizar apenas a origem do operador durante manutenção e remover a regra ao terminar. Acesso público à porta 8000 não é necessário para a banca: ela usa CloudFront.

## Limites operacionais

Hospedagem demonstrativa sem SSO, colaboração institucional ou backup automático. O workspace aceita arquivos privados, isolados por chave de acesso, e consulta ementas públicas reais; não oferece recuperação da chave por e-mail nem gestão de membros. A fonte é periódica, limitada e pode ficar indisponível. A demonstração técnica e o lote continuam sintéticos; os revisores do lote são declarados e as credenciais desses lotes ficam no navegador.

Os recursos continuam ativos e geram custos na conta AWS até serem desligados/removidos; uma conta de laboratório pode expirá-los. Encerrar a sessão Devin não encerra a EC2. Antes de remover o volume, preservar os SQLite caso seja necessário manter a auditoria; CloudFront e Elastic IP são recursos separados do processo.
