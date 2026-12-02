# Claude Spend

Painel local do consumo da conta Claude, em tempo real, sem mandar nada para fora da sua maquina.

Mostra quanto do plano ja foi usado (janela de 5 horas e limites semanais) e, para quem roda o
Hermes, tambem o detalhamento de tokens e o equivalente em dolar por dia, modelo e sessao.

Funciona com conta **Claude Team, Max ou Pro**. Le a credencial que o Claude Code ou o Hermes
ja guardam no seu computador, entao nao precisa de chave de API nem de senha.

## Instalacao (Windows)

Precisa de Python 3.9 ou mais novo. Baixe o projeto e rode:

```
python install.py
```

O instalador faz tudo:

- registra o painel para subir junto com o Windows, sem janela nenhuma
- cria o atalho **Claude Spend** na area de trabalho
- instala o widget do Rainmeter, se voce tiver o Rainmeter
- sobe o servidor na hora

Depois e so abrir **http://127.0.0.1:8791/** ou o atalho.

Para desinstalar: `python install.py --remove`

## O que voce ve

**Consumo do plano.** O mesmo numero do comando `/usage` do Claude Code: percentual da janela
de 5 horas, do limite semanal e do limite por modelo, com o horario de renovacao de cada um.
As barras ficam ambar acima de 60% e vermelhas acima de 85%.

**Equivalente em API.** Gasto por dia, por modelo e por sessao, calculado sobre os tokens reais
de cada chamada com a tabela de precos publica da Anthropic. **Nao e cobranca**: no plano por
assinatura isso ja esta pago. Serve para comparar dias, modelos e sessoes entre si. Essa parte
depende do historico que o Hermes grava; em maquina sem Hermes o painel mostra so o plano.

**Widget no desktop.** Se voce usa Rainmeter, a skin fica flutuando no canto, atualizando
sozinha. Clique nela para abrir o painel completo. Botao direito, Position, Stay topmost se
quiser que fique sempre visivel.

## Privacidade

Tudo roda em `127.0.0.1`, ou seja, so a sua maquina enxerga. O servidor abre os bancos do
Hermes em modo somente leitura e nunca escreve neles. A unica chamada para fora e o endpoint
de uso da Anthropic, com a credencial que ja esta no seu computador. Nenhum dado e publicado,
enviado ou compartilhado.

## De onde vem os numeros

| Dado | Fonte |
|---|---|
| Consumo do plano | `GET api.anthropic.com/api/oauth/usage` com o token OAuth local |
| Conta e organizacao | `GET api.anthropic.com/api/oauth/profile` |
| Tokens e custo | `state.db` do Hermes, tabela `session_model_usage`, somente leitura |

A credencial e procurada em `%LOCALAPPDATA%\hermesuth.json` e depois em
`~/.claude/.credentials.json`. O arquivo e relido a cada consulta, porque quem renova o token
e o aplicativo dono dele.

## Cuidados que o codigo ja toma

O endpoint de uso da Anthropic tem rate limit proprio e responde **429** se for consultado
demais. Por isso o painel consulta no maximo a cada 5 minutos, e so quando alguem esta de fato
com ele aberto. Se mesmo assim tomar 429, ele mantem a ultima leitura boa marcada com a idade
dela, em vez de mostrar zero. Essa ultima leitura fica em `plan_cache.json` e sobrevive a
reinicios. **Nao diminua esses intervalos.**

## Arquivos

| Arquivo | Para que |
|---|---|
| `server.py` | le os dados, agrega e serve HTTP. So biblioteca padrao, sem dependencias |
| `index.html` | painel completo, atualiza a cada 5 segundos |
| `widget.src.html` | fonte do card compacto |
| `snapshot.py` | gera `widget.html` com um retrato embutido |
| `build_skin.py` | gera a skin do Rainmeter |
| `install.py` | instala, ativa e inicia tudo |
| `start-server.bat` | sobe o servidor sem janela |

## Notas para quem for mexer no codigo

Duas armadilhas do Rainmeter que ja custaram caro aqui:

- O WebParser **nao entrega os dois primeiros grupos** do regex encadeado, mesmo com o padrao
  casando certo. Por isso `/api/rainmeter` emite duas linhas `pad=` no comeco e os
  `StringIndex` comecam no terceiro grupo. Se mexer na ordem dos campos, mantenha o padding.
- Texto vindo do WebParser **nao alimenta um meter Bar**. Precisa de uma medida
  `Measure=Calc` com `Formula=[MeasureX]` e `DynamicVariables=1`.

O custo de cada sessao e rateado pelos dias que ela durou. Sem isso, sessoes longas jogariam
todo o valor no dia em que terminaram e criariam picos falsos.

## Licenca

MIT.
