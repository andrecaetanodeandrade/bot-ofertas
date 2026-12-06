# Bot de Ofertas — Shopee + Mercado Livre → Telegram + Instagram

Roda sozinho 3x por dia (9h, 13h e 19h) no GitHub, de graça.

- **Shopee:** automático. Busca, filtra (desconto, nota, vendas, comissão) e já vem com seu link de afiliado.
- **Mercado Livre:** semiautomático. Você cola os links em `fila_mercadolivre.csv` e o bot publica 1 por rodada.
- Não repete produto por 15 dias e registra tudo em `publicacoes.csv`.

---

## Passo 1 — Contas de afiliado
1. **Shopee:** cadastre-se em affiliate.shopee.com.br. Depois de aprovado, abra **Open API** no painel e copie o **App ID** e o **App Secret**.
2. **Mercado Livre:** cadastre-se no Programa de Afiliados e Criadores. Os links você gera na Central (botão Compartilhar) ou no app.

## Passo 2 — Telegram
1. Crie o **canal** (público, ex.: `@achadinhosdodia`).
2. No Telegram, fale com **@BotFather** → `/newbot` → guarde o **token**.
3. Adicione o bot como **administrador** do canal (com permissão de postar).

## Passo 3 — GitHub
1. Crie uma conta em github.com e um **repositório privado** (ex.: `bot-ofertas`).
2. Envie todos estes arquivos (botão **Add file → Upload files**) e crie `.github/workflows/postar.yml` pelo **Create new file**.
3. Vá em **Settings → Secrets and variables → Actions → New repository secret** e crie:

| Nome | Valor |
|---|---|
| `SHOPEE_APP_ID` | App ID da Shopee |
| `SHOPEE_SECRET` | App Secret da Shopee |
| `TELEGRAM_TOKEN` | token do BotFather |
| `TELEGRAM_CANAL` | `@nomedoseucanal` |

> As chaves ficam só nos Secrets. Não coloque em nenhum arquivo nem mande em chat.

4. Aba **Actions** → "Postar ofertas" → **Run workflow** pra testar na hora.

## Passo 4 — Instagram (quando quiser ligar)
Link em legenda do Instagram **não é clicável**, então o Instagram aqui funciona como vitrine: a foto mostra a oferta e o link da bio leva pro canal do Telegram.
1. Transforme a conta em **profissional** (Criador ou Empresa) e ligue a uma **Página do Facebook**.
2. Crie um app em developers.facebook.com com permissão de publicar conteúdo no Instagram e gere um token de longa duração.
3. Crie os Secrets `IG_USER_ID` e `IG_TOKEN` e mude `instagram: ativo: true` no `config.yaml`.

## Mercado Livre — como alimentar a fila
Edite `fila_mercadolivre.csv` direto no GitHub (ícone de lápis):
```
link,titulo,preco,preco_antigo,imagem
https://mercadolivre.com/sec/XXXX,Panela Elétrica 6L,"299,90","449,90",
```
`imagem` é opcional (com imagem o post sai com foto). Publicados saem da fila sozinhos.

## Ajustes no config.yaml
- `palavras_chave`: o que buscar na Shopee (seu nicho!).
- `desconto_minimo`, `nota_minima`, `vendas_minimas`: rigor dos filtros.
- `ofertas_por_rodada`: quantas por horário.
- Horários: em `.github/workflows/postar.yml` (estão em UTC: 12 = 9h de Brasília).

## Testar no computador (opcional)
```
pip install -r requirements.txt
python main.py --teste
```
