[README.md](https://github.com/user-attachments/files/35656884/README.md)
# Minha Vaga

O Minha Vaga é um aplicativo para Windows que encontra os e-mails de emprego que pedem sua atenção. Ele identifica avanços em candidaturas e questionários de processos seletivos de qualquer área. Para anúncios de **vagas novas**, o filtro procura oportunidades de tecnologia e da área administrativa.

No painel, você pode revisar as mensagens de hoje, dos últimos 7 dias ou dos últimos 15 dias e abrir a conversa original no Gmail. A automação de logon também pode enviar avisos a um canal do Discord. A classificação usa regras e palavras-chave em português e inglês.

## Experimente com uma caixa fictícia

Com Python 3.10 ou superior, abra um terminal na pasta do projeto e execute:

```powershell
python -m pip install pywebview pywin32
python dashboard.py --demo
```

A demonstração funciona sem conta de e-mail ou webhook. Para conferir um resultado reproduzível, escolha **15 dias**, marque **Incluir e-mails já lidos** e clique em **Testar com exemplos**. Dos sete e-mails fictícios, seis aparecem como relevantes. O sétimo é um cupom de compras.

## Use sua conta do Gmail

Ao abrir o executável, use a tela **Entrar no painel**. Para conectar um novo Gmail, informe o endereço do Gmail e a senha de aplicativo do Google e clique em **Conectar conta**. O painel verifica o acesso antes de salvar a credencial no Gerenciador de Credenciais do usuário do Windows. Nas próximas aberturas, escolha **Continuar como** para usar a conta salva. A opção **Explorar demonstração** abre os exemplos sem Gmail. Dentro do painel, abra **Gerenciar conta** para trocar de endereço. Use **Desconectar** para remover a senha salva. O agendamento da mesma instalação utiliza a conta selecionada.

Se a senha do Gmail ou o webhook ainda estiverem no `.env` de uma versão anterior, execute `python minha_vaga.py --proteger-credenciais` na pasta dessa instalação. O comando importa as credenciais para o Gerenciador de Credenciais e remove as entradas sigilosas do arquivo. Uma conta já conectada no painel tem prioridade sobre a senha do arquivo.

Para cadastrar ou trocar o webhook, conecte o Gmail no painel e execute `python minha_vaga.py --configurar-discord`. Cole a URL quando o terminal pedir. O webhook fica associado ao Gmail conectado e é usado pelo agente no Python. Mantenha apenas configurações como o endereço de e-mail no `.env`.

| Como você usa | Quais e-mails entram | O que acontece no Gmail |
| --- | --- | --- |
| **Buscar e-mails** | Não lidos do período escolhido, com a opção de incluir os já lidos | Consulta em modo de leitura, que pode ser repetida |
| **Abrir o painel com a conta configurada** | Novidades não lidas recebidas após a ativação | Cada mensagem analisada é marcada como lida |
| **Executar a automação de logon** | Novidades não lidas após a ativação e avisos pendentes de envio | Marca os e-mails analisados como lidos e envia os avisos relevantes ao Discord, quando configurado |

Execute `instalar_agendamento.cmd` uma vez para registrar a automação. Para acioná-la manualmente, use `rodar_minha_vaga.cmd`. O resumo fica em `resultados.txt` e o registro da execução em `ultima-execucao.log`.

## Testes offline

Na raiz do projeto, após instalar o pywebview, execute:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

A suíte usa mensagens fictícias e IMAP simulado para verificar os limites dos períodos, a inclusão dos e-mails lidos, o comportamento da consulta manual e a integração com o painel.

## Gerar o executável

No Windows, execute `compilar.bat` para instalar as dependências de compilação e gerar `dist\Minha Vaga.exe`. O script também copia o executável para a pasta do projeto. Para usar uma conta real, conecte o Gmail na tela de login.

## Onde encontrar cada parte

- `dashboard.py` conecta a interface HTML ao Python com pywebview.
- `ui/` contém a interface, os estilos, o JavaScript e as fontes.
- `minha_vaga.py` reúne a consulta IMAP, a classificação e o envio ao Discord.
- `exemplos.py` contém os e-mails fictícios da demonstração.
- `tests/` contém a suíte de testes.

O modelo de configuração compartilhável é `.env.example`. O `.gitignore` da pasta exclui as credenciais locais, a fila SQLite, os históricos de processamento, os relatórios e os executáveis gerados.
