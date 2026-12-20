# Projeto MIC — Detecção de Fraudes Bancárias com Machine Learning vs. Motor de Regras SAS

## O Impacto do Machine Learning na Redução de Falsos Positivos em Sistemas de Detecção de Fraudes Bancárias

Trabalho de investigação científica e protótipo experimental desenvolvido no âmbito da unidade curricular de Metodologia de Investigação Científica (MIC), no **Instituto Superior de Administração e Finanças (ISAF)** — Curso de Informática de Gestão Financeira, Luanda, 2026.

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

Investigar e demonstrar experimentalmente como modelos de **Machine Learning** (em particular **XGBoost**, com **Random Forest** como comparador secundário de ensemble) reduzem a taxa de **falsos positivos (FPR)** e aumentam a **precisão** face a um **motor determinístico de regras estáticas** inspirado no paradigma **SAS Fraud Management**, mantendo a taxa de deteção (**Recall**) de fraudes reais igual ou superior.

A motivação prática parte dos desafios reportados no sistema bancário angolano — onde motores baseados exclusivamente em regras rígidas geram volumes elevados de alertas indevidos, atrito com clientes legítimos e fadiga de alertas nas equipas de conformidade.

---

## Arquitetura Geral e Estado de Implementação

O sistema é dividido em dois ambientes interligados por um **único endpoint WebSocket**: um backend de processamento, treino, inferência e auditoria alojado em nuvem e um painel web local de visualização.

### Estado atual dos módulos

| Componente | Estado | Descrição |
| :--- | :--- | :--- |
| `motor_sas/` | Concluído | Pacote Python 100% orientado a objetos (zero dependências externas) que implementa a calibração e avaliação das 5 regras determinísticas oficiais |
| `testes/test_motor_sas.py` | Concluído | Suíte de testes unitários com `unittest` (12 testes validados) |
| `files/` | Concluído | Pré-projeto (`.pdf` e `.txt`), guia explicativo do dataset (`.pdf`) e base `Credit Card Fraud Detection` comprimida (`.arff.gz`) |
| `dados/` | Planeado | Leitura do `.arff`, validação de integridade/nulos, divisão estratificada 80/20 e persistência em `sqlite3` |
| `motor_ml/` | Planeado | Ajuste de escala (`Time`/`Amount`), treino, calibração e inferência de **XGBoost** e **Random Forest** |
| `servidor/` e `main.py` | Planeado | Coordenador central e servidor WebSocket único (políticas SAS, retreino ao vivo, progresso, simulação do conjunto de teste e avaliação manual/em lote) |
| `frontend/` | Planeado | Aplicação web local em HTML5, CSS3 e JavaScript com **Apache ECharts** |

---

## Infraestrutura de Execução

### Servidor Backend (Nuvem — Contabo Cloud VPS)

> Nota: na versão inicial do pré-projeto foi considerada uma instância da Google Cloud Platform (GCP). Para a execução real do projeto final, o backend passou a operar numa instância VPS da **Contabo** com as especificações verificadas abaixo (a atualizar na secção 2.4.1 da Metodologia do relatório final).

| Recurso | Especificação |
| :--- | :--- |
| Fornecedor | Contabo (Cloud VPS) |
| Processamento | 4 vCPUs (`AMD EPYC`, arquitetura `x86_64`) |
| Memória RAM | 8 GB (`7,8 GiB` utilizáveis) |
| Armazenamento | 100 GB SSD |
| Sistema Operativo | Debian GNU/Linux 13 (`trixie`, 64 bits, kernel `6.12.38+deb13-cloud-amd64`) |
| Runtime Python | Python 3.13.5 |
| Stack planeada do backend | `pandas`, `numpy`, `scikit-learn`, `xgboost`, `imbalanced-learn`, `websockets`, `sqlite3` |

### Estação Cliente Local (Visualização e Dashboard Web)

Conforme definido no pré-projeto:

| Recurso | Especificação |
| :--- | :--- |
| Processador | Intel Core i5 (6.ª Geração) |
| Memória RAM | 8 GB |
| Armazenamento | 120 GB SSD |
| Sistema Operativo | Debian GNU/Linux (64 bits) |
| Stack do frontend | HTML5, CSS3, JavaScript, Apache ECharts (ligação persistente via WebSockets) |

---

## Base de Dados

Utiliza-se o dataset público **Credit Card Fraud Detection** (OpenML ID **1597**), publicado em parceria pela **Worldline** e pelo **Machine Learning Group da Université Libre de Bruxelles (ULB)** — referência em Dal Pozzolo et al. (2018).

- **Período:** 48 horas consecutivas em setembro de 2013 (`0` a `172.792` segundos).
- **Total de registos:** `284.807` transações reais de cartões europeus.
- **Distribuição das classes:**
  - Legítimas (`Class = 0`): `284.315` (`99,827%`)
  - Fraudes confirmadas (`Class = 1`): `492` (`0,173%`)
- **Colunas (31):**
  - `Time`: segundos decorridos desde a primeira transação.
  - `Amount`: valor monetário da operação.
  - `V1` a `V28`: indicadores numéricos resultantes de anonimização por PCA (sigilo bancário).
  - `Class`: rótulo real (`0` ou `1`), ocultado aos motores durante a avaliação.
- **Particionamento estratificado (80/20):**
  - Treino (80%): `227.845` transações (calibração do Motor SAS e treino/ajuste dos modelos ML).
  - Teste (20%): `56.962` transações (mantidas exclusivamente no backend para a avaliação comparativa final).

### Armazenamento no Git

Como o ficheiro `.arff` original (~144 MB) ultrapassa o limite de 100 MB por ficheiro do GitHub, o repositório versiona a versão comprimida em `files/Credit Card Fraud Detection.arff.gz` (~65,6 MB) e ignora `*.arff` no `.gitignore`.

Para restaurar o ficheiro descomprimido localmente (mantendo o `.gz`):

```bash
gunzip -k "files/Credit Card Fraud Detection.arff.gz"
```

---

## Motor SAS (`motor_sas/`)

O pacote `motor_sas/` implementa um simulador determinístico em Python inspirado no paradigma **SAS Fraud Management**, totalmente orientado a objetos, com nomenclatura em português e sem dependências externas.

Todos os limiares e sensores são **calibrados exclusivamente sobre os 80% de treino** (`CalibradorSAS`) e persistidos em formato JSON (`PoliticaSAS`). Na avaliação (`MotorSAS.avaliar`), todas as 5 regras são executadas sem curto-circuito para preservar a rastreabilidade completa dos disparos, ignorando sempre a coluna `Class`.

### Regras oficiais implementadas

| Código | Classe | Lógica | Ação | Prioridade |
| :--- | :--- | :--- | :--- | :---: |
| `SAS_R01` | `RegraMontanteAtipico` | `Amount` acima do percentil 99 do treino | `ALERT` | 5 |
| `SAS_R02` | `RegraSensorCritico` | Qualquer um dos Top-6 sensores mais discriminativos acima de `4,0` desvios na direção de fraude | `BLOCK` | 1 |
| `SAS_R03` | `RegraAltoRiscoCombinado` | `Amount` acima do percentil 75 do treino **E** pelo menos `2` dos Top-9 sensores acima de `2,0` desvios | `BLOCK` | 3 |
| `SAS_R04` | `RegraAcumuloSensores` | Pelo menos `3` dos Top-9 sensores acima de `2,5` desvios em simultâneo | `BLOCK` | 2 |
| `SAS_R05` | `RegraTesteCartao` | `Amount <= 1,00` **E** pelo menos `2` dos Top-9 sensores acima de `2,0` desvios | `ALERT` | 4 |

- **Decisão operacional (`acao`):** `APPROVE` (nenhuma regra disparada), `ALERT` (apenas regras de alerta) ou `BLOCK` (pelo menos uma regra de bloqueio — tem precedência sobre `ALERT`).
- **Decisão binária (`decisao`):** `0` para `APPROVE` e `1` para `ALERT` ou `BLOCK`, para comparação direta nas matrizes de confusão.
- **Regra principal (`regra_principal`):** definida pela ordem de prioridade `SAS_R02 → SAS_R04 → SAS_R03 → SAS_R05 → SAS_R01`.

### Resultado de referência no conjunto de treino (80% = 227.845 transações)

Calibração e leitura executadas apenas sobre o subconjunto de treino (sem tocar nas 56.962 transações de teste):

- Cortes de montante: `P75 = 77,10` e `P99 = 1017,28`
- Sensores críticos (Top-6): `V17`, `V14`, `V12`, `V10`, `V16`, `V3`
- Sensores monitorados (Top-9): `V17`, `V14`, `V12`, `V10`, `V16`, `V3`, `V7`, `V11`, `V4`
- Desempenho no treino: `TP = 338/393 (Recall 86,0%)`, `FP = 5.942 (FPR 2,61%)`, `Precisão = 5,38%`
- Latência média: ~`0,0101 ms` por transação (calibração em ~`4,95 s`)

---

## Métricas de Avaliação

A comparação entre o Motor SAS e os modelos de Machine Learning sobre as `56.962` transações de teste baseia-se nas **matrizes de confusão** individuais (`TP`, `FP`, `TN`, `FN`) e nos indicadores:

- **Taxa de Falsos Positivos (FPR):** proporção de operações legítimas indevidamente alertadas/bloqueadas.
- **Precisão (Precision):** proporção de alertas emitidos que correspondem a fraudes reais.
- **Sensibilidade / Taxa de Deteção (Recall):** proporção de fraudes reais corretamente intercetadas.
- **F1-Score / ROC-AUC:** métricas complementares de equilíbrio e discriminação entre classes.

---

## Estrutura Atual do Repositório

```text
projeto-mic/
├── files/
│   ├── Credit Card Fraud Detection.arff.gz   # Dataset comprimido (versionado no Git)
│   ├── Credit Card Fraud Detection.arff      # Dataset descomprimido local (ignorado pelo Git)
│   ├── Guia do Dataset - Projeto MIC.pdf     # Guia explicativo não técnico para a equipa
│   ├── Pré projeto MIC.pdf                   # Documento do pré-projeto
│   └── Pré projeto MIC.txt                   # Versão em texto do pré-projeto
├── motor_sas/
│   ├── __init__.py                           # API pública do pacote
│   ├── calibrador.py                         # CalibradorSAS (limiares e seleção de sensores)
│   ├── modelos.py                            # AcaoOperacional, PerfilSensor, DisparoRegra, DecisaoSAS
│   ├── motor.py                              # MotorSAS (avaliação unitária, em lote e listagem)
│   ├── politica.py                           # PoliticaSAS (persistência JSON)
│   └── regras.py                             # RegraBase e as 5 regras concretas (SAS_R01–SAS_R05)
├── testes/
│   └── test_motor_sas.py                     # Testes unitários do Motor SAS
├── .gitignore
├── LICENSE
└── README.md
```

---

## Como Executar os Testes Atuais

Com o ambiente virtual do projeto:

```bash
./venv/bin/python -m unittest discover -s testes -v
```

---

## Licença

Este projeto está licenciado sob a **MIT License** — consulte o ficheiro [LICENSE](LICENSE) para mais detalhes.
