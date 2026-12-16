# Monitor de ingressos: IEM Rio 2027

Verifica a página oficial da ESL e o RSS do Dust2 Brasil e avisa no celular pelo ntfy.
Não acessa o Ticketmaster, cujos termos de uso proíbem crawling. A compra é manual.

## 1. Celular
1. Instale o app **ntfy** (Android ou iPhone).
2. Assine um tópico com nome difícil de adivinhar, por exemplo `iem-rio-` seguido de letras aleatórias. Quem souber o nome lê os avisos.
3. Nas configurações do celular, libere notificações e som para o ntfy, inclusive no Não Perturbe.

## 2. Rodar 24 h no GitHub (sem PC ligado)
1. Crie um repositório **público** (no privado, rodar a cada 5 min estoura a cota grátis) e envie estes arquivos, incluindo a pasta oculta `.github`.
2. Em *Settings > Secrets and variables > Actions*, crie o secret `NTFY_TOPICO` com o nome do tópico.
3. Em *Actions > Monitor IEM Rio > Run workflow*, marque "teste" e rode. O celular deve tocar.
4. Rode de novo sem marcar. Deve chegar "Monitor IEM Rio ligado". Depois disso ele segue sozinho.

O GitHub pode atrasar execuções agendadas, então 5 min é o melhor caso.

## 3. Ou no PC, em janela de terminal
Windows (PowerShell):

    $env:NTFY_TOPICO="seu-topico"
    python monitor.py --teste
    python monitor.py --loop 120

Linux/macOS:

    NTFY_TOPICO=seu-topico python3 monitor.py --loop 120

## Avisos
- **Prioridade máxima:** ingresso passou de esgotado para aberto, ou surgiu um novo aberto.
- **Alta:** notícia sobre ingressos do IEM; ou uma fonte falhou 3 vezes seguidas.
- **Baixa:** sinal de vida semanal. Se ele parar de chegar, o monitor parou.
