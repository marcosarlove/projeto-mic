# Projeto MIC — Detecção de Fraudes Bancárias com Machine Learning vs. Motor de Regras SAS

## O Impacto do Machine Learning na Redução de Falsos Positivos em Sistemas de Detecção de Fraudes Bancárias

Trabalho de investigação científica e protótipo experimental concluído no âmbito da unidade curricular de Metodologia de Investigação Científica (MIC), no **Instituto Superior de Administração e Finanças (ISAF)** — Curso de Informática de Gestão Financeira, Luanda, Dezembro de 2026.

- **Grupo:** N.º 7 — Turma T3
- **Orientadora:** Prof.ª Dácia Joaquim
- **Integrantes:**
  - Aida Liula Misasso
  - Dallton Kayumba Kamalata
  - Dorivaldo Domingos Bravo
  - Estanislau Gárcia Saculembe
  - Marcos Santos Queta
  - Mónica Graça Capenda

---

## Objetivo do Projeto

Investigar e demonstrar experimentalmente como modelos de **Machine Learning** (**XGBoost** como modelo principal e **Random Forest** como comparador de *ensemble*) reduzem os **falsos positivos (FPR)** e aumentam a **precisão** face a um **motor determinístico de regras estáticas** inspirado no paradigma **SAS Fraud Management**, mantendo a taxa de deteção (**Recall**) de fraudes reais sobre dados nunca vistos durante o treino.

A motivação prática parte dos desafios do sistema bancário moderno e do contexto angolano — onde motores baseados apenas em regras rígidas tendem a gerar elevado volume de falsos alarmes, atrito com clientes legítimos e fadiga operacional nas equipas de análise.

---

## Arquitetura Final e Estado dos Módulos

O protótipo é composto por cinco módulos desacoplados, com ambientes virtuais **separados** entre backend e frontend para não instalar dependências web no ambiente dos motores de ciência de dados.

| Componente | Estado | Descrição |
| :--- | :--- | :--- |
| `configuracao.py` | Concluído | Parâmetros globais (`proporcao_teste = 0.20`, `semente_aleatoria = 42`, host/porta WebSocket e caminhos de artefactos) |
| `dados/` | Concluído | Leitura da base `.arff`, validação de integridade, divisão estratificada 80/20, cálculo de métricas e auditoria em SQLite WAL |
| `motor_sas/` | Concluído | Pacote 100% orientado a objetos (zero dependências externas) para calibração estatística e avaliação das 5 regras determinísticas |
| `motor_ml/` | Concluído | `RobustScaler` em `Time`/`Amount`, treino de XGBoost e Random Forest (`pesos_classe`), calibração dupla (`ALERT`/`BLOCK`) e importância de atributos |
| `servidor/` + `main.py` | Concluído | Coordenador central e servidor WebSocket único (`:8765`), cache em disco, exclusão mútua, streaming da simulação e flag `--com-frontend` |
| `frontend/` | Concluído | Servidor Flask isolado (`:8080`) com proxy WebSocket bidirecional `/ws`, cinco vistas interativas e sete gráficos locais Apache ECharts (100% offline) |
| `testes/` | Concluído | 31 testes unitários e de integração ponta a ponta do backend (`unittest`) |
| `frontend/testes/` | Concluído | 12 testes unitários do servidor web e configuração do frontend (`unittest`) |
| `files/` | Concluído | Base comprimida `.arff.gz`, pré-projeto (`.pdf` e `.txt`) e 8 documentos técnicos e analíticos em PDF |

---

## Infraestrutura e Metodologia Executada

Na execução oficial de **23 de dezembro de 2026**, tanto o **backend** (`main.py`, WebSocket na porta `8765`) quanto o **frontend web** (`frontend/servidor_web.py`, HTTP + proxy `/ws` na porta `8080`) correram simultaneamente na instância em nuvem **Contabo Cloud VPS** através do comando `python main.py --com-frontend`. A máquina local foi usada exclusivamente para abrir um túnel SSH encriptado de porta única e visualizar a plataforma no navegador.

| Recurso | Especificação (Contabo Cloud VPS) |
| :--- | :--- |
| Endereço da instância | `185.183.54.206` |
| Processamento | 4 vCPUs (`AMD EPYC`, `x86_64`) |
| Memória RAM | 8 GB (`7,8 GiB` utilizáveis) |
| Armazenamento | 100 GB SSD |
| Sistema Operativo | Debian GNU/Linux 13 (`trixie`, kernel `6.12.38+deb13-cloud-amd64`) |
| Runtime Python | Python `3.13.5` |
| Dependências do backend (`requirements.txt`) | `numpy>=2.5.5`, `pandas>=3.1.2`, `scikit-learn>=1.10.0`, `xgboost>=3.5.0`, `imbalanced-learn>=0.14.2`, `websockets>=17.4`, `joblib>=1.6.0` (+ `sqlite3` nativo) |
| Dependências do frontend (`frontend/requirements.txt`) | `flask>=3.1.0`, `flask-sock>=0.7.0` (+ Apache ECharts e fontes locais em `frontend/static/`) |

> **Nota metodológica:** a versão inicial do pré-projeto previa execução separada com o backend em nuvem e o painel web servido localmente. Na execução final, ambos operaram juntos na VPS Contabo sob `ssh -fN -L 8080:localhost:8080 contabo`, garantindo zero exposição pública das portas `8080` e `8765` e compatibilidade integral com WebSockets via rota `/ws`.

---

## Instalação e Execução

### 1. Restaurar a base de dados

Como o ficheiro `.arff` original (~144 MB) ultrapassa o limite de 100 MB do GitHub, o repositório versiona `files/Credit Card Fraud Detection.arff.gz` (~65,6 MB) e ignora `*.arff` no `.gitignore`.

```bash
gunzip -k "files/Credit Card Fraud Detection.arff.gz"
```

### 2. Criar os ambientes virtuais isolados

```bash
# Ambiente do backend (sem Flask)
python3 -m venv venv
./venv/bin/pip install -r requirements.txt

# Ambiente isolado do frontend
python3 -m venv frontend/.venv
./frontend/.venv/bin/pip install -r frontend/requirements.txt
```

### 3. Iniciar backend + frontend no mesmo servidor (modo oficial)

Na instância Contabo:

```bash
./venv/bin/python main.py --com-frontend
```

Opções úteis de `main.py`:

- `--host` / `--porta`: endereço e porta do WebSocket (padrão: `0.0.0.0:8765`).
- `--treinar-ao-iniciar`: executa o treino completo no arranque caso não exista cache em `artefactos/`.
- `--com-frontend`: inicia o subprocesso Flask em modo `--same-host` (auto-deteta `frontend/.venv/bin/python` ou `frontend/venv/bin/python`).
- `--porta-frontend`: porta HTTP do painel web (padrão: `8080`).
- `--python-frontend`: caminho explícito para o executável Python com Flask.

Na máquina local (acesso seguro via túnel SSH de porta única):

```bash
ssh -fN -L 8080:localhost:8080 contabo
# Abrir no navegador: http://localhost:8080
```

### 4. Iniciar o frontend de forma independente

```bash
# Conecta ao backend em 127.0.0.1:8765 (padrão)
./frontend/.venv/bin/python -m frontend --localhost

# Conecta ao backend remoto predefinido (185.183.54.206:8765)
./frontend/.venv/bin/python -m frontend --remote

# Serve em 0.0.0.0 e encaminha /ws para o backend local na mesma máquina
./frontend/.venv/bin/python -m frontend --same-host
```

---

## Base de Dados e Particionamento Estratificado

Utiliza-se o dataset público real **Credit Card Fraud Detection** (OpenML ID **1597**, Worldline / ULB — Dal Pozzolo et al., 2018):

- **Total de registos:** `284.807` transações (`48,0` horas em setembro de 2013), `31` colunas, `0` nulos, `0` infinitos.
- **Montante (`Amount`):** mínimo `0,00`, mediana `22,00`, máximo `25.691,16`.
- **Classes:** `284.315` legítimas (`Class = 0`) e `492` fraudes (`Class = 1`, `0,1727%`).
- **Divisão estratificada (`semente_aleatoria = 42`):**
  - Treino SAS (`80%`): `227.845` transações (`394` fraudes, `0,1729%`).
  - Treino interno ML (`64%`): `182.276` transações (`315` fraudes, `0,1728%`).
  - Validação interna ML (`16%`): `45.569` transações (`79` fraudes, `0,1734%`) — calibração dos limiares `ALERT` e `BLOCK`.
  - Teste isolado (`20%`): `56.962` transações (`56.864` legítimas, `98` fraudes, `0,1720%`) — nunca usado no treino ou calibração.

---

## Motor SAS (`motor_sas/`) — Política Calibrada v1.0

Na calibração oficial sobre os `80%` de treino (`politica_sas.json`, `v1.0`), o `CalibradorSAS` definiu `P99 = 1.012,34`, `P75 = 77,49`, micro-transação `<= 1,00`, sensores críticos `V17, V14, V12, V10, V3, V16` e sensores monitorados adicionais `V7, V11, V4`. Todas as regras são avaliadas sem curto-circuito e ignorando `Class`.

| Código | Classe | Lógica | Ação | Prioridade |
| :--- | :--- | :--- | :--- | :---: |
| `SAS_R01` | `RegraMontanteAtipico` | `Amount > P99` (`1.012,34`) | `ALERT` | 5 |
| `SAS_R02` | `RegraSensorCritico` | Qualquer um dos Top-6 sensores acima de `4,0` desvios na direção de fraude | `BLOCK` | 1 |
| `SAS_R03` | `RegraAltoRiscoCombinado` | `Amount > P75` (`77,49`) **E** `>= 2` sensores monitorados acima de `2,0` desvios | `BLOCK` | 3 |
| `SAS_R04` | `RegraAcumuloSensores` | `>= 3` sensores monitorados acima de `2,5` desvios em simultâneo | `BLOCK` | 2 |
| `SAS_R05` | `RegraTesteCartao` | `Amount <= 1,00` **E** `>= 2` sensores monitorados acima de `2,0` desvios | `ALERT` | 4 |

---

## Resultados Oficiais no Conjunto de Teste Isolado

Execução n.º 1 (`auditoria.db`, `2026-12-23T14:31:47 UTC` a `14:32:50 UTC`, duração total **`62,79 s`**) sobre **`56.962` transações** (`56.864` legítimas, `98` fraudes; volume total `5.072.061,46`):

| Motor | TP | FP | TN | FN | FPR | Precisão | Recall | F1-Score | ROC-AUC | PR-AUC | Latência Média |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Motor SAS** | `88` | `1.529` | `55.335` | `10` | `2,6889%` | `5,44%` | `89,80%` | `10,26%` | `N/A` | `N/A` | `0,0225 ms` |
| **Random Forest** | `88` | `392` | `56.472` | `10` | `0,6894%` | `18,33%` | `89,80%` | `30,45%` | `0,9615` | `0,8435` | `0,2586 ms` |
| **XGBoost (principal)** | **`88`** | **`263`** | **`56.601`** | **`10`** | **`0,4625%`** | **`25,07%`** | **`89,80%`** | **`39,20%`** | **`0,9780`** | **`0,8788`** | **`0,0636 ms`** |

Principais evidências (com **Recall idêntico de `89,80%`** nos três sistemas):

- **Redução de falsos positivos (XGBoost vs. SAS):** `-1.266` casos (**`-82,80%`**); Precisão **`4,61×`** superior e F1-Score **`3,82×`** superior.
- **Redução de falsos positivos (Random Forest vs. SAS):** `-1.137` casos (**`-74,36%`**); Precisão **`3,37×`** superior e F1-Score **`2,97×`** superior.
- **Bloqueios automáticos (`BLOCK`):** no XGBoost, os bloqueios legítimos caíram de `745` para **`6`** (**`-99,19%`**), elevando a precisão da faixa `BLOCK` de `10,46%` para **`92,68%`** (`76` fraudes em `82` bloqueios).
- **Impacto financeiro em FPs (`ALERT + BLOCK`):** volume legítimo impactado caiu de `1.199.959,29` (`23,71%`) para **`72.731,18`** (`1,44%`, **`-93,94%`** = `1.127.228,11` libertados); no `BLOCK` direto caiu de `415.070,61` para **`138,03`** (**`-99,97%`**).
- **Sobreposição SAS vs. XGBoost:** o XGBoost eliminou **`1.448` de `1.529` falsos positivos do SAS** (`94,70%`, `1.144.774,91`).
- **Latência de cauda:** o XGBoost processou **100% das `56.962` transações abaixo de `0,52 ms`** (`P50 = 0,0286 ms`, `P95 = 0,2998 ms`, `P99 = 0,4852 ms`, máx. `0,5192 ms`).

---

## Documentação Completa (`files/`)

Todos os documentos editoriais (monocromáticos, com cabeçalho `Powered By: ARSCode`) encontram-se em `files/`:

| Documento | Páginas | Conteúdo |
| :--- | :---: | :--- |
| [Pré projeto MIC.pdf](files/Pré%20projeto%20MIC.pdf) | 27 | Documento base de investigação |
| [Guia do Dataset - Projeto MIC.pdf](files/Guia%20do%20Dataset%20-%20Projeto%20MIC.pdf) | 5 | Origem, estrutura e significado das colunas OpenML 1597 |
| [Documentação do Motor SAS - Projeto MIC.pdf](files/Documentação%20do%20Motor%20SAS%20-%20Projeto%20MIC.pdf) | 36 | Teoria e código integral comentado de `motor_sas/` |
| [Documentação do Módulo de Dados - Projeto MIC.pdf](files/Documentação%20do%20Módulo%20de%20Dados%20-%20Projeto%20MIC.pdf) | 37 | Leitura ARFF, estratificação, métricas e SQLite WAL |
| [Documentação do Motor ML - Projeto MIC.pdf](files/Documentação%20do%20Motor%20ML%20-%20Projeto%20MIC.pdf) | 30 | `RobustScaler`, XGBoost, Random Forest e calibração dupla |
| [Documentação do Servidor e Coordenador - Projeto MIC.pdf](files/Documentação%20do%20Servidor%20e%20Coordenador%20-%20Projeto%20MIC.pdf) | 48 | Protocolo WebSocket, coordenador, simulador e `main.py` |
| [Documentação do Frontend - Projeto MIC.pdf](files/Documentação%20do%20Frontend%20-%20Projeto%20MIC.pdf) | 110 | Arquitetura Flask + `/ws` e código integral de `frontend/` |
| [Documentação Completa do Sistema - Projeto MIC.pdf](files/Documentação%20Completa%20do%20Sistema%20-%20Projeto%20MIC.pdf) | 8 | Guia definitivo de conceitos, parâmetros, métricas, glossário e telas |
| [Relatório de Resultados Experimentais - Projeto MIC.pdf](files/Relatório%20de%20Resultados%20Experimentais%20-%20Projeto%20MIC.pdf) | 5 | Evidência empírica oficial, impacto financeiro, regras e latência |

---

## Estrutura do Repositório

```text
projeto-mic/
├── configuracao.py                           # Configuração global do backend
├── main.py                                   # Ponto de entrada (WebSocket + flag --com-frontend)
├── requirements.txt                          # Dependências exclusivas do backend
├── dados/                                    # Carregador ARFF, estratificação, métricas e SQLite WAL
│   ├── __init__.py
│   ├── carregador.py
│   ├── metricas.py
│   └── repositorio_sqlite.py
├── motor_sas/                                # Motor determinístico (5 regras, zero dependências)
│   ├── __init__.py
│   ├── calibrador.py
│   ├── modelos.py
│   ├── motor.py
│   ├── politica.py
│   └── regras.py
├── motor_ml/                                 # RobustScaler, XGBoost e Random Forest
│   ├── __init__.py
│   ├── modelos.py
│   ├── motor.py
│   ├── preprocessador.py
│   └── treinador.py
├── servidor/                                 # Coordenador, protocolo, simulador e servidor WebSocket
│   ├── __init__.py
│   ├── coordenador.py
│   ├── protocolo.py
│   ├── simulador.py
│   └── ws_servidor.py
├── frontend/                                 # Painel web Flask + proxy /ws + Apache ECharts offline
│   ├── __init__.py
│   ├── __main__.py
│   ├── configuracao.py
│   ├── requirements.txt
│   ├── servidor_web.py
│   ├── static/                               # CSS, fontes locais, JS e vendor/echarts.min.js
│   ├── templates/index.html
│   └── testes/test_frontend.py               # 12 testes unitários do frontend
├── testes/                                   # 31 testes do backend (dados, SAS, ML, servidor)
│   ├── test_dados.py
│   ├── test_motor_ml.py
│   ├── test_motor_sas.py
│   └── test_servidor.py
├── files/                                    # Dataset comprimido (.arff.gz), pré-projeto e 8 PDFs de documentação
├── artefactos/                               # Cache local de treino e auditoria.db (ignorado no Git)
├── .gitignore
├── LICENSE
└── README.md
```

---

## Como Executar os Testes

```bash
# Backend (31 testes)
./venv/bin/python -m unittest discover -s testes -v

# Frontend (12 testes)
./frontend/.venv/bin/python -m unittest discover -s frontend/testes -v
```

---

## Licença

Este projeto está licenciado sob a **MIT License** — consulte o ficheiro [LICENSE](LICENSE) para mais detalhes.
