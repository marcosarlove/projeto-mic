# Projeto MIC — Detecção de Fraudes Bancárias: Motor SAS vs. Motor ML (XGBoost)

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

Comparar diretamente dois sistemas de deteção de fraudes bancárias sobre dados reais nunca vistos durante o treino:

1. **`Motor SAS`** — protótipo académico baseado em **5 regras fixas** (`SAS_R01`–`SAS_R05`), inspirado na lógica tradicional de regras bancárias.
2. **`Motor ML (XGBoost)`** — modelo de **Machine Learning** baseado em árvores de decisão em sequência, calibrado com pesos por classe e dois limiares operacionais (`ALERT` e `BLOCK`).

A meta central é demonstrar que o **`Motor ML (XGBoost)`** reduz fortemente os **falsos positivos (`FPR`)** e aumenta a **Precisão** sem deixar escapar mais fraudes reais (**Taxa de Deteção**), diminuindo o bloqueio de clientes honestos e a sobrecarga das equipas de análise.

---

## Arquitetura Final e Estado dos Módulos

O protótipo é composto por cinco módulos independentes, com ambientes virtuais **separados** entre backend e frontend para não instalar dependências web no ambiente dos motores.

| Componente | Estado | Descrição |
| :--- | :--- | :--- |
| `configuracao.py` | Concluído | Parâmetros globais (`proporcao_teste = 0.20`, `semente_aleatoria = 42`, host/porta WebSocket e caminhos de artefactos) |
| `dados/` | Concluído | Leitura da base `.arff`, validação de integridade, divisão equilibrada 80/20, cálculo das métricas oficiais e auditoria em SQLite WAL |
| `motor_sas/` | Concluído | Pacote 100% orientado a objetos (zero dependências externas) para calibração automática e avaliação das 5 regras fixas |
| `motor_ml/` | Concluído | `RobustScaler` em `Time`/`Amount`, treino do **`Motor ML (XGBoost)`** com pesos por classe e calibração dos limiares `ALERT`/`BLOCK` |
| `servidor/` + `main.py` | Concluído | Coordenador central e servidor WebSocket único (`:8765`), cache em disco, exclusão mútua, envio de lotes em tempo real e flag `--com-frontend` |
| `frontend/` | Concluído | Servidor Flask isolado (`:8080`) com ponte WebSocket `/ws`, **5 vistas interativas** e **6 gráficos locais Apache ECharts** (100% offline) |
| `testes/` | Concluído | `31` testes unitários e de integração do backend (`unittest`) |
| `frontend/testes/` | Concluído | `12` testes unitários do servidor web e configuração do frontend (`unittest`) |
| `files/` | Concluído | Base comprimida `.arff.gz`, pré-projeto (`.pdf`/`.txt`), `7` capturas oficiais, `9` PDFs individuais e o volume único consolidado (`330` pp.) |

---

## Infraestrutura e Metodologia Executada

Na execução oficial de **25 de dezembro de 2026**, o **backend** (`main.py`, WebSocket na porta `8765`) e o **frontend web** (`frontend/servidor_web.py`, HTTP + ponte `/ws` na porta `8080`) correram juntos na instância em nuvem **Contabo Cloud VPS** através do comando `python main.py --com-frontend`. O computador local serviu apenas para abrir um túnel seguro SSH e visualizar a plataforma no navegador.

| Recurso | Especificação (Contabo Cloud VPS) |
| :--- | :--- |
| Endereço da instância | `185.183.54.206` |
| Processamento | 4 vCPUs (`AMD EPYC`, `x86_64`) |
| Memória RAM | 8 GB (`7,8 GiB` utilizáveis) |
| Armazenamento | 100 GB SSD |
| Sistema Operativo | Debian GNU/Linux 13 (`trixie`, kernel `6.12.38+deb13-cloud-amd64`) |
| Runtime Python | Python `3.13.5` |
| Dependências do backend (`requirements.txt`) | `numpy>=2.5.5`, `pandas>=3.1.2`, `scikit-learn>=1.10.0`, `xgboost>=3.5.0`, `websockets>=17.4`, `joblib>=1.6.0` (+ `sqlite3` nativo) |
| Dependências do frontend (`frontend/requirements.txt`) | `flask>=3.1.0`, `flask-sock>=0.7.0` (+ Apache ECharts e fontes locais em `frontend/static/`) |

> **Nota metodológica:** a versão inicial do pré-projeto previa o backend na Google Cloud Platform e o painel web servido localmente. Na execução final, ambos operaram juntos na VPS Contabo sob `ssh -fN -L 8080:localhost:8080 contabo`, sem expor publicamente as portas `8080` e `8765` e mantendo comunicação WebSocket bidirecional pela rota `/ws`.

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

## Base de Dados e Divisão Equilibrada

Utiliza-se a base pública real **Credit Card Fraud Detection** (OpenML ID **1597**, Worldline / ULB — Dal Pozzolo et al., 2018):

- **Total de registos:** `284.807` transações (`48,0` horas em setembro de 2013), `31` colunas, `0` nulos, `0` infinitos.
- **Montante (`Amount`):** mínimo `0,00`, valor central `22,00`, máximo `25.691,16`.
- **Classes:** `284.315` legítimas (`Class = 0`) e `492` fraudes (`Class = 1`, `0,1727%`).
- **Divisão equilibrada (`semente_aleatoria = 42`):**
  - Treino SAS (`80%`): `227.845` transações (`394` fraudes, `0,1729%`).
  - Treino interno ML (`64%`): `182.276` transações (`315` fraudes, `0,1728%`).
  - Validação interna ML (`16%`): `45.569` transações (`79` fraudes, `0,1734%`) — calibração dos limiares `ALERT` (`1,40%`) e `BLOCK` (`97,20%`).
  - Teste isolado (`20%`): `56.962` transações (`56.864` legítimas, `98` fraudes, `0,1720%`) — nunca usado no treino ou calibração.

---

## Motor SAS (`motor_sas/`) — Política Calibrada v1.0

Na calibração oficial sobre os `80%` de treino (`politica_sas.json`, `v1.0`), o `CalibradorSAS` definiu os limites monetários `1.012,34`, `77,49` e `1,00` (micro-transação), **6 indicadores críticos** (`V17, V14, V12, V10, V3, V16`) e **3 indicadores monitorados adicionais** (`V7, V11, V4`). Todas as regras são avaliadas sem curto-circuito e ignorando `Class`.

| Código | Classe | Condição Calibrada | Ação | Prioridade |
| :--- | :--- | :--- | :--- | :---: |
| `SAS_R01` | `RegraMontanteAtipico` | `Amount > 1.012,34` | `ALERT` | 5 |
| `SAS_R02` | `RegraSensorCritico` | Qualquer um dos 6 indicadores críticos acima de `4,0` unidades de afastamento na direção de fraude | `BLOCK` | 1 |
| `SAS_R03` | `RegraAltoRiscoCombinado` | `Amount > 77,49` **E** `>= 2` indicadores monitorados acima de `2,0` unidades de afastamento | `BLOCK` | 3 |
| `SAS_R04` | `RegraAcumuloSensores` | `>= 3` indicadores monitorados acima de `2,5` unidades de afastamento em conjunto | `BLOCK` | 2 |
| `SAS_R05` | `RegraTesteCartao` | `Amount <= 1,00` **E** `>= 2` indicadores monitorados acima de `2,0` unidades de afastamento | `ALERT` | 4 |

---

## Resultados Oficiais no Conjunto de Teste Isolado

Execução n.º 1 (`auditoria.db`, `2026-12-25T21:53:59 UTC` a `21:54:27 UTC`, duração total **`28,17 s`**, `114` lotes de `500`) sobre **`56.962` transações** (`56.864` legítimas, `98` fraudes; volume total `5.072.061,46`):

| Motor | TP | FP | TN | FN | FPR | Precisão | Deteção | FP vs. SAS | Ações (`APPROVE / ALERT / BLOCK`) | Latência Média |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Motor SAS** | `88` | `1.529` | `55.335` | `10` | `2,689%` | `5,44%` | `89,80%` | `ref.` | `55.345 / 785 / 832` | `0,0105 ms` |
| **Motor ML (XGBoost)** | **`88`** | **`263`** | **`56.601`** | **`10`** | **`0,463%`** | **`25,07%`** | **`89,80%`** | **`-82,8%`** | **`56.611 / 269 / 82`** | **`0,0094 ms`** |

Principais conclusões (com **Taxa de Deteção idêntica de `89,80%`** nos dois motores):

- **Redução de falsos positivos:** `-1.266` casos (**`-82,80%`**); `FPR` **`5,8×`** menor e Precisão **`4,61×`** superior (de cerca de 1 em 18 alertas para cerca de 1 em 4).
- **Bloqueios automáticos (`BLOCK`):** bloqueios de compras legítimas caíram de `745` para **`6`** (**`-99,19%`**), elevando a precisão de bloqueio de `10,46%` para **`92,68%`** (`76` fraudes em `82` bloqueios).
- **Impacto financeiro em FPs (`ALERT + BLOCK`):** volume legítimo impactado caiu de `1.199.959,29` (`23,71%`) para **`72.731,18`** (`1,44%`, **`-93,94%`** = `1.127.228,11` libertados); no `BLOCK` direto caiu de `415.070,61` para **`138,03`** (**`-99,97%`**).
- **Sobreposição SAS vs. XGBoost:** o XGBoost eliminou **`1.448` de `1.529` falsos positivos do SAS** (`94,70%`, `1.144.774,91`); `SAS_R01` como regra principal gerou `494` alarmes falsos sem nenhuma fraude.
- **Velocidade e tamanho em disco:** o XGBoost avaliou **100% das `56.962` transações abaixo de `0,04 ms`** (máx. `0,0333 ms`, ritmo `106.332 tx/s`) e ocupa apenas **`197,4 KB`** em disco (`artefactos/motor_ml/`).

---

## Documentação Completa (`files/`)

Todos os documentos editoriais e as capturas oficiais encontram-se em `files/`:

### Volume Único Consolidado (Recomendado)

| Documento | Páginas | Conteúdo |
| :--- | :---: | :--- |
| **[Documentação Definitiva do Sistema - Projeto MIC.pdf](files/Documentação%20Definitiva%20do%20Sistema%20-%20Projeto%20MIC.pdf)** | **330** | **Obra definitiva completa:** capa institucional com logótipo ISAF, folha de rosto, elementos pré-textuais, **Sumário e Lista de Figuras clicáveis**, Capítulos 1–9 sequenciais, código-fonte integral (`7.169/7.169` linhas), **7 capturas reais do painel** no Capítulo 8 e preparação para a defesa |

### Documentos Individuais e Pré-Projeto

| Documento | Páginas | Conteúdo |
| :--- | :---: | :--- |
| [Projeto Final MIC.pdf](files/Projeto%20Final%20MIC.pdf) *(+ `.docx`, `.odt`, `.txt`)* | 24 | Relatório académico final de MIC (Fundamentação enxuta, Metodologia real, Discussão crítica, Cronograma, Orçamento e Anexo OpenML 1597) |
| [Pré projeto MIC.pdf](files/Pré%20projeto%20MIC.pdf) | 27 | Documento base inicial de investigação |
| [Guia do Dataset - Projeto MIC.pdf](files/Guia%20do%20Dataset%20-%20Projeto%20MIC.pdf) | 5 | Origem, estrutura e significado das colunas OpenML 1597 |
| [Documentação do Motor SAS - Projeto MIC.pdf](files/Documentação%20do%20Motor%20SAS%20-%20Projeto%20MIC.pdf) | 36 | Teoria e código integral comentado de `motor_sas/` |
| [Documentação do Módulo de Dados - Projeto MIC.pdf](files/Documentação%20do%20Módulo%20de%20Dados%20-%20Projeto%20MIC.pdf) | 38 | Leitura ARFF, divisão 80/20, métricas oficiais e SQLite WAL |
| [Documentação do Motor ML - Projeto MIC.pdf](files/Documentação%20do%20Motor%20ML%20-%20Projeto%20MIC.pdf) | 26 | `RobustScaler`, XGBoost, limiares duplos e código integral |
| [Documentação do Servidor e Coordenador - Projeto MIC.pdf](files/Documentação%20do%20Servidor%20e%20Coordenador%20-%20Projeto%20MIC.pdf) | 48 | Protocolo WebSocket, coordenador, simulador e `main.py` |
| [Documentação do Frontend - Projeto MIC.pdf](files/Documentação%20do%20Frontend%20-%20Projeto%20MIC.pdf) | 107 | Arquitetura Flask + `/ws`, 6 gráficos ECharts e código integral |
| [Documentação Completa do Sistema - Projeto MIC.pdf](files/Documentação%20Completa%20do%20Sistema%20-%20Projeto%20MIC.pdf) | 8 | Guia geral de arquitetura, motores, métricas oficiais e telas |
| [Relatório de Resultados Experimentais - Projeto MIC.pdf](files/Relatório%20de%20Resultados%20Experimentais%20-%20Projeto%20MIC.pdf) | 5 | Evidência oficial de `25/12/2026`, impacto financeiro, regras e latência |
| [Guia de Adequação do Trabalho Final e Defesa - Projeto MIC.pdf](files/Guia%20de%20Adequação%20do%20Trabalho%20Final%20e%20Defesa%20-%20Projeto%20MIC.pdf) | 5 | Alterações ao pré-projeto, correções, 12 perguntas de defesa e roteiro |

### Capturas Oficiais do Painel (`files/`)

| Ficheiro | Conteúdo |
| :--- | :--- |
| [Captura 01 - Visao Geral e Treino Concluido.png](files/Captura%2001%20-%20Visao%20Geral%20e%20Treino%20Concluido.png) | Integridade da base (`284.807` tx), divisão `80/20` e treino em `13,75 s` |
| [Captura 02 - Politicas SAS e Modelo ML Calibrado.png](files/Captura%2002%20-%20Politicas%20SAS%20e%20Modelo%20ML%20Calibrado.png) | Regras SAS `v1.0` e limiares calibrados do XGBoost (`1,40%` / `97,20%`) |
| [Captura 03 - Simulacao Comparativo e Evolucao das Metricas.png](files/Captura%2003%20-%20Simulacao%20Comparativo%20e%20Evolucao%20das%20Metricas.png) | Conclusão (`56.962` tx, `-82,8%` FP) e curvas de `FPR`, Precisão e Deteção |
| [Captura 04 - Simulacao Decisoes Disparos e Matrizes de Confusao.png](files/Captura%2004%20-%20Simulacao%20Decisoes%20Disparos%20e%20Matrizes%20de%20Confusao.png) | Decisões operacionais, disparos por regra SAS e duas matrizes 2×2 |
| [Captura 05 - Simulacao Alertas do Ultimo Lote.png](files/Captura%2005%20-%20Simulacao%20Alertas%20do%20Ultimo%20Lote.png) | Casos reais divergentes nos alertas do último lote |
| [Captura 06 - Auditoria Metricas Gravadas e Disparos SAS.png](files/Captura%2006%20-%20Auditoria%20Metricas%20Gravadas%20e%20Disparos%20SAS.png) | Métricas em SQLite WAL e gráfico *Disparos SAS (Fraudes vs. Falsos Positivos)* |
| [Captura 07 - Auditoria Avaliacoes Individuais e Latencias.png](files/Captura%2007%20-%20Auditoria%20Avaliacoes%20Individuais%20e%20Latencias.png) | Registos individuais auditados e latências (`0,0090 ms` no XGBoost) |

---

## Estrutura do Repositório

```text
projeto-mic/
├── configuracao.py                           # Configuração global do backend
├── main.py                                   # Ponto de entrada (WebSocket + flag --com-frontend)
├── requirements.txt                          # Dependências exclusivas do backend (6 pacotes)
├── dados/                                    # Carregador ARFF, divisão 80/20, métricas e SQLite WAL
│   ├── __init__.py
│   ├── carregador.py
│   ├── metricas.py
│   └── repositorio_sqlite.py
├── motor_sas/                                # Motor de 5 regras fixas (zero dependências externas)
│   ├── __init__.py
│   ├── calibrador.py
│   ├── modelos.py
│   ├── motor.py
│   ├── politica.py
│   └── regras.py
├── motor_ml/                                 # RobustScaler e Motor ML (XGBoost)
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
│   ├── requirements.txt                      # Dependências exclusivas do frontend (2 pacotes)
│   ├── servidor_web.py
│   ├── static/                               # CSS, fontes locais, JS e vendor/echarts.min.js
│   ├── templates/index.html
│   └── testes/test_frontend.py               # 12 testes unitários do frontend
├── testes/                                   # 31 testes do backend (dados, SAS, ML, servidor)
│   ├── test_dados.py
│   ├── test_motor_ml.py
│   ├── test_motor_sas.py
│   └── test_servidor.py
├── files/                                    # Dataset (.arff.gz), pré-projeto, 7 capturas, 9 PDFs individuais e volume definitivo (330 pp.)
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
