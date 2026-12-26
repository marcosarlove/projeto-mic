# Catálogo de Artigos e DOIs — Fundamentação Teórica

Este ficheiro lista os 8 artigos guardados e verificados em `files/artigos/`, o estado das fontes que ficaram de fora e as referências do pré-projeto que foram descartadas.

Todos os metadados, páginas e trechos-chave foram conferidos diretamente nos PDFs locais em 26 de dezembro de 2026.

---

## 1. Os 8 artigos baixados e verificados nesta pasta

| Ficheiro local | Págs. | Tamanho | DOI / Identificador oficial | Papel na nova Fundamentação (máx. 4 págs.) |
| :--- | :---: | :---: | :--- | :--- |
| `01_Aparicio_et_al_2020_ARMS_Regras_Fraude.pdf` | 11 | 7,3 MB | `https://doi.org/10.48550/arXiv.2002.06075` | **Secção 1.1:** como operam sistemas de regras (condições e ações aceitar, alertar e recusar, prioridades) e por que acumulam manutenção cara e revisões manuais em excesso. |
| `02_Compagnino_et_al_2025_Introducao_ML_Detecao_Fraudes.pdf` | 32 | 551 KB | `https://doi.org/10.3390/app152111787` | **Secções 1.1, 1.2, 1.3 e 1.4:** revisão recente que cobre tipos de fraude (sec. 2), aprendizagem supervisionada e combinação de árvores (sec. 4.1 e 4.4), desequilíbrio da base (sec. 5.1 e 5.5) e métricas de classificação (sec. 6.1). **Corrige o fascículo e o DOI errados do pré-projeto.** |
| `03_Chen_Guestrin_2016_XGBoost.pdf` | 13 | 923 KB | `https://doi.org/10.1145/2939672.2939785` *(preprint: `arXiv:1603.02754`)* | **Secção 1.3:** artigo oficial dos criadores do XGBoost. Usar apenas a introdução e a ideia geral de árvores de decisão em sequência, sem fórmulas matemáticas. |
| `04_Lucas_Jurgovsky_2020_Survey_Fraude_Cartao_ML.pdf` | 31 | 2,3 MB | `https://doi.org/10.48550/arXiv.2010.06479` | **Apoio / substituto aberto de `Shah & Makwana (2023)`:** cobre características da base de transações com cartão (sec. 1.1), matriz de confusão e métricas (sec. 1.2) e dados desequilibrados (sec. 2). Ignorar a sec. 3 (*dataset shift*) e a sec. 5 (LSTM/HMM) para não puxar temas fora do projeto. |
| `05_Carcillo_DalPozzolo_et_al_2018_Fraude_Cartao_ULB.pdf` | 33 | 3,6 MB | `https://doi.org/10.48550/arXiv.1709.08920` *(manuscrito submetido à Information Fusion, 2017)* | **Apoio da mesma equipa ULB/Worldline:** reforça o papel e o limite operacional dos investigadores humanos na triagem de alertas enviados pelos sistemas de deteção. |
| `06_Bolton_Hand_2002_Statistical_Fraud_Detection.pdf` | 21 | 231 KB | `https://doi.org/10.1214/ss/1042727940` | **Secções 1.1 e 1.3:** prevenção vs. deteção de fraudes, atrito com clientes (sec. 1) e definição de aprendizagem supervisionada baseada em casos históricos rotulados (sec. 2). |
| `07_DalPozzolo_et_al_2018_Credit_Card_Fraud_Detection.pdf` | 14 | 2,7 MB | `https://doi.org/10.1109/TNNLS.2017.2736643` | **Secções 1.1 e 1.2 (artigo oficial da base):** regras manuais `IF ... THEN ...`, desequilíbrio extremo entre transações legítimas e fraudes e limite de transações que os analistas conseguem verificar. |
| `08_Sokolova_Lapalme_2009_Performance_Measures_Classification.pdf` | 11 | 240 KB | `https://doi.org/10.1016/j.ipm.2009.03.002` | **Secção 1.4:** Matriz de Confusão binária (`TP`, `FP`, `TN`, `FN`, Tabela 1) e definições formais de Precisão, *Recall*/Sensibilidade e Especificidade/`FPR` (Tabela 2). |

### Referências em APA (7.ª edição) dos 8 PDFs locais

1. Aparício, D., Barata, R., Bravo, J., Ascensão, J. T., & Bizarro, P. (2020). *ARMS: Automated rules management system for fraud detection*. arXiv:2002.06075. `https://doi.org/10.48550/arXiv.2002.06075`
2. Bolton, R. J., & Hand, D. J. (2002). Statistical fraud detection: A review. *Statistical Science*, *17*(3), 235–255. `https://doi.org/10.1214/ss/1042727940`
3. Carcillo, F., Dal Pozzolo, A., Le Borgne, Y.-A., Caelen, O., Mazzer, Y., & Bontempi, G. (2017). *SCARFF: A scalable framework for streaming credit card fraud detection with Spark*. arXiv:1709.08920. `https://doi.org/10.48550/arXiv.1709.08920`
4. Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting system. In *Proceedings of the 22nd ACM SIGKDD International Conference on Knowledge Discovery and Data Mining* (pp. 785–794). Association for Computing Machinery. `https://doi.org/10.1145/2939672.2939785`
5. Compagnino, A. A., Maruccia, Y., Cavuoti, S., Riccio, G., Tutone, A., Crupi, R., & Pagliaro, A. (2025). An introduction to machine learning methods for fraud detection. *Applied Sciences*, *15*(21), 11787. `https://doi.org/10.3390/app152111787`
6. Dal Pozzolo, A., Boracchi, G., Caelen, O., Alippi, C., & Bontempi, G. (2018). Credit card fraud detection: A realistic modeling and a novel learning strategy. *IEEE Transactions on Neural Networks and Learning Systems*, *29*(8), 3784–3797. `https://doi.org/10.1109/TNNLS.2017.2736643`
7. Lucas, Y., & Jurgovsky, J. (2020). *Credit card fraud detection using machine learning: A survey*. arXiv:2010.06479. `https://doi.org/10.48550/arXiv.2010.06479`
8. Sokolova, M., & Lapalme, G. (2009). A systematic analysis of performance measures for classification tasks. *Information Processing & Management*, *45*(4), 427–437. `https://doi.org/10.1016/j.ipm.2009.03.002`

---

## 2. Estado das restantes fontes (nenhuma compra necessária)

| Referência | Situação atual | Orientação para o grupo |
| :--- | :--- | :--- |
| **Faceli et al. (2021)** — *Inteligência artificial: Uma abordagem de aprendizado de máquina* (2.ª ed., LTC, `ISBN 978-85-216-3734-9`) | Livro comercial disponível apenas para compra. | **Não precisa de ser comprado.** Os conceitos de aprendizagem supervisionada, árvores de decisão e matriz de confusão já estão confirmados dentro dos PDFs `02`, `04`, `06` e `08` desta pasta. Se quiserem mais um artigo em acesso aberto sobre Machine Learning em geral, fica como opção **Sarker (2021)** (`https://doi.org/10.1007/s42979-021-00592-x`). |
| **Wang, C.-C., & Kocaoğullar, Q. (2024)** — *The Metascience*, *2*(4), 155–170 | **Opcional.** O DOI do pré-projeto (`10.59652/metascience.v2i4.241`) não resolveu em registos públicos e a ligação da revista devolveu HTTP 404. | Os artigos `05` e `07` já documentam a limitação da capacidade de análise humana. Só vale manter a citação direta sobre fadiga de alertas se o grupo abrir o PDF original guardado na fase do pré-projeto e confirmar o endereço real. |
| **Shah, A., & Makwana, Y. (2023)** — *Credit card fraud detection* | O DOI `10.17148/IJARCCE.2023.12501` do pré-projeto aponta para um artigo alheio (educação policial). | **Substituído** pelos PDFs já guardados `01_Aparicio_et_al_2020`, `04_Lucas_Jurgovsky_2020` e `07_DalPozzolo_et_al_2018`. |

---

## 3. Referências antigas removidas do Pré-Projeto

Estas cinco referências constavam em `files/Pré projeto MIC.txt` e saem da Fundamentação Teórica e da lista final de referências:

| Referência removida | Razão do corte |
| :--- | :--- |
| **AbouGrad & Sankuru (2025)** | Revista e DOI incorretos no pré-projeto (o artigo real está na *Mathematics*, `10.3390/math13132110`) e trata de *autoencoders* e aprendizagem federada, fora do escopo do protótipo. |
| **Awad et al. (2024/2026)** | Ano, volume e DOI desatualizados (registo real: *Scientific Reports*, 2026, `10.1038/s41598-026-49939-5`), traz *Explainable AI (XAI)* no título e compara quatro modelos que o grupo não implementou. |
| **Adebayo et al. (2023)** | Destaca *concept drift* no título. Como a base experimental abrange 48 horas e o teste não mede deriva temporal, manter esta fonte convida perguntas difíceis na defesa. |
| **Ibrahim et al. (2025)** | Foca comércio eletrónico e propõe um motor de regras por pontuação como alternativa leve ao ML, contradizendo o uso que o pré-projeto fez da fonte. |
| **Dimakunne et al. (2021)** | Repete argumentos já sustentados por Dal Pozzolo et al. (2018) e Compagnino et al. (2025). Remover reduz o texto para caber no teto de 4 páginas. |

---

## 4. Mapa rápido por subsecção (100% coberto pelos PDFs locais `01`–`08`)

| Subsecção | Limite aproximado | PDFs locais usados |
| :--- | :---: | :--- |
| **1.1 Deteção de Fraudes Bancárias e Sistemas Baseados em Regras** | ~1,0 pág. (~280 palavras) | `06_Bolton_Hand_2002` (sec. 1) · `01_Aparicio_et_al_2020` · `07_DalPozzolo_et_al_2018` (regras `IF ... THEN ...`) · `02_Compagnino_et_al_2025` (sec. 2) |
| **1.2 Desequilíbrio dos Dados, Falsos Positivos e Limite da Triagem Humana** | ~1,0 pág. (~290 palavras) | `07_DalPozzolo_et_al_2018` · `05_Carcillo_DalPozzolo_et_al_2018` · `02_Compagnino_et_al_2025` (sec. 5.5) *(+ `Wang & Kocaoğullar, 2024` apenas se confirmado o PDF original)* |
| **1.3 Machine Learning e o Algoritmo XGBoost** | ~0,8 pág. (~230 palavras) | `06_Bolton_Hand_2002` (sec. 2) · `02_Compagnino_et_al_2025` (sec. 4.1 e 4.4) · `03_Chen_Guestrin_2016` |
| **1.4 Avaliação de Desempenho: Matriz de Confusão e Indicadores** | ~0,9 pág. (~240 palavras + tabela 2×2) | `08_Sokolova_Lapalme_2009` (Tabelas 1 e 2) · `02_Compagnino_et_al_2025` (sec. 6.1) · `04_Lucas_Jurgovsky_2020` (sec. 1.2) |
