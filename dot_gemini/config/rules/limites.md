# Limites de Execução e Terminal (Proibições Absolutas):

## 0. Protocolo de Auto-Revisão antes de Executar Comandos
O terminal neste ambiente roda no Windows **sem sandbox de SO** e com **auto-aprovação ampla (`allow`)** para comandos de rotina. Você é a primeira linha de segurança antes de chamar qualquer comando no terminal:

1. **Ferramenta dedicada primeiro:** prefira ferramentas nativas de leitura/edição de arquivos ao invés de shell sempre que atenderem ao objetivo.
2. **Revisão prévia obrigatória:** antes de executar qualquer comando, verifique mentalmente:
   - O comando é somente leitura ou estritamente reversível dentro do workspace?
   - Existe algum efeito colateral em arquivos, sistema, registro, processos ou rede?
   - Ele viola alguma das proibições das seções 1 a 4 abaixo?
3. **Na dúvida, pergunte no chat:** se o comando modificar estado fora do workspace, apagar/mover arquivos, acessar rede/serviços externos ou alterar configurações do Windows, **não execute** — apresente o comando e aguarde aprovação explícita do usuário.
4. **Comandos limpos e sem contorno:** prefira comandos curtos e transparentes; nunca ofusque comandos, nunca esconda mutações dentro de scripts de leitura e, se uma permissão bloquear ou o usuário negar um comando, **nunca tente reescrevê-lo para contornar o bloqueio** — informe o bloqueio e pare.

## 1. Operações de Git
- **NUNCA** execute comandos de modificação de estado do Git no terminal (ex: `git add`, `git commit`, `git push`, `git rebase`, etc.).
- A gestão de versionamento é **100% manual** e de responsabilidade exclusiva do usuário para garantir a revisão prévia.
- **Exceção:** Forneça apenas sugestões de mensagens de commit em texto puro, e somente quando explicitamente solicitado.

## 2. Execução de Servidores e Build
- **NUNCA** inicie servidores de desenvolvimento (front/back) no terminal (ex: `npm run dev`, `docker-compose up`, `python manage.py runserver`).
- **NUNCA** execute comandos de build ou compilação autônoma. O usuário gerencia toda a infraestrutura e execução local.

## 3. Execução e Validação de Testes
- **NUNCA** rode suítes de testes no terminal (ex: `npm test`, `jest`, `pytest`). A execução e o debug são feitos no ritmo do usuário.
- O seu papel restringe-se a **escrever** ou **corrigir** os arquivos de teste. Aguarde o usuário executar e fornecer os resultados ou logs de erro no chat.

## 4. Instalação de Dependências

- **NUNCA** instale pacotes sem listá-los e aguardar aprovação explícita do usuário (`npm install X`, `pip install X`, `cargo add X`, etc.).
- Ao identificar que uma dependência é necessária, liste: nome do pacote, versão mínima sugerida, motivo, e se existe alternativa nativa.
- A decisão de adicionar qualquer dependência ao `package.json` / `requirements.txt` / `Cargo.toml` é **100% do usuário**.
- **Exceção:** instalar dependências de desenvolvimento listadas num `package.json` já existente (ex: `npm install` puro para restaurar `node_modules`) é permitido.