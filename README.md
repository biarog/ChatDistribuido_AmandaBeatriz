# Aplicação de Chat Distribuído

Uma aplicação de chat distribuído em tempo real, desenvolvida como projeto final da disciplina de Sistemas Distribuídos.

A aplicação utiliza **Flask**, **Redis**, **Server-Sent Events (SSE)**, **Docker** e **Kubernetes** para permitir a comunicação entre usuários conectados a diferentes instâncias da aplicação.

## Sumário

- [Visão geral](#visão-geral)
- [Arquitetura](#arquitetura)
- [Tecnologias](#tecnologias)
- [Funcionalidades](#funcionalidades)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Primeiros passos](#primeiros-passos)
- [Execução com Docker Compose](#execução-com-docker-compose)
- [Endpoints da API](#endpoints-da-api)
- [Gerenciamento distribuído de mensagens](#gerenciamento-distribuído-de-mensagens)
- [Gerenciamento de presença](#gerenciamento-de-presença)
- [Testes](#testes)
- [Implantação no Kubernetes](#implantação-no-kubernetes)
- [Limitações](#limitações)

## Visão geral

Este projeto implementa um sistema de chat distribuído no qual várias instâncias da aplicação Flask compartilham um banco de dados Redis.

Os usuários podem criar salas de bate-papo, enviar e excluir mensagens, receber eventos em tempo real e acompanhar o status online de outros usuários.

O principal objetivo é demonstrar conceitos de aplicações distribuídas, incluindo:

- Estado compartilhado entre réplicas da aplicação.
- Comunicação entre instâncias.
- Operações atômicas e sequenciamento de mensagens.
- Requisições idempotentes.
- Entrega de eventos em tempo real.
- Gerenciamento distribuído da presença dos usuários.
- Orquestração de contêineres e escalabilidade horizontal.

## Arquitetura

A aplicação segue uma arquitetura com múltiplas instâncias.

```text
                    Clients
                       |
                Flask Service
                       |
             +---------+---------+
             |                   |
       Flask Instance 1    Flask Instance 2
             |                   |
             +---------+---------+
                       |
                  Redis
             +---------+---------+
             |         |         |
          Messages  Pub/Sub   Presence
             |         |         |
             +---------+---------+
```

Todas as instâncias do Flask se conectam ao mesmo serviço Redis.

O Redis é responsável por armazenar o estado compartilhado da aplicação e distribuir eventos por meio de Pub/Sub.

Quando um cliente envia uma mensagem para uma instância do Flask, a mensagem é armazenada no Redis e publicada no canal de eventos da sala. As outras instâncias do Flask recebem o evento e o encaminham aos clientes conectados a elas por meio de SSE.

Isso permite que usuários conectados a réplicas diferentes se comuniquem sem exigir comunicação direta entre as instâncias do Flask.

## Tecnologias

| Tecnologia | Finalidade |
|---|---|
| Python 3.12 | Linguagem da aplicação |
| Flask | API HTTP e aplicação web |
| Redis 7 | Armazenamento compartilhado e Pub/Sub |
| Scripts Lua do Redis | Operações distribuídas atômicas |
| Server-Sent Events | Entrega de eventos em tempo real |
| Gunicorn | Servidor WSGI para produção |
| Docker | Contêineres |
| Docker Compose | Ambiente local com múltiplos contêineres |
| Kubernetes | Orquestração de contêineres |
| Minikube | Cluster Kubernetes local |
| pytest | Testes automatizados |
| uv | Gerenciamento de dependências e ambientes Python |

## Funcionalidades

### Salas de bate-papo

- Criar salas com identificadores únicos.
- Listar salas existentes.
- Excluir salas.
- Recuperar o histórico de mensagens das salas.

### Mensagens

- Enviar mensagens para salas de bate-papo.
- Atribuir números sequenciais às mensagens.
- Recuperar o histórico de mensagens.
- Recuperar mensagens posteriores a um determinado número de sequência.
- Excluir mensagens por meio de exclusão lógica (tombstones).

As mensagens excluídas mantêm seu número de sequência e as informações de exclusão, permitindo que os clientes mantenham históricos consistentes.

### Comunicação em tempo real

A aplicação utiliza Redis Pub/Sub e Server-Sent Events.

Os clientes se conectam a:

`GET /rooms/{room_id}/events`

O endpoint SSE oferece suporte à reprodução de eventos usando IDs de eventos e o cabeçalho `Last-Event-ID`.

Os eventos suportados incluem:

- `message`
- `delete`
- `online`
- `offline`

### Idempotência

A criação de mensagens exige um cabeçalho `Idempotency-Key`.

A mesma chave e o mesmo corpo de requisição retornam a mensagem original, em vez de criar outra.

A reutilização de uma chave com um corpo de requisição diferente retorna HTTP `422`.

Isso evita mensagens duplicadas quando os clientes repetem requisições.

### Presença dos usuários

Os clientes enviam requisições de heartbeat periodicamente para indicar que estão online.

O intervalo do heartbeat é de 10 segundos, e o tempo limite de presença é de 30 segundos.

Quando um usuário deixa de enviar heartbeats e seu prazo expira, a aplicação remove sua presença e transmite um evento `offline`.

As operações atômicas do Redis impedem que várias instâncias da aplicação gerem notificações `offline` duplicadas para a mesma expiração.

## Estrutura do projeto

```text
ChatDistribuido_AmandaBeatriz/
├── pyproject.toml
├── uv.lock
├── README.md
└── chat_distribuido/
    ├── app/
    │   ├── __init__.py
    │   ├── routes.py
    │   ├── redis_client.py
    │   ├── rooms.py
    │   ├── messages.py
    │   ├── presence.py
    │   ├── events.py
    │   ├── templates/
    │   └── static/
    ├── tests/
    │   ├── conftest.py
    │   ├── test_rooms.py
    │   ├── test_messages.py
    │   ├── test_idempotency.py
    │   ├── test_presence.py
    │   ├── test_distributed.py
    │   └── test_sse.py
    ├── scripts/
    │   ├── demo.sh
    │   ├── presence_cleanup.py
    │   └── load_test.py
    ├── k8s/
    │   ├── flask-deployment.yaml
    │   ├── flask-service.yaml
    │   ├── redis-deployment.yaml
    │   ├── redis-service.yaml
    │   ├── configmap.yaml
    │   └── hpa.yaml
    ├── Dockerfile
    ├── docker-compose.yml
    ├── config.py
    └── run.py
```

## Primeiros passos

### Pré-requisitos

Instale as seguintes ferramentas:

- Python 3.12
- uv
- Docker
- Docker Compose
- kubectl
- Minikube (para implantação local do Kubernetes)

### Instalar dependências

A partir da raiz do repositório:

```bash
uv sync
```

Isso instala as dependências declaradas em `pyproject.toml` e utiliza `uv.lock` para reproduzir o ambiente.

### Executar o Redis localmente

Por padrão, a aplicação espera que o Redis esteja disponível em `localhost:6379`.

Por exemplo, utilizando Docker:

```bash
docker run -d \
    --name chat-redis \
    -p 6379:6379 \
    redis:7-alpine
```

### Executar a aplicação Flask

A partir do diretório `chat_distribuido`:

```bash
uv run python run.py --port 5000
```

A aplicação estará disponível em:

`http://localhost:5000`

## Execução com Docker Compose

O Docker Compose inicia um contêiner Redis e duas instâncias da aplicação Flask.

A partir da raiz do repositório:

```bash
docker-compose -f chat_distribuido/docker-compose.yml up -d --build
```

Verifique os contêineres em execução:

```bash
docker-compose -f chat_distribuido/docker-compose.yml ps
```

As instâncias da aplicação estarão disponíveis em:

| Instância | Endereço |
|---|---|
| Flask 1 | http://localhost:5001 |
| Flask 2 | http://localhost:5002 |

As duas instâncias se conectam ao mesmo contêiner Redis.

Interrompa o ambiente:

```bash
docker-compose -f chat_distribuido/docker-compose.yml down
```

Para também remover o volume persistente do Redis:

```bash
docker-compose -f chat_distribuido/docker-compose.yml down -v
```

## Endpoints da API

Todos os endpoints utilizam JSON, salvo indicação em contrário.

| Método | Endpoint | Descrição |
|---|---|---|
| POST | `/rooms` | Criar uma sala |
| GET | `/rooms` | Listar salas |
| DELETE | `/rooms/{room_id}` | Excluir uma sala |
| POST | `/rooms/{room_id}/messages` | Enviar uma mensagem |
| GET | `/rooms/{room_id}/messages` | Recuperar o histórico de mensagens |
| DELETE | `/rooms/{room_id}/messages/{message_id}` | Excluir uma mensagem |
| GET | `/rooms/{room_id}/events` | Inscrever-se para receber eventos em tempo real |
| POST | `/rooms/{room_id}/heartbeat` | Enviar um heartbeat de presença |
| GET | `/rooms/{room_id}/presence` | Recuperar a lista de usuários online |

### Criar uma sala

```bash
curl -X POST http://localhost:5001/rooms \
    -H "Content-Type: application/json" \
    -d '{"name":"General"}'
```

### Enviar uma mensagem

```bash
curl -X POST http://localhost:5001/rooms/ROOM_ID/messages \
    -H "Content-Type: application/json" \
    -H "Idempotency-Key: unique-request-key" \
    -d '{"username":"Alice","text":"Hello!"}'
```

### Recuperar o histórico de mensagens

```bash
curl http://localhost:5001/rooms/ROOM_ID/messages
```

Para recuperar mensagens posteriores a um número de sequência:

```bash
curl "http://localhost:5001/rooms/ROOM_ID/messages?after_seq=10"
```

### Inscrever-se para receber eventos

```bash
curl -N http://localhost:5001/rooms/ROOM_ID/events
```

### Enviar um heartbeat

```bash
curl -X POST http://localhost:5001/rooms/ROOM_ID/heartbeat \
    -H "Content-Type: application/json" \
    -d '{"username":"Alice"}'
```

### Recuperar usuários online

```bash
curl http://localhost:5001/rooms/ROOM_ID/presence
```

## Gerenciamento distribuído de mensagens

O Redis é utilizado como camada de estado compartilhado e coordenação.

A aplicação utiliza estruturas de dados do Redis para gerenciar:

- Metadados das salas.
- Histórico de mensagens.
- Números de sequência das mensagens.
- Números de sequência dos eventos e histórico de eventos.
- Presença dos usuários.
- Registros de idempotência.

Scripts Lua são utilizados em operações críticas que precisam ser executadas atomicamente.

A criação de mensagens combina a atribuição de sequência, o armazenamento da mensagem, a inserção no histórico de eventos e a publicação do evento em uma única operação atômica.

Isso impede que requisições simultâneas, processadas por diferentes instâncias do Flask, atribuam números de sequência conflitantes ou publiquem eventos de mensagem incompletos.

O Redis Pub/Sub distribui eventos entre as réplicas da aplicação.

## Gerenciamento de presença

Cada cliente envia periodicamente um heartbeat a cada 10 segundos.

A aplicação armazena o registro de data e hora da última atividade de cada usuário em um conjunto ordenado do Redis. Usuários que não enviam um heartbeat em até 30 segundos são considerados offline.

Os usuários expirados são detectados por meio de dois mecanismos:

- Limpeza sob demanda, quando a lista de usuários online é solicitada.
- Um processo opcional de limpeza em segundo plano, implementado em `scripts/presence_cleanup.py`, que verifica as salas registradas a cada 5 segundos.

O processo em segundo plano não é iniciado automaticamente pelo Docker Compose e deve ser iniciado separadamente:

```bash
uv run python scripts/presence_cleanup.py
```

Uma operação atômica do Redis garante que apenas uma operação de limpeza remova um usuário expirado e publique o evento `offline` correspondente.

## Testes

O projeto inclui testes automatizados para gerenciamento de salas, mensagens, idempotência, operações concorrentes, presença e integração com SSE.

Execute a suíte de testes a partir da raiz do repositório:

```bash
uv run pytest chat_distribuido/tests -v
```

A suíte de testes inclui:

- Criação, listagem e exclusão de salas.
- Criação, recuperação e exclusão de mensagens.
- Consistência da sequência de mensagens.
- Idempotência e repetição de requisições.
- Criação concorrente de mensagens.
- Requisições concorrentes utilizando a mesma chave de idempotência.
- Registro e expiração de heartbeats.
- Prevenção de eventos `offline` duplicados.
- Entrega de mensagens, exclusões e eventos de presença por SSE entre diferentes instâncias.

### Teste de integração SSE

O teste de integração SSE exige duas instâncias do Flask em execução.

Defina as URLs das instâncias:

```bash
export CHAT_INSTANCE_1_URL=http://localhost:5001
export CHAT_INSTANCE_2_URL=http://localhost:5002
```

Execute:

```bash
uv run pytest chat_distribuido/tests/test_sse.py -v -s
```

### Teste de carga distribuído

O teste de carga distribui requisições concorrentes de mensagens entre as instâncias Flask fornecidas.

A partir do diretório `chat_distribuido`:

```bash
uv run python scripts/load_test.py \
    --urls http://localhost:5001 http://localhost:5002 \
    --messages 100 \
    --workers 20
```

O script verifica:

- Respostas HTTP bem-sucedidas.
- Quantidade de mensagens armazenadas.
- Continuidade da sequência.
- IDs de mensagens únicos.
- Consistência do conteúdo das mensagens.
- Recuperação do histórico por meio de outra instância da aplicação.

### Script de demonstração

Com o Docker Compose em execução, execute:

```bash
cd chat_distribuido
./scripts/demo.sh
```

O script demonstra:

1. Criação de uma sala.
2. Duas conexões SSE simultâneas.
3. Entrega de mensagens entre instâncias do Flask.
4. Propagação da exclusão de mensagens.
5. Notificação de presença online.
6. Expiração do heartbeat e notificação de usuário offline.

## Implantação no Kubernetes

A configuração do Kubernetes inclui:

- Deployment do Redis com uma réplica.
- Deployment do Flask iniciado com duas réplicas.
- Service ClusterIP do Flask.
- Service ClusterIP do Redis.
- ConfigMap para a configuração da aplicação.
- Verificações de prontidão (readiness) e atividade (liveness).
- Solicitações e limites de recursos.
- Horizontal Pod Autoscaler.

O Deployment do Flask utiliza a imagem `chat-distribuido:1.0`.

O Horizontal Pod Autoscaler utiliza a utilização da CPU como métrica de escalabilidade, com uma meta de utilização média de 70%. Ele mantém pelo menos duas réplicas do Flask e pode escalar até cinco réplicas.

O Redis é executado de forma independente em seu próprio Deployment e é acessado pelo Flask por meio do Service do Kubernetes chamado `redis`.

O Deployment atual do Redis utiliza uma única réplica.

### Iniciar o Minikube

```bash
minikube start
```

### Construir a imagem da aplicação

A partir da raiz do repositório:

```bash
docker build \
    -t chat-distribuido:1.0 \
    -f chat_distribuido/Dockerfile \
    .
```

Carregue a imagem no Minikube:

```bash
minikube image load chat-distribuido:1.0
```

### Aplicar os manifests do Kubernetes

```bash
kubectl apply -f chat_distribuido/k8s/
```

Verifique os Pods:

```bash
kubectl get pods
```

Verifique os Services:

```bash
kubectl get services
```

Verifique os Deployments:

```bash
kubectl get deployments
```

### Acessar a aplicação

Redirecione a porta do Service do Flask:

```bash
kubectl port-forward service/flask 8080:80
```

A aplicação estará disponível em:

`http://localhost:8080`

### Horizontal Pod Autoscaler

O HPA ajusta automaticamente o número de réplicas do Flask com base na utilização da CPU.

Verifique seu status:

```bash
kubectl get hpa
```

Inspecione o uso de recursos:

```bash
kubectl top pods
```

As quantidades mínima e máxima de réplicas configuradas estão definidas em `chat_distribuido/k8s/hpa.yaml`.

## Limitações

### Disponibilidade do Redis

O Redis é uma dependência compartilhada e, portanto, representa um ponto único de falha na implantação atual.

Se o Redis ficar indisponível, as instâncias do Flask não poderão acessar o estado compartilhado da aplicação nem coordenar eventos.

A configuração atual do Kubernetes utiliza uma única réplica do Redis e não implementa alta disponibilidade do Redis nem failover automático.

### Entrega de eventos

O Redis Pub/Sub distribui eventos para os assinantes conectados. O histórico de eventos também é armazenado no Redis para permitir a reprodução quando os clientes se reconectam.

### Autenticação

A aplicação atual identifica os usuários pelos nomes de usuário informados. Ela não implementa um sistema completo de autenticação ou autorização.

---

**Curso:** Sistemas Distribuídos  
**Projeto:** Aplicação de Chat Distribuído  
**Principais tecnologias:** Flask, Redis, Docker, Kubernetes
