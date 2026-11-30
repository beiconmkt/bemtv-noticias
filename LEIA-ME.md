# BemTV Conteúdo: notícias e entretenimento para as TVs

Canal automático para as TVs verticais da BemTV (1080×1920), feito para entrar **entre os anúncios**: cada vez que o SignX abre a página, ela mostra **uma peça de 10 a 15 segundos**. Na próxima entrada, depois do anúncio, já vem a peça seguinte. Não repete em sequência e não volta para o começo.

## O que passa na tela

| Peça | O que mostra |
|---|---|
| **Notícia** | Foto grande, selo (Cunha, Região, Brasil, Mundo), manchete, resumo, fonte e há quanto tempo saiu |
| **Quiz** | Pergunta com 3 opções e contagem regressiva; nos últimos 4 s acende a resposta certa com uma explicação |
| **Curiosidade** | "Você sabia?" em fundo amarelo: Cunha, natureza, espaço, corpo humano, Brasil |
| **Dica** | Saúde, segurança, casa, dinheiro e bem-estar |
| **Pergunta** | Pergunta para o público responder no Instagram @bemtv.midia (gera interação no perfil) |
| **Tempo** | Temperatura agora em Cunha e previsão de 3 dias |
| **Anuncie** | "Sua marca nesta tela", com o WhatsApp |

Ordem padrão (`mix`): notícia, quiz, notícia, curiosidade, notícia, tempo, notícia, dica, notícia, pergunta, notícia, anuncie. Nas notícias, Cunha aparece 3 vezes para cada notícia do Brasil ou do mundo.

## Fotos das notícias

Toda notícia sai com foto. O coletor procura nesta ordem:

1. **Agência Brasil:** a foto da própria matéria (reprodução livre citando a fonte).
2. **Fotos próprias:** o que você colocar em `site/fotos/cunha/` (notícias de Cunha) e `site/fotos/geral/` (reserva para qualquer notícia). JPG na horizontal, de 1600 px de largura ou mais. É o jeito de ter Cunha com cara de Cunha.
3. **Pexels** (com chave grátis, recomendado): fotos profissionais pelo assunto da notícia.
4. **Wikimedia Commons** (sem cadastro): fotos reais da cidade citada (Cunha, Aparecida, Taubaté…).

As fotos de banco aparecem com "Imagem ilustrativa · Foto: autor" no canto, como fazem os portais.

**Por que não usar a foto do g1 ou da Folha?** Ela tem direito autoral do jornal, e usar numa rede de anúncios paga é arriscado. Se mesmo assim você quiser, mude `"fotos_do_veiculo"` para `true` no `config.json`, sabendo do risco.

## Colocar no ar (uma vez só, uns 15 minutos)

1. Crie uma conta grátis em github.com e um repositório **público** chamado `bemtv-noticias`.
2. Envie todos os arquivos desta pasta para ele ("Add file › Upload files"; arraste tudo, inclusive a pasta `.github`).
3. No repositório: **Settings › Pages › Source: GitHub Actions**.
4. Em **Actions**, abra "Atualizar notícias" e clique em **Run workflow**.
5. Em 1 ou 2 minutos o canal estará em `https://SEU-USUARIO.github.io/bemtv-noticias/`.

Depois disso as notícias se atualizam sozinhas a cada 30 minutos.

> O GitHub pausa tarefas agendadas de repositórios parados por 60 dias e avisa por e-mail. É só clicar em "Enable workflow" na aba Actions.

### Chaves opcionais (Settings › Secrets and variables › Actions › New repository secret)

| Nome | Para quê | Onde criar |
|---|---|---|
| `PEXELS_API_KEY` | Fotos melhores nas notícias | pexels.com/api (grátis) |
| `ANTHROPIC_API_KEY` | O Claude reescreve cada manchete com até 9 palavras e um resumo curto, e escolhe a foto pelo assunto. O texto passa a ser da BemTV e fica legível de longe | console.anthropic.com |

Cada notícia é reescrita uma vez só (fica guardada). O modelo está em `config.json` (`reescrita_ia.modelo`).

## Canais e links

Abra **`canais.html`** no endereço publicado (`https://SEU-USUARIO.github.io/bemtv-noticias/canais.html`): ela mostra todos os links com botão de copiar. Cada canal tem dois:

- **Tela:** `index.html?canal=<nome>`, para o SignX abrir como página web na vertical. Mostra uma peça por entrada.
- **RSS:** `feeds/<nome>.xml`, para letreiro ou widget de notícias.

| Grupo | Canais |
|---|---|
| Notícias (10) | `cunha`, `regiao`, `brasil`, `mundo`, `economia`, `esportes`, `saude`, `agro`, `cultura` (cultura e turismo), `tecnologia` (tecnologia e ciência) |
| Entretenimento | `quiz`, `curiosidade`, `dica`, `pergunta`, `ditado` |
| Serviços | `datas` (contagem regressiva para Natal, Black Friday, Dia das Mães…), `cotacao` (dólar e euro), `tempo` |
| Prontos | `mix` (tudo alternado; RSS em `feeds/tudo.xml`), `diversao` (só entretenimento) |

**Como se atualizam:** notícias, tempo e cotação a cada 30 minutos; contagem regressiva todo dia; o RSS de entretenimento mostra um grupo diferente do banco a cada dia, e a tela avança uma peça a cada entrada.

Outros parâmetros: `&dur=12` (segundos), `&letreiro=1`.

**No SignX (ou Yeloo Play):** conteúdo do tipo **página web / URL / HTML**, colocado na playlist entre os anúncios, com a mesma duração do `&dur=`. Teste numa TV e confira se cada entrada mostra uma peça diferente. Se o player não guardar a posição da página entre as entradas, ela sempre mostrará a primeira peça: me avise.

Os canais de notícia são definidos em `config.json` (`categorias` e `fontes`). As datas estão em `canais.py`. As cotações vêm da AwesomeAPI (grátis).

## Chaves opcionais (Settings › Secrets and variables › Actions no GitHub)

| Nome | Para quê |
|---|---|
| `PEXELS_API_KEY` | Fotos melhores nas notícias (grátis em pexels.com/api). Com 10 canais, faz bastante diferença |
| `ANTHROPIC_API_KEY` | O Claude reescreve as manchetes curtas, no texto da BemTV. Com 10 canais são cerca de 100 notícias, então acompanhe o custo |

## Visual

Direção natural e orgânica, para não ter cara de tela gerada por computador:

- **Fontes:** Fraunces (serifa macia, nos títulos e na palavra em itálico) e Figtree (textos). As duas são grátis no Google Fonts. A fonte do logo do Claude é exclusiva da Anthropic; a Fraunces é a alternativa livre mais próxima no espírito.
- **Cores da paisagem de Cunha:** papel `#f4ead5`, serra `#2d4f5e`, mata `#3f5a3a`, terra `#b5532f`, com o amarelo do bem-te-vi `#fdcc07` como destaque.
- **Textura:** grão de papel por cima de tudo, manchas orgânicas que mudam de forma devagar e traços feitos à mão (sublinhado e o círculo que marca a resposta do quiz).
- **Marca:** assinatura discreta no canto de cima de todas as peças: o bem-te-vi pequeno (símbolo original, em `site/marca/`) com o nome "Bem*TV*" em Fraunces e "MÍDIA" em Figtree espaçada, a 88% de opacidade. O pássaro grande só aparece no "anuncie aqui".

| Tipo | Fundo | Ilustração (traço à mão) |
|---|---|---|
| Quiz | serra | ponto de interrogação; círculo à mão na resposta certa |
| Curiosidade | papel | lupa com olho |
| Dica | mata | muda de planta no vaso |
| Pergunta | terra | balões de conversa |

As artes estão no canvas do Claude Design **BemTV Entretenimento — artes das telas** (https://claude.ai/artifact/Am13Yb7nd4AFyjg15yWgDM). Na TV, ficam em `site/arte/` (SVG). Para trocar uma, substitua o arquivo com o mesmo nome.

Esta direção é uma exceção ao Design System BemTV, que ainda define Anton, Sacramento e Inter.

## Editar o entretenimento

Tudo fica em `site/entretenimento.json`, em texto simples. Para incluir um quiz:

```json
{ "pergunta": "Qual é o maior planeta?", "opcoes": ["Saturno", "Terra", "Júpiter"], "certa": 2, "explica": "Júpiter é o maior." }
```

`certa` é a posição da resposta certa, contando do zero (0 = A, 1 = B, 2 = C). Coloque só fato de que você tem certeza.

Boas ideias para crescer: perguntas sobre o comércio parceiro (com autorização), datas da agenda de Cunha, curiosidades enviadas pelo público no Instagram.

## Ajustes das notícias (`config.json`)

- `fontes`: inclua ou tire feeds RSS.
- `filtro_tom.palavras`: o que não entra na tela (morte, crime, prisão…). O que foi barrado aparece em `fora_da_tela` no `noticias.json`.
- `regiao_prioridade` e `regiao_so_prioridade` (`true` mostra só as cidades da lista).
- `max_por_categoria` e `idade_maxima_dias`.

**Logo:** salve o `bemtv-midia-assinatura-negativo.png` do Design System BemTV como `site/logo.png`. Até lá aparece "BEM TV" em texto.

## Testar no computador

```bash
python3 coletor.py
```
```bash
python3 -m http.server 8765 --directory site
```
Abra http://localhost:8765/?dur=12. Cada recarga da página mostra a peça seguinte.

## Cuidados

- Revise de vez em quando o que entrou na tela: nenhum filtro automático acerta 100%.
- Crédito da fonte e do fotógrafo aparece sempre; não tire.
