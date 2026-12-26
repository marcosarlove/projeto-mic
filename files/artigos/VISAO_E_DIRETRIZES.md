# Visão e Diretrizes do Trabalho daqui em Diante

**Projeto:** O Impacto do Machine Learning na Redução de Falsos Positivos em Sistemas de Detecção de Fraudes Bancárias  
**Instituição:** Instituto Superior de Administração e Finanças (ISAF) · Informática de Gestão Financeira  
**Unidade Curricular:** Metodologia de Investigação Científica (MIC) · Grupo n.º 7 · Turma T3  
**Orientadora:** Prof.ª Dácia Joaquim  

---

## 1. Princípio central: simplificar para dominar

Este trabalho é um projeto de estudantes do **1.º ano de licenciatura**, com foco em investigação científica inicial. O objetivo do grupo é entregar um trabalho sério, honesto e totalmente compreendido pelos seis integrantes na hora da defesa oral.

A regra prática para qualquer parágrafo, gráfico ou referência é direta: **se o grupo não consegue explicar um termo com as próprias palavras perante a professora, esse termo não entra no trabalho.** Textos cheios de jargão dão a impressão de material decorado ou copiado sem estudo, e transformam a defesa num risco desnecessário.

Simplicidade aqui significa clareza e foco. Os dados continuam reais, o protótipo continua sério e os resultados continuam medidos com rigor sobre transações nunca vistas no treino.

---

## 2. O que já foi simplificado no sistema

O protótipo e os relatórios técnicos em `files/` já seguem esta visão:

1. **Comparação direta 1 contra 1:** comparamos apenas o **`Motor SAS`** (protótipo académico de 5 regras fixas, `SAS_R01` a `SAS_R05`, com decisões `APPROVE`, `ALERT` e `BLOCK`) frente ao **`Motor ML (XGBoost)`** (200 árvores de decisão em sequência, pesos por classe e dois limiares operacionais). O segundo modelo de ML foi removido para concentrar o estudo.
2. **Apenas indicadores que se explicam em 30 segundos:**
   - Matriz de Confusão 2×2: **`TP`** (fraude detetada), **`FP`** (falso alarme em compra normal), **`TN`** (compra normal aprovada) e **`FN`** (fraude que passou).
   - **`FPR`** (Taxa de Falsos Positivos): percentagem de clientes honestos incomodados.
   - **Precisão**: percentagem de alertas que eram mesmo fraudes.
   - **Taxa de Deteção (*Recall*)**: percentagem das fraudes reais intercetadas.
   - **Redução de `FP` vs. SAS**, distribuição de ações (`APPROVE / ALERT / BLOCK`) e **latência média** por transação (`ms`).
3. **Execução real e reproduzível (25/12/2026):** backend e painel web correram juntos na VPS Contabo (`185.183.54.206`) via `python main.py --com-frontend`, com acesso no navegador por túnel SSH. No conjunto de teste isolado (`56.962` transações, sendo `98` fraudes), ambos os motores detetaram **`88/98` fraudes (`89,80%`)**, mas o XGBoost reduziu os falsos positivos de **`1.529` para `263` (`-82,8%`)** e os bloqueios de clientes honestos de **`745` para `6` (`-99,2%`)**.

---

## 3. Por que revimos a Fundamentação Teórica

Ao rever a secção `I. FUNDAMENTAÇÃO TEÓRICA` do pré-projeto, identificámos dois problemas opostos:

- **Sobrava complexidade fora do projeto:** havia termos que o grupo não implementou nem mediu (deriva de conceito, aprendizagem federada, *autoencoders*, *LightGBM*, *Random Forest*, XAI, ROC-AUC). Deixar esses termos no texto chama perguntas da banca que não têm relação com o nosso protótipo.
- **Faltavam definições básicas com citação:** conceitos centrais do tema (deteção de fraude, falso positivo, matriz de confusão, Machine Learning e XGBoost) não estavam definidos com fontes próprias na teoria.

Ao mesmo tempo, seguimos uma regra académica rígida: **100% da Fundamentação Teórica tem de se apoiar em citações reais**, sem afirmações ou definições "da cabeça do grupo". Por isso, reunimos nesta pasta os 8 artigos essenciais que definem os conceitos usados no trabalho e cortámos tudo o que duplica ideias ou traz termos-armadilha no título.

---

## 4. Regras para a nova Fundamentação Teórica

- **Teto máximo:** **4 páginas** em Word (fonte 12, espaçamento 1,5), cerca de **1.000 a 1.150 palavras** no total.
- **Quatro subsecções diretas e alinhadas aos objetivos:**
  - **1.1 Deteção de Fraudes Bancárias e Sistemas Baseados em Regras** (~1 página)
  - **1.2 Desequilíbrio dos Dados, Falsos Positivos e Limite da Triagem Humana** (~1 página)
  - **1.3 Machine Learning e o Algoritmo XGBoost** (~0,8 página)
  - **1.4 Avaliação de Desempenho: Matriz de Confusão e Indicadores** (~0,9 página, com tabela 2×2 simples)
- **Preferência por paráfrases claras:** ler o trecho exato no artigo, reescrever em português simples sem distorcer a ideia do autor e colocar a citação `(Autor, Ano)`. Citações diretas curtas ficam reservadas para passagens fáceis de explicar.
- **Cortar referências com problemas ou fora do foco:** ver a secção 3 de `DOIs_e_Catalogo.md`. Não citar nenhum artigo que o grupo não tenha aberto e conferido.

---

## 5. Plano de trabalho daqui em diante

### Passo 1 — Base bibliográfica já concluída nesta pasta (`01` a `08`)
- Os **8 PDFs essenciais** já estão guardados e verificados em `files/artigos/` (`01_Aparicio_et_al_2020` até `08_Sokolova_Lapalme_2009`), cobrindo 100% dos conceitos da nova Fundamentação Teórica de até 4 páginas.
- **Não é necessário comprar `Faceli et al. (2021)`**: as definições de aprendizagem supervisionada, árvores de decisão e matriz de confusão já constam nos PDFs `02`, `04`, `06` e `08`.
- **Única verificação opcional:** se o grupo quiser manter a citação direta de `Wang & Kocaoğullar (2024)` sobre fadiga de alertas, conferir o PDF original usado no pré-projeto para validar o link/DOI real; caso contrário, `05_Carcillo_DalPozzolo_et_al_2018` e `07_DalPozzolo_et_al_2018` já sustentam a limitação da triagem humana.
- `Shah & Makwana (2023)` fica substituído pelos PDFs `01`, `04` e `07`, já que o DOI do pré-projeto estava incorreto.

### Passo 2 — Redigir a nova Fundamentação Teórica (máx. 4 páginas)
- Escrever cada subsecção (`1.1` a `1.4`) usando apenas os trechos confirmados nos PDFs `01` a `08` conforme o mapa da secção 4 de `DOIs_e_Catalogo.md`.
- Ler em voz alta entre os integrantes: se alguma frase soar artificial, difícil ou sem ligação com o protótipo, simplificar na hora.
- Conferir se não restou nenhum termo de fora (como `ROC-AUC`, `XAI`, *autoencoders*, *concept drift*, *Random Forest* ou *LightGBM*).

### Passo 3 — Fechar o relatório final de MIC
- Atualizar capa e folha de rosto (`PROJECTO DE INVESTIGAÇÃO CIENTÍFICA`, `Luanda, Dezembro de 2026`).
- Limpar a Lista de Siglas (deixar apenas siglas que realmente aparecem no texto) e atualizar o Índice de Assuntos.
- Alinhar a Metodologia ao que foi feito de verdade: VPS Contabo, túnel SSH, 5 regras SAS com 3 ações, apenas XGBoost, divisão 80/20 com semente 42 e as métricas simples.
- Inserir o Capítulo de Resultados com os números oficiais de `25/12/2026` (baseados em `files/Relatório de Resultados Experimentais - Projeto MIC.pdf`) e as capturas oficiais (`files/Captura 01` a `Captura 07`).
- Rever todas as referências em APA 7.ª edição, garantindo que cada citação do texto aparece na lista final e vice-versa.

### Passo 4 — Preparar e ensaiar a defesa oral
- Dividir a apresentação entre os **6 integrantes** (2 a 3 minutos cada, total entre 12 e 15 minutos), seguindo a sugestão em `files/Guia de Adequação do Trabalho Final e Defesa - Projeto MIC.pdf`.
- Centrar a narrativa em factos concretos e fáceis de lembrar:
  - o problema real dos bancos (muitos alertas falsos cansam os analistas e irritam clientes);
  - os dois motores em disputa (5 regras fixas SAS vs. XGBoost com árvores em sequência);
  - o empate em deteção (`88/98` fraudes) com queda drástica nos falsos positivos (`1.529 → 263`, `-82,8%`) e nos bloqueios indevidos (`745 → 6`, `-99,2%`).
- Fazer pelo menos um ensaio cronometrado com perguntas rápidas entre os próprios membros. Guardar as capturas nos diapositivos como plano de reserva caso falte internet na sala.
