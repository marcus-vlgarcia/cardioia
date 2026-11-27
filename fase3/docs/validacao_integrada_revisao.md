# Validação integrada da revisão da Fase 3

A execução de 27/11/2026 usou o firmware do commit `146979f` no Wokwi Web e
o fluxo do mesmo commit em uma instância local do Node-RED com Dashboard 3.6.6.
O broker foi o HiveMQ público. O tópico temporário
`cardioia/pulseia/v1/validacao-146979f` e o identificador fictício
`FASE3_REV_146979F` separaram as mensagens deste ensaio das da demonstração
publicada.

| Cenário | Resultado observado |
| --- | --- |
| Comunicação online | O Node-RED recebeu uma leitura atual de 36,7 °C e 55% de umidade com horário UTC de coleta. O painel exibiu os dois medidores. |
| Coleta offline e reconexão | O serial mostrou o crescimento da fila durante a interrupção. O Node-RED recebeu as sequências 3 a 6 como recuperadas, com 48, 48, 66 e 66 BPM. Os horários de coleta estavam espaçados em cinco segundos, embora as mensagens tenham chegado quase juntas. A série Recuperada exibiu esses pontos e os indicadores atuais mantiveram seus valores. A fila chegou a zero e o contador de descarte permaneceu em zero. |
| DHT22 indisponível | Em uma segunda execução, o fio de dados entre o DHT22 e o GPIO 15 foi removido do circuito temporário do Wokwi. Com o botão de pulso acionado, o Node-RED recebeu temperatura e umidade como `null` e mostrou 96 BPM com indicação de que as duas grandezas estavam indisponíveis. Os medidores conservaram as últimas leituras válidas. |

O [registro MQTT recebido no Node-RED](../evidencias/revisao/mqtt_recebido.jsonl)
contém os payloads dos dois cenários de circuito. O campo `recebida_em` vem
do log local do Node-RED, e `coletada_em_ms` vem do firmware em milissegundos
UTC. As sequências reiniciam na segunda execução.
