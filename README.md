# Claude Spend

Painel local do consumo das contas **Claude e ChatGPT**, em tempo real, sem mandar nada para
fora da sua maquina.

Mostra quanto de cada plano ja foi usado (janela de 5 horas e limites semanais) e, para quem
roda o Hermes, tambem o detalhamento de tokens e o equivalente em dolar por dia, modelo e
sessao.

Le as credenciais que o Claude Code, o Codex e o Hermes ja guardam no seu computador, entao
nao precisa de chave de API nem de senha. Funciona com Claude Team, Max ou Pro, e com ChatGPT
Team, Plus ou Pro. Cada provedor aparece se houver credencial dele na maquina.

## Instalacao (Windows)

Precisa de Python 3.9 ou mais novo. Baixe o projeto e rode:

```
python install.py
```

O instalador faz tudo:

- registra o painel para subir junto com o Windows, sem janela nenhuma
- cria o atalho **Claude Spend** na area de trabalho
- instala os dois widgets do Rainmeter, se voce tiver o Rainmeter
- sobe o servidor na hora

Depois e so abrir **http://127.0.0.1:8791/** ou o atalho.

Para desinstalar: `python install.py --remove`

## O que voce ve

**Consumo dos planos.** O mesmo numero que o `/usage` do Claude Code e o Codex mostram:
percentual da janela de 5 horas, do limite semanal e, no Claude, tambem do limite por modelo,
com o horario de renovacao de cada um. As barras ficam ambar acima de 60% e vermelhas acima
de 85%.

O plano ChatGPT **nao expoe preco por token**, entao ali o volume aparece como numero de
chamadas, nunca em dolar. Inventar um valor seria chute.

**Equivalente em API.** Gasto por dia, por modelo e por sessao, calculado sobre os tokens reais
de cada chamada com a tabela de precos publica da Anthropic. **Nao e cobranca**: no plano por
assinatura isso ja esta pago. Serve para comparar dias, modelos e sessoes entre si. Essa parte
depende do historico que o Hermes grava; em maquina sem Hermes o painel mostra so o plano.

**Widgets no desktop.** Se voce usa Rainmeter, sao duas skins lado a lado, uma por provedor,
atualizando sozinhas: ClaudeSpend em laranja e GptSpend em verde. Clique em qualquer uma para
abrir o painel completo. Botao direito, Position, Stay topmost se quiser que fique sempre
visivel.

As duas velocidades importam: os widgets perguntam ao servidor local a cada 10 segundos, mas o
servidor so consulta os provedores a cada 5 minutos. Se o percentual nao mexer, espere. Se o
**relogio** do widget parar, ai sim ha problema.

## Privacidade

Tudo roda em `127.0.0.1`, ou seja, so a sua maquina enxerga. O servidor abre os bancos do
Hermes em modo somente leitura e nunca escreve neles. A unica chamada para fora e o endpoint
de uso da Anthropic, com a credencial que ja esta no seu computador. Nenhum dado e publicado,
enviado ou compartilhado.

## De onde vem os numeros

| Dado | Fonte |
|---|---|
| Plano Claude | `GET api.anthropic.com/api/oauth/usage` com o token OAuth local |
| Conta Claude | `GET api.anthropic.com/api/oauth/profile` |
| Plano ChatGPT | `GET chatgpt.com/backend-api/codex/usage`, janelas primaria e secundaria |
| Tokens e custo | `state.db` do Hermes, tabela `session_model_usage`, somente leitura |

As credenciais sao procuradas em `%LOCALAPPDATA%\hermesuth.json` e, se nao houver, em
`~/.claude/.credentials.json` (Claude) e `~/.codex/auth.json` (ChatGPT). O arquivo e relido a
cada consulta, porque quem renova o token e o aplicativo dono dele. O plano, o email e a conta
do ChatGPT saem do proprio JWT, sem chamada extra.

## Cuidados que o codigo ja toma

Os endpoints de uso tem rate limit proprio e respondem **429** se forem consultados demais. Na
Anthropic a janela dura perto de uma hora e o `Retry-After` vem zerado, inutil. Por isso o painel consulta no maximo a cada 5 minutos, e so quando alguem esta de fato
com ele aberto. Se mesmo assim tomar 429, ele mantem a ultima leitura boa marcada com a idade
dela, em vez de mostrar zero. Essas ultimas leituras ficam em `plan_cache.json` e
`gpt_cache.json` e sobrevivem a reinicios. **Nao diminua esses intervalos.**

## Arquivos

| Arquivo | Para que |
|---|---|
| `server.py` | le os dados, agrega e serve HTTP. So biblioteca padrao, sem dependencias |
| `index.html` | painel completo, atualiza a cada 5 segundos |
| `widget.src.html` | fonte do card compacto |
| `snapshot.py` | gera `widget.html` com um retrato embutido |
| `build_skin.py` | gera a skin do Rainmeter do Claude |
| `build_skin_gpt.py` | gera a skin do Rainmeter do ChatGPT |
| `install.py` | instala, ativa e inicia tudo |
| `start-server.bat` | sobe o servidor sem janela |

## Notas para quem for mexer no codigo

Duas armadilhas do Rainmeter que ja custaram caro aqui:

- O WebParser **nao entrega os dois primeiros grupos** do regex encadeado, mesmo com o padrao
  casando certo. Por isso `/api/rainmeter` emite duas linhas `pad=` no comeco e os
  `StringIndex` comecam no terceiro grupo. Se mexer na ordem dos campos, mantenha o padding.
- Texto vindo do WebParser **nao alimenta um meter Bar**. Precisa de uma medida
  `Measure=Calc` com `Formula=[MeasureX]` e `DynamicVariables=1`.

Cada skin tem seu endpoint: `/api/rainmeter` para o Claude e `/api/rainmeter-gpt` para o
ChatGPT. Sao separados de proposito, para mexer em um nao arriscar quebrar o outro.

O custo de cada sessao e rateado pelos dias que ela durou. Sem isso, sessoes longas jogariam
todo o valor no dia em que terminaram e criariam picos falsos.

## Licenca

MIT.
