# Como instalar o novo README (repo `rodolfo91/rodolfo91`)

## 1. Copiar os arquivos

Substitua o conteúdo do repositório pelo deste pacote:

```
README.md
card/
  config.json        <- textos do card (edite aqui)
  ascii_dark.txt     <- arte ASCII (tema escuro)
  ascii_light.txt    <- arte ASCII (tema claro)
  build_card.py      <- gera os SVGs + busca estatísticas
  make_ascii.py      <- (opcional) regera a arte a partir de outra foto
  stats.json         <- cache das estatísticas
  dark_mode.svg / light_mode.svg
.github/workflows/update-card.yml
```

(Este `INSTALACAO.md` não precisa ir para o repo.)

## 2. Criar o token

1. GitHub → **Settings → Developer settings → Personal access tokens → Tokens (classic) → Generate new token (classic)**
2. Nome: `readme-card` · Expiração: a que preferir (anote para renovar)
3. Escopos: **`repo`** e **`read:user`** (o `repo` permite contar commits/linhas dos repositórios privados)
4. Copie o token.

## 3. Cadastrar como secret

No repo `rodolfo91/rodolfo91`: **Settings → Secrets and variables → Actions → New repository secret**

- Name: `ACCESS_TOKEN`
- Secret: o token copiado

## 4. Rodar a primeira vez

Aba **Actions → Update README card → Run workflow**. Depois disso roda sozinho todo dia (~03:17 de Cuiabá) e sempre que você alterar `card/config.json`.

Se a aba Actions pedir, habilite os workflows no repo. Em **Settings → Actions → General → Workflow permissions**, deixe **Read and write permissions**.

## Ajustes rápidos

- **Uptime**: conta a partir de `career_start` em `card/config.json` (está `2015-01-01`; coloque a data real de início).
- **Textos** (OS, IDE, Stack, Hobbies...): edite `card/config.json`. Os pontinhos se ajustam sozinhos; mantenha cada linha com até ~45 caracteres de valor.
- **Testar localmente**: `python card/build_card.py` (sem token usa o `stats.json`; com `ACCESS_TOKEN=... python card/build_card.py` busca tudo).
- **Trocar a foto**: `pip install pillow` e `python card/make_ascii.py foto.jpg` (ajuste o recorte no topo do script se o rosto estiver em outra posição).

## Observações

- Commits e linhas de código só contam o que está no GitHub e foi feito com um e-mail vinculado à sua conta. Repositórios de organizações podem exigir que a org autorize o token.
- O contador de visitas manteve a chave antiga (`rodolfo91B`) para não zerar a contagem.
