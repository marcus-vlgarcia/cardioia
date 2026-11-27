# Validação técnica e demonstração integrada

A compilação e a demonstração integrada foram realizadas em 19/10/2026. O
fluxo revisado e seus testes automatizados foram verificados em 27/10/2026.

## Firmware

O projeto foi compilado com PlatformIO 6.2.0, plataforma Espressif32 6.12.0 e
framework Arduino para `esp32dev`. A compilação terminou sem erros.

| Recurso | Resultado da compilação |
| --- | --- |
| RAM estática estimada | 64.864 bytes de 327.680 bytes (19,8%) |
| Flash estimada | 752.197 bytes de 1.310.720 bytes (57,4%) |

A fila de 1.000 leituras está incluída nesse consumo de RAM. Há margem no
protótipo, mas a capacidade deve voltar a ser medida sempre que a estrutura da
amostra ou as bibliotecas forem alteradas.

## Arquivos e integração

O comando `python fase3/scripts/verificar_fase3.py` confirmou:

- presença do ESP32, DHT22 e botões no circuito;
- conexões mínimas do diagrama;
- implementação da fila limitada, MQTT e reconexão espaçada;
- consistência do tópico entre ESP32 e Node-RED;
- presença de gráfico, gauges, alerta e casos de teste no dashboard;
- existência e extensão mínima dos relatórios.

A função JavaScript exportada no fluxo também é exercitada por
`node fase3/scripts/testar_fluxo_nodered.js`, sem depender de Wokwi ou broker.
O teste cobre dez cenários: leitura normal, leitura em alerta, salto de
sequência, zero BPM com e sem alerta de temperatura e cinco tipos de payload
inválido. Os dez comportamentos esperados foram confirmados.

O export revisado também foi carregado em uma instância temporária do
Node-RED 5.0.8 com `node-red-dashboard` 3.6.6. O fluxo iniciou sem erro, o
nó MQTT se conectou ao broker configurado e a rota `/ui` respondeu. Essa
verificação confirma a importação e a conexão, mas não substitui as capturas
de tela da simulação com sensores e fila offline.

O verificador geral `python scripts/verificar_entrega.py` também terminou sem
erros para as Fases 1, 2 e 3.

## Demonstração integrada

O projeto público do Wokwi foi executado com `Wokwi-GUEST`, o broker
`broker.hivemq.com:1883` e o tópico `cardioia/pulseia/v1/telemetria`. O Monitor
Serial registrou mensagens com o prefixo `[MQTT] Publicado`. Em paralelo, o
Node-RED se conectou ao mesmo tópico e mostrou as leituras recebidas no painel:
temperatura de 36,7 °C, umidade de 55%, BPM igual a 0 e fila Edge vazia. Isso
confirma o caminho completo Wokwi → MQTT → Node-RED. O fluxo e os valores
observados estão detalhados em [registro_execucao.md](registro_execucao.md).

O alerta também foi validado com o caso de teste explícito do fluxo: 126 BPM,
38,2 °C e três pendências na fila resultaram no texto `ALERTA SIMULADO`. Esse
teste confirma a regra de interface; não deve ser confundido com uma leitura
clínica nem com uma publicação física do sensor.

## Validação da revisão após o feedback

O firmware da branch `fase3-melhorias` foi compilado do zero com PlatformIO
6.1.18 e Espressif32 6.12.0. O binário usou 77.692 bytes de RAM estática (23,7%)
e 770.693 bytes de flash (58,8%). A compilação também verificou os exemplos de
BPM no código, incluindo 12 pulsos em uma janela de 12 segundos, que resultam
em 60 BPM.

O verificador da Fase 3 passou, assim como os 16 cenários do fluxo Node-RED.
Os seis cenários adicionais cobrem o horário de coleta, a série de amostras
recuperadas, a estimativa de horário sem sincronização do relógio, as falhas
total e parcial do DHT22 e a rejeição de uma idade de amostra inválida.
Os testes verificam que amostras recuperadas preservam os medidores e o
alerta atuais, e que o BPM continua disponível quando o DHT22 falha.

Uma auditoria posterior acrescentou dois cenários ao fluxo, somando 18.
O painel mantém os medidores e o alerta atuais quando o broker atrasa
uma mensagem ou quando uma leitura com horário UTC chega fora de ordem.
A leitura fora de ordem também preserva o contador usado para detectar
lacunas. O firmware foi recompilado após colocar a marcação de cada pulso
sob a mesma trava usada para fechar a janela de BPM. A compilação auditada
usou 77.692 bytes de RAM estática e 770.689 bytes de flash. O fluxo revisado
também iniciou em uma instância local, com resposta HTTP na rota `/ui`.

As capturas e a integração com o broker descritas acima são da entrega
avaliada. A revisão também foi executada com Wokwi, MQTT e Node-RED em
27/11/2026. Os cenários e as mensagens recebidas estão no
[registro da validação integrada](validacao_integrada_revisao.md).

## Limites da validação

A compilação e a demonstração comprovam este protótipo acadêmico, não a
confiabilidade de um dispositivo médico. As [capturas da execução](../evidencias/)
documentam o modo offline e a retomada das publicações. Em produto real, seriam necessários
sensores validados, persistência física, confirmação de entrega pelo servidor,
TLS, autenticação e avaliação clínica.
