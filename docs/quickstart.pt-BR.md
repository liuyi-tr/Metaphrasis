# Metaphrasis: início rápido

[English (guia completo)](../README.md) · [简体中文 (guia completo)](../README.zh-CN.md)

Metaphrasis é uma pequena ferramenta para Windows 10 / 11.

- Um texto na tela que você não entende: contorne-o com o mouse e ele é traduzido ali mesmo.
- Algo que você acabou de digitar: pressione uma tecla e ele passa para o idioma da outra pessoa.

Funciona com a sua própria chave de API de IA, de qualquer idioma para qualquer idioma.

## Comece em três passos

1. **Baixar.** Baixe `Metaphrasis-<versão>-win64.zip` em [Releases](../../../releases/latest), descompacte onde quiser e dê um duplo clique em `start.bat`. Nada é instalado; para remover, basta apagar a pasta. Um pequeno ícone aparece no canto inferior direito da tela.
2. **Informar a chave.** Clique com o botão direito nesse ícone, abra **API provider**, clique na empresa de IA que você usa e cole a chave.
3. **Usar.**
   - **Alt + ~**: contorne com o mouse o texto que você não entende.
   - **Alt + 1**: escreva sua mensagem no seu idioma em uma caixa de texto e depois pressione.

## Escolher os idiomas

Clique com o botão direito no ícone. **Target language**: o idioma para o qual o texto da tela é traduzido (no início é inglês; escolha **Português**). **Convert typed text to**: o idioma para o qual suas mensagens são convertidas.

## Bom saber

- Em um teclado americano, `~` é a tecla abaixo de Esc. Se Alt + ~ não responder no seu teclado, escolha outra combinação: abra `config.ini` na pasta `app`, altere a linha `capture = Alt+~` em `[hotkey]` (por exemplo, para `capture = Ctrl+Alt+T`) e reinicie o programa.
- Os menus do programa estão em inglês (também existem em chinês, japonês e coreano).
- Esta página é apenas um início rápido. Modelos, custos, configurações, privacidade e solução de problemas: veja o [guia completo (em inglês)](../README.md).
