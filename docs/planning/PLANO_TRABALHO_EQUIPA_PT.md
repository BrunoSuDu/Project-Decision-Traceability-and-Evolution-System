# Plano de trabalho e distribuição de tarefas da equipa

**Projeto:** Project Decision Traceability and Evolution System  
**Unidade curricular:** IACD, 2026/2027  
**Data de referência:** 23 de outubro de 2026  
**Equipa:** três membros, identificados provisoriamente por A, B e C  
**Versão:** proposta 0.1 para atribuição de nomes e confirmação pela equipa

Este plano organiza o trabalho a partir do código e dos requisitos existentes. As tarefas e as interfaces abaixo são propostas de implementação; não representam funcionalidades já concluídas, contratos definitivos ou uma distribuição nominal já aprovada.

O planeamento é apresentado por marcos. A equipa deve acrescentar as datas depois de confirmar a disponibilidade dos membros e os prazos da unidade curricular.

**Estado da implementação em 29-10-2026:** o ponto de partida da secção 2 conserva a situação histórica de 23-10-2026. Em `develop`, revisão `8cde777`, A fornece a análise Git/Ollama, B a persistência e revisão, e C o serviço de tarefas, worker, polling e arranque com PostgreSQL. O fluxo real de análise e gravação completou 20/20 unidades com contexto 16384; isto não comprova a qualidade das propostas nem a aceitação de toda a PoC. A geração real de respostas, a importação selecionada de documentos/discussões e a recuperação completa por backup continuam por concluir. Para executar, consultar o [guia do runtime](../runbooks/C_RUNTIME.md). Esta atualização não transforma a proposta de distribuição ou os ADRs em decisões formalmente aceites pela equipa.

## 1. Objetivo comum e limites da prova de conceito

O objetivo é explicar a evolução das decisões de um projeto através de evidências verificáveis e revisão humana.

O primeiro resultado integrado deve permitir:

**Ler o histórico Git → organizar alterações relacionadas → extrair candidatos com evidências → rever na interface Web → guardar o resultado da revisão.**

A versão completa da prova de conceito acrescenta uma cronologia, perguntas individuais sobre o histórico aprovado, deteção periódica de novas alterações e recuperação de tarefas interrompidas.

Manter os limites já definidos:

- Um repositório de demonstração pequeno e um ramo configurado.
- Um único anfitrião, com três componentes de execução: Web/API, um worker e uma base de dados independente.
- Web e worker partilham a mesma base de código, com pontos de entrada separados.
- Acesso de leitura às fontes; as edições de revisão alteram apenas registos internos.
- Documentos de texto versionados e, opcionalmente, exportações de discussões fornecidas pelo utilizador.
- Zero ou mais candidatos por conjunto de alterações; uma alteração pode não representar qualquer decisão.
- Correlação entre vários repositórios, FR-10, fica fora desta prova de conceito.
- As necessidades e os critérios orientam a seleção das tecnologias. Este plano não escolhe um produto de base de dados, uma framework Web ou um fornecedor de IA.

## 2. Ponto de partida verificado

A referência local utilizada para preparar o plano é o commit `a8b4d58`, já integrado em `develop` através do [PR #1](https://github.com/BrunoSuDu/Project-Decision-Traceability-and-Evolution-System/pull/1). A fusão inicial foi autorizada pelo utilizador como uma exceção única à revisão por outro membro; a regra normal continua a aplicar-se às alterações seguintes.

| Elemento | Situação de partida | Consequência para o planeamento |
| --- | --- | --- |
| Extrator de histórico Git | Existe em [pipeline/extract_commits.py](../../pipeline/extract_commits.py) | A deve reutilizá-lo e avaliar as lacunas antes de o alterar |
| Testes do extrator | Sete verificações passaram na preparação inicial | São evidência de aquisição parcial; não validam IA, interface, worker ou aplicação completa |
| Dockerfile do extrator | Existe em [pipeline/Dockerfile](../../pipeline/Dockerfile) | C deve validar a imagem e a execução; a existência do ficheiro não prova o funcionamento |
| Requisitos e responsabilidades | Registados no [pacote de engenharia](../PL2_Engineering_Package_v2.1.xlsx) | Os identificadores FR, NFR, C e R mantêm-se como referência |
| Arquitetura | Três [vistas preliminares](../architecture/ARCHITECTURE.md) | A equipa deve confirmar coerência e completar as decisões em aberto |
| Raciocínio de separação Web/worker | [ADR-0001](../decisions/ADR-0001-web-worker-separation.md) tem estado Proposed | A integração inicial não transforma automaticamente a proposta em decisão arquitetural aceite |
| Aplicação funcional | IA, revisão Web, base de dados, worker, cronologia, perguntas e polling ainda não estão implementados | O primeiro marco deve construir uma sequência funcional pequena |
| CI e operação completa | Não verificados na inicialização | C prepara verificações proporcionais ao código realmente existente |

O extrator atual guarda metadados, alterações de ficheiros e diffs. Compara os commits com o primeiro pai e assinala alguns ficheiros adicionados e posteriormente removidos. Estas observações não estabelecem, por si só, uma decisão, uma reversão ou o motivo de uma alteração.

A leitura de documentos selecionados e de exportações de discussões ainda tem de ser implementada. Não considerar R-01 concluída apenas por existir o extrator Git.

## 3. Distribuição principal e equilíbrio de trabalho

| Membro | Responsabilidade principal | Entrega no primeiro marco funcional | Evolução posterior |
| --- | --- | --- | --- |
| A | Aquisição de evidências e análise por IA | Histórico e documentos transformados em candidatos estruturados, com referências e motivos explicitamente conhecidos ou desconhecidos | Recuperação de decisões aprovadas e geração de respostas com citações |
| B | Persistência, Web/API e revisão humana | Guardar evidências/propostas e permitir consultar, editar, aprovar ou rejeitar candidatos | Cronologia, interface de perguntas e apresentação de tarefas/versões |
| C | Execução em segundo plano, configuração e operação | Um worker executa tarefas de importação/análise; a equipa consegue iniciar os componentes e observar estados/erros | Polling, deduplicação, recuperação, CI e validação operacional |

Cada membro é responsável pelo código, testes, documentação e evidências do seu módulo. A autoria do código já existente não é atribuída retroativamente ao membro que o irá manter.

Para equilibrar o esforço:

- B concentra a manutenção do esquema persistente; A e C participam na definição dos campos e invariantes.
- A prepara as evidências e a lógica de perguntas; B implementa a respetiva apresentação e contrato Web.
- C implementa a semântica das tarefas; B apresenta os estados e as ações na interface.
- A/B definem a persistência dos resultados; B/C verificam a atomicidade entre resultados e conclusão.
- A integração e os ensaios de ponta a ponta são trabalho dos três.
- Reavaliar a carga em cada marco, sobretudo quando a interface de B ou a integração de C acumularem dependências. Dividir subtarefas concretas e registar o novo responsável.

### 3.1. Atribuição nominal a preencher

| Papel | Nome / identificador confirmado | Disponibilidade | Apoio de substituição |
| --- | --- | --- | --- |
| A | A preencher pela equipa | A confirmar | B conhece o formato dos candidatos; C conhece a execução da análise |
| B | A preencher pela equipa | A confirmar | A conhece a proveniência; C conhece a persistência das tarefas |
| C | A preencher pela equipa | A confirmar | A sabe executar o analisador; B sabe operar o serviço Web |

Não inferir estes nomes a partir do proprietário do repositório ou da configuração Git de um computador.

## 4. Trabalho detalhado do membro A: evidências e IA

### A-01. Preparar o repositório e os casos de demonstração

- **Entradas:** âmbito da PoC, extrator atual e restrições C-01/C-02.
- **Trabalho:** propor um repositório/ramo pequeno, registar a revisão usada e preparar exemplos de histórico representativos.
- **Casos mínimos:** alteração com motivo explícito, alteração sem motivo documentado e alteração exclusivamente de formatação/manutenção.
- **Entrega:** identificação da fonte, inventário dos casos e resultados esperados, separados de qualquer saída da IA.
- **Aceitação:** outro membro encontra cada caso e a sua evidência original. Dados ou históricos artificiais estão identificados como sintéticos.
- **Apoio:** C verifica leitura das fontes; B confirma que os casos cobrem a revisão na interface.

### A-02. Completar a aquisição de evidências

- **Trabalho:** reutilizar a extração Git e acrescentar leitura de documentos de texto selecionados; permitir exportações de discussões fornecidas pelo utilizador, quando disponíveis.
- **Preservar:** conteúdo, identificador original, caminho/URL, revisão e informação temporal disponível.
- **Tratar:** material ausente, diffs truncados, ficheiros binários e formatos não suportados, sem os apresentar como evidência completa.
- **Entrega:** uma representação comum das evidências e verificações de importação.
- **Aceitação:** cada item pode ser reencontrado na fonte; material em falta é assinalado; as fontes não são modificadas.
- **Dependências:** contrato de evidência acordado com B; configuração de fonte fornecida por C.

### A-03. Agrupar alterações relacionadas

- **Trabalho:** formar conjuntos de alterações a partir de referências explícitas partilhadas a PRs ou issues, dentro do lote de análise.
- **Regra:** um commit sem referência explícita forma o seu próprio conjunto.
- **Preservar:** a lista de commits de origem e a referência que justifica o agrupamento.
- **Entrega:** agrupador verificável com exemplos ligados e não ligados.
- **Aceitação:** o agrupamento segue as referências reais e não assume que um conjunto equivale a uma decisão.
- **Questão a fechar:** como tratar commits com várias referências explícitas sem criar pertenças ambíguas ou duplicação involuntária.
- **Dependências:** A-02 e identificadores estáveis acordados com B/C.

### A-04. Extrair candidatos estruturados por IA

- **Trabalho:** construir um adaptador de análise, a configuração do modelo/prompt e a validação da estrutura devolvida.
- **Separar:** o que mudou, o motivo documentado e as referências que suportam cada afirmação.
- **Motivo ausente:** usar um estado explícito de desconhecimento; não preencher o motivo com uma explicação plausível.
- **Entrega:** lista de zero ou mais candidatos e metadados da execução.
- **Aceitação:** o caso de formatação pode produzir zero candidatos; um motivo documentado tem evidência; retirar essa evidência faz o motivo passar a desconhecido.
- **Dependências:** A-03, contrato de candidato e configuração de IA.
- **Limite:** a análise não grava aprovações e não executa instruções encontradas nas fontes.

### A-05. Avaliar análise e proveniência

- **Trabalho:** verificar os casos de demonstração, existência das referências citadas, ausência de motivos inventados e comportamento perante evidência incompleta.
- **Entrega:** resultados reproduzíveis, versão do modelo/prompt, limitações e exemplos de falha.
- **Aceitação:** outro membro consegue comparar os resultados com as fontes e distinguir uma proposta da IA de uma decisão revista.
- **Critério de progresso:** demonstrar as propriedades necessárias à PoC, sem alegar qualidade universal a partir de poucos exemplos.
- **Dependências:** A-04; apoio de B na inspeção de registos e de C na repetição de tarefas.

### A-06. Implementar recuperação e respostas sobre o histórico aprovado

- **Momento:** depois de o primeiro ciclo de revisão estar integrado.
- **Trabalho:** recuperar decisões aprovadas relevantes e produzir uma resposta a uma pergunta, com citações e cobertura de versões.
- **Entrega:** lógica de resposta consumida pela interface de B.
- **Aceitação:** decisões rejeitadas ou pendentes não sustentam respostas; revisões das fontes são identificadas; atualizações detetadas/importadas ainda pendentes são assinaladas.
- **Limite:** uma decisão antiga não prova o estado atual do código ou da aplicação instalada.
- **Dependências:** persistência e consultas de B; estado de atualização mantido por C.

## 5. Trabalho detalhado do membro B: dados e revisão Web

### B-01. Coordenar o modelo persistente e os contratos partilhados

- **Trabalho:** definir, com A/C, os registos de evidência, conjuntos de alterações, execuções, candidatos/decisões, revisões e tarefas.
- **Entrega:** esquema lógico, restrições de integridade e estratégia de evolução do esquema.
- **Aceitação:** proposta original, alterações humanas e fontes têm identidades/proveniência distintas; tarefas/resultados têm chaves estáveis.
- **Dependências:** M0, descrito na secção de marcos.
- **Responsabilidade:** B mantém a definição central do esquema; alterações posteriores são revistas pelos membros afetados.

### B-02. Implementar persistência e operações atómicas

- **Trabalho:** guardar evidências, execuções e candidatos; preservar revisões e edições já aprovadas.
- **Integração com C:** guardar cada resultado de análise e o respetivo marcador de conclusão de forma atómica.
- **Entrega:** operações de armazenamento utilizadas pelo analisador e pelo worker.
- **Aceitação:** reiniciar os componentes preserva dados; uma falha durante a gravação não deixa um resultado parcial marcado como concluído.
- **Dependências:** B-01 e acordo sobre a chave de análise.
- **Apoio:** A confirma a integridade das fontes; C testa interrupções/repetições.

### B-03. Construir consulta de candidatos e evidências

- **Trabalho:** disponibilizar uma interface Web mínima e as operações de API necessárias.
- **Interface inicial:** lista de candidatos, detalhe, evidências originais e informação da execução.
- **Entrega:** consulta utilizável com dados de demonstração e, depois, com resultados de A.
- **Aceitação:** o utilizador consegue abrir a evidência e identificar de que revisão veio a proposta.
- **Dependências:** B-01/B-02; usar exemplos sintéticos identificados enquanto A desenvolve a análise.

### B-04. Implementar edição, aprovação e rejeição

- **Trabalho:** editar título, descrição e motivo; aprovar ou rejeitar; preservar o conteúdo original da IA e a revisão humana.
- **Registar:** identidade de revisão segundo o mecanismo acordado, momento, estado e alterações introduzidas.
- **Entrega:** percurso completo de revisão pela interface.
- **Aceitação:** a aprovação torna a decisão consultável no histórico; a rejeição não. A aprovação não transforma uma explicação adicionada por uma pessoa em evidência histórica original.
- **Dependências:** B-02/B-03 e contrato de revisão.
- **Questão a fechar:** identificação dos revisores e controlo de acesso compatíveis com o âmbito demonstrado.

### B-05. Acrescentar cronologia, perguntas e apresentação das tarefas

- **Momento:** depois de a revisão básica funcionar.
- **Cronologia:** ordenar decisões aprovadas pelo timestamp do primeiro commit associado; mostrar o momento de revisão separadamente.
- **Perguntas:** apresentar a resposta de A, citações, cobertura e avisos de atualização.
- **Tarefas:** apresentar estados e erros de C, com sincronização manual e repetição de tarefas falhadas.
- **Entrega:** vistas pequenas sobre os mesmos registos persistentes.
- **Aceitação:** os dois momentos temporais são claros; cada entrada abre a evidência; tarefas e avisos refletem o estado real.
- **Limite:** o tempo da fonte não é apresentado como data histórica de decisão verificada.

### B-06. Validar persistência e utilização sem IA

- **Trabalho:** testar revisão, preservação do original, reinícios, disponibilidade de registos e comunicação de erros.
- **Entrega:** verificações e exemplos de utilização ligados aos requisitos.
- **Aceitação:** com a IA indisponível, os registos e evidências já guardados continuam consultáveis e a revisão funciona; as operações dependentes de IA comunicam a indisponibilidade.
- **Dependências:** B-02/B-04 e apoio de C para falhas controladas.
- **Documentação:** modelo de dados, contratos Web e percurso de revisão.

## 6. Trabalho detalhado do membro C: tarefas e operação

### C-01. Preparar configuração e pontos de entrada

- **Trabalho:** separar os pontos de entrada Web e worker na mesma base de código; fornecer configuração de fonte, ramo, intervalo de polling, IA e base de dados fora do código.
- **Entrega:** configuração de exemplo sem segredos e forma clara de arrancar cada componente.
- **Aceitação:** o mesmo pacote funciona em duas configurações suportadas sem alteração de código.
- **Dependências:** contratos iniciais e solução de execução selecionada segundo os critérios.
- **Apoio:** A define os parâmetros do analisador; B define os parâmetros de persistência.

### C-02. Executar tarefas com um único worker

- **Trabalho:** obter uma tarefa pendente, invocar aquisição/análise e guardar o resultado através das operações acordadas com B.
- **Estados:** `Queued`, `Running`, `Completed` e `Failed`.
- **Entrega:** execução serial observável e consultável pela interface.
- **Aceitação:** uma sincronização manual percorre os estados corretos; uma análise concluída com zero candidatos continua a ser um sucesso.
- **Dependências:** contrato de tarefa, adaptador de A e armazenamento de B.
- **Paralelismo inicial:** usar um analisador simulado identificado para testar coordenação enquanto A-04 está em desenvolvimento.

### C-03. Garantir deduplicação e conclusão consistente

- **Trabalho:** reutilizar análises concluídas para a mesma unidade de fonte/conteúdo/configuração e evitar tarefas duplicadas para o mesmo lote detetado.
- **Chave:** combinar repositório/ramo, unidade e conteúdo da fonte e versão de configuração; guardar a revisão analisada como metadado explícito.
- **Entrega:** política de identidade/reutilização, restrições persistentes e ensaios de repetição.
- **Aceitação:** repetir a entrada inalterada não duplica candidatos nem remove edições aprovadas; resultados e conclusão são consistentes.
- **Dependências:** A-03/A-04, B-01/B-02.
- **Atenção de desenho:** não invalidar automaticamente análises antigas inalteradas apenas porque a cabeça do ramo avançou.

### C-04. Tratar falhas, interrupções e repetição manual

- **Trabalho:** expor um erro compreensível, permitir repetir uma tarefa falhada e tratar tarefas que ficaram em `Running` após uma interrupção.
- **Arranque:** marcar essas tarefas como `Failed`, com indicação de interrupção.
- **Entrega:** operações para sincronização/repetição e recuperação do worker, consumidas pela Web/API.
- **Aceitação:** a repetição pode concluir sem duplicar resultados; o erro anterior mantém proveniência suficiente para diagnóstico.
- **Limite:** tarefas falhadas aguardam repetição manual; o polling não as recria continuamente.
- **Dependências:** C-02/C-03 e persistência de B.

### C-05. Detetar atualizações do ramo

- **Momento:** depois da sincronização manual e da deduplicação.
- **Trabalho:** comparar periodicamente a revisão do ramo configurado com o estado guardado, identificar material novo e criar uma tarefa por lote ainda não visto.
- **Entrega:** polling configurável e estado das revisões detetadas/importadas/analisadas necessário aos avisos de cobertura.
- **Aceitação:** uma alteração nova gera trabalho sem ação manual; o ramo inalterado não gera tarefas repetidas; uma falha aguarda a ação de repetição apropriada.
- **Dependências:** C-03/C-04 e estratégia de importação incremental de A.

### C-06. Validar empacotamento, CI e operação

- **Trabalho:** validar o Dockerfile existente e o arranque dos três componentes; configurar verificações de CI proporcionais; disponibilizar logs e um guia operacional.
- **Entrega:** procedimento reproduzível, informação de versão/configuração, verificações de saúde, paragem/reinício e recuperação.
- **Aceitação:** outro membro arranca o sistema e demonstra importação, revisão, cronologia, perguntas e deteção de atualizações.
- **Ensaios:** persistência após reinício, indisponibilidade da IA, interrupção do worker e leitura das fontes sem alterações.
- **Limite:** políticas em Markdown não provam que proteções GitHub ou CI estejam configuradas; guardar evidência da configuração e execução reais.
- **Dependências:** B-02 e as funcionalidades integradas. A/B participam nos ensaios e documentam os resultados dos seus módulos.

## 7. Responsabilidades do sistema e colaboração

Os identificadores seguintes vêm da folha Responsibilities do pacote de engenharia.

| Responsabilidade | Responsável principal | Colaboração necessária |
| --- | --- | --- |
| R-01: adquirir evidências | A | C: configuração/leitura; B: persistência e proveniência |
| R-02: agrupar alterações | A | B/C: identidade estável e reutilização |
| R-03: extrair candidatos | A | B: representação persistente; C: execução e configuração |
| R-04: rever candidatos | B | A: significado das evidências; C: disponibilidade operacional |
| R-05: persistir registos | B | A: conteúdo/proveniência; C: conclusão atómica das tarefas |
| R-06: recuperar e responder | A, pela lógica | B: API/interface e consultas; C: avisos de cobertura/estado |
| R-07: detetar atualizações | C | A: material novo; B: estado persistente |
| R-08: executar e acompanhar tarefas | C | B: armazenamento/interface; A: analisador invocado |
| R-09: apresentar interface Web | B | A: respostas; C: tarefas, erros e revisões detetadas |
| R-10: configurar execução | C | A/B: parâmetros e validação dos respetivos módulos |
| R-11: empacotar e arrancar a PoC | C | A/B: reprodução e validação de ponta a ponta |

A responsabilidade principal indica coordenação e aceitação técnica, não propriedade exclusiva. Cada membro deve conseguir explicar as fronteiras e o percurso completo do sistema.

## 8. Contratos a acordar antes do desenvolvimento paralelo

### 8.1. Registos mínimos propostos

Os nomes dos campos são uma proposta técnica em inglês para facilitar a integração. Os tipos, formatos e interfaces definitivos são acordados pela equipa em M0.

| Registo | Informação mínima | Responsabilidade |
| --- | --- | --- |
| Evidence | Identificador, tipo de fonte, conteúdo, repositório/ramo, revisão, caminho/URL/ID original e momento da fonte quando conhecido | A produz; B guarda |
| ChangeSet | Identificador, commits associados, referências explícitas e cobertura das fontes | A produz; B guarda; C usa a identidade |
| AnalysisRun | Repositório, ramo, revisão analisada, momento de análise, modelo, versão do prompt/configuração e chave de análise | A/C produzem; B guarda |
| Candidate | Identificador, conjunto de alterações, título, descrição da mudança, motivo, estado do motivo, evidências citadas e proposta original da IA | A produz; B guarda e apresenta |
| Review | Candidato, edição humana, revisor identificado segundo o mecanismo acordado, momento e aprovação/rejeição | B mantém |
| Task | Identificador, unidade/lote de entrada, chave de execução, estado, momentos e erro quando existir | C controla; B guarda/apresenta |
| RevisionCoverage | Revisões detetadas, importadas e analisadas, e trabalho ainda pendente de análise/revisão | C/B mantêm; A/B usam nas respostas |

Regras comuns:

1. Conteúdo original da IA, conteúdo da fonte e adições humanas ficam distinguíveis.
2. Falta de informação não é substituída por dados inventados.
3. Guardar resultado e marcador de conclusão de forma atómica.
4. Preservar decisões aprovadas quando chegam fontes novas ou se repete trabalho concluído.
5. Separar tempo da fonte, momento de registo, análise e revisão.
6. Não usar um timestamp de commit como data verificada em que uma decisão foi tomada.
7. Selecionar explicitamente os documentos de entrada. Propostas, respostas, resumos e logs gerados pelo próprio sistema ficam excluídos por omissão de nova ingestão de evidências.

### 8.2. Interfaces lógicas propostas

| Operação lógica | Entrada | Saída / efeito | Responsável |
| --- | --- | --- | --- |
| Adquirir evidências | Fonte/ramo/revisão e seleção de documentos | Evidências e indicação de material ausente/incompleto | A |
| Agrupar alterações | Evidências e referências explícitas | Conjuntos com pertença rastreável | A |
| Analisar conjunto | Conjunto, evidências e configuração versionada | Zero ou mais candidatos e metadados de análise | A |
| Guardar análise concluída | Chave, resultado, metadados e identidade da tarefa | Persistência atómica ou erro explícito | B, com C |
| Rever candidato | Identificador, edição e ação humana | Revisão preservada e novo estado | B |
| Pedir sincronização / repetição | Configuração ou tarefa falhada | Tarefa identificada e estado observável | C, exposto por B |
| Responder a pergunta | Pergunta, histórico aprovado e cobertura | Resposta, citações e avisos | A, exposto por B |

Estas operações não fixam endpoints HTTP ou chamadas de biblioteca. A equipa deve confirmar onde cada operação corre na arquitetura e documentar as alterações do contrato.

### 8.3. Trabalho em paralelo sem bloqueios artificiais

- A utiliza evidências locais pequenas e compara resultados sem depender da interface concluída.
- B desenvolve consulta/revisão com candidatos sintéticos identificados, seguindo o contrato acordado.
- C testa estados e falhas com um analisador simulado identificado, substituindo-o depois pela implementação de A.
- Nenhum ensaio com respostas simuladas é apresentado como validação da qualidade ou disponibilidade da IA real.
- Alterações aos campos ou estados partilhados são comunicadas e revistas pelos membros afetados antes da integração.

## 9. Marcos e ordem de integração

| Marco | Resultado integrado | A | B | C | Critério de saída |
| --- | --- | --- | --- | --- | --- |
| M0: acordo inicial | Fonte, casos e contratos definidos | Propõe evidências/casos | Coordena esquema e contrato de revisão | Define tarefa, configuração e arranque | Os três conseguem explicar entradas, saídas e estados; decisões em aberto ficam registadas |
| M1: primeiro ciclo funcional | Importar, analisar, rever e guardar | A-01 a A-05 em âmbito mínimo | B-01 a B-04 | C-01/C-02 e conclusão atómica com B | Um caso percorre a sequência real; também se demonstra motivo desconhecido e zero candidatos |
| M2: histórico e atualizações | Cronologia, pergunta citada e novo material | A-06 e apoio à importação incremental | B-05 | C-03/C-04/C-05 em âmbito funcional | Nova alteração gera trabalho; resposta usa apenas histórico aprovado e assinala cobertura incompleta |
| M3: recuperação e reprodução | Falhas controladas e arranque repetível | Valida fontes/propostas | B-06 | Ensaios de C-04/C-06 e estabilização | Reinício, repetição, indisponibilidade de IA e arranque por outro membro têm evidência |
| M4: consolidação e defesa | Demonstração, relatório e limitações | Explica evidências/IA | Explica dados/revisão | Explica execução/operação | Cada membro explica o sistema completo e apresenta contribuições verificáveis |

Alguns elementos de recuperação/deduplicação devem ser definidos em M0 e implementados cedo, mesmo que a demonstração completa seja em M3. Não adiar decisões de identidade, atomicidade ou preservação da revisão até ao fim.

Ordem sugerida dos primeiros incrementos:

1. Contratos e conjunto de demonstração.
2. Persistência mínima e execução de tarefas com dados simulados identificados.
3. Aquisição/agrupamento reais.
4. Análise real ligada ao worker e gravação atómica.
5. Revisão humana de ponta a ponta.
6. Cronologia, perguntas e polling.
7. Ensaios operacionais e consolidação da demonstração.

Integrar incrementos pequenos. Uma entrega de código parcial deve explicitar o que funciona, o que depende de outro módulo e como foi verificada.

## 10. Matriz de requisitos e aceitação

Os critérios completos permanecem no [plano de aceitação](../validation/ACCEPTANCE.md). Esta tabela distribui a sua preparação e execução, sem alterar prioridades ou declarar requisitos concluídos.

| Requisito | Responsável principal | Apoio | Evidência / referência |
| --- | --- | --- | --- |
| FR-01: fontes e documentos | A | B/C | AC-01: IDs/revisões, material ausente e exportação de discussão quando fornecida |
| FR-02: agrupamento explícito | A | B/C | AC-02: exemplos ligados e não ligados |
| FR-03: candidatos com evidência | A | B | AC-03: motivo documentado/desconhecido e zero candidatos |
| FR-04: revisão Web | B | A | AC-04: editar, aprovar e rejeitar |
| FR-05: original e alterações humanas | B | A/C | AC-05: proveniência e histórico de revisão |
| FR-06: perguntas sobre histórico aprovado | A | B/C | AC-06: citações, cobertura e avisos |
| FR-07: cronologia | B | A | AC-07: tempo da fonte separado do momento de revisão |
| FR-08: deteção automática | C | A/B | AC-08: novo lote uma vez; ramo inalterado sem trabalho duplicado |
| FR-09: sincronização e repetição | C | B | AC-09: ações Web e quatro estados de tarefa |
| FR-10: vários repositórios | Fora do âmbito | Equipa | AC-10: Not Now; sem implementação prevista nesta PoC |
| NFR-01: persistência | B | C | AC-11: registos mantidos após reinício |
| NFR-02: idempotência | C | A/B | AC-12: reutilização e preservação de edições aprovadas |
| NFR-03: recuperação de falhas | C | B | AC-13: interrupção, erro explícito e repetição sem duplicados |
| NFR-04: consulta sem IA | B | A/C | AC-14: navegação/revisão disponíveis; ações de IA com erro claro |
| NFR-05: rastreabilidade da análise | A | B/C | AC-15: fonte, revisão, momento e configuração/modelo/prompt |
| NFR-06: configuração externa | C | A/B | AC-16: duas configurações suportadas |
| NFR-07: arranque documentado | C | A/B | AC-17: reprodução por outro membro |
| C-01: fonte pequena predefinida | A | C | AC-18: repositório/ramo e snapshot identificados |
| C-02: fontes apenas de leitura | A/C | B | AC-19: fontes preservadas e revisão limitada aos registos internos |

A revisão de código de um PR, a aceitação de uma decisão arquitetural e a aprovação de um candidato na aplicação são processos diferentes. Identificar qual deles está a ser registado.

## 11. Git, revisão e coordenação

### 11.1. Ramos e integração

- `main`: versões estáveis e promoção de versões através de operação separada.
- `develop`: integração do trabalho revisto.
- Ramos de tarefa a partir do `develop` atual. Exemplos: `feat/evidence-analysis`, `feat/review-records`, `feat/worker-runtime`.
- Cada PR deve descrever o comportamento entregue, a ligação aos requisitos, os testes reais e as limitações.
- A exceção de inicialização do PR #1 não dispensa a revisão dos PRs seguintes.
- Commits, pushes, criação de PRs, fusões e publicações seguem as autorizações previstas em [AGENTS.md](../../AGENTS.md).

Revisão cruzada proposta: A revê o trabalho de B; B revê o de C; C revê o de A. Se um PR altera um contrato partilhado, incluir também o membro afetado. Nunca atribuir uma aprovação a alguém que não a deu.

### 11.2. Coordenação leve

- No início de cada ciclo de trabalho, confirmar objetivo, dependências e pequenas entregas.
- Antes de uma alteração de contrato, acordar campos/estados e registar a decisão.
- Ao concluir um incremento, fazer uma demonstração curta a outro membro.
- Rodar a coordenação da integração: C em M1, B em M2 e A em M3, ajustando à disponibilidade.
- Manter questões abertas com responsável e próximo passo; confirmar datas com a equipa em vez de inventar compromissos.

### 11.3. Critério de tarefa pronta para começar

Uma tarefa está pronta quando tem:

- Responsável e revisor propostos.
- Objetivo ligado a um requisito ou risco documentado.
- Entradas, saídas e dependências compreendidas.
- Um caso de aceitação reproduzível.
- Uma fronteira clara para os ficheiros e contratos partilhados.

### 11.4. Critério de tarefa concluída

Uma tarefa está concluída quando:

- O comportamento acordado está implementado e acessível na versão identificada.
- Os testes relevantes foram executados e os resultados guardados.
- Fontes, configuração e proveniência são rastreáveis quando aplicável.
- A documentação do módulo e as limitações estão atualizadas.
- A revisão por outro membro foi obtida, salvo exceção explícita aplicável àquela operação.
- O incremento se integra em `develop` sem perda de trabalho de outros membros.
- Estados como “planeado”, “implementado” e “verificado” continuam separados.

## 12. Demonstração, documentação e defesa

| Material | Coordenação | Participação dos restantes |
| --- | --- | --- |
| Fontes, casos e avaliação da análise | A | B verifica apresentação/proveniência; C reproduz execução |
| Modelo de dados e revisão humana | B | A verifica evidências; C verifica tarefas e transações |
| Vistas de contexto/processamento | A, com B/C | Os três confirmam fronteiras, fluxos e responsabilidades |
| Vista de implantação e guia operacional | C | A/B reproduzem o arranque e registam resultados |
| Vista de dados, se necessária | B | A/C confirmam as relações das suas entidades |
| Registos de decisão e alternativas | Autor da decisão | Membro afetado revê; equipa confirma decisões conjuntas |
| Relatório final e demonstração | Os três | Cada um apresenta o seu contributo e explica o percurso completo |

Percurso sugerido da demonstração final:

1. Identificar aplicação, configuração e revisão da fonte.
2. Executar uma importação/análise e abrir as evidências.
3. Mostrar motivo documentado, motivo desconhecido e um caso sem candidato.
4. Editar e aprovar uma proposta, preservando o original.
5. Consultar cronologia e colocar uma pergunta com citações.
6. Introduzir uma alteração na fonte e observar a deteção/trabalho pendente.
7. Demonstrar uma falha controlada, repetição e ausência de duplicados.
8. Reiniciar componentes e consultar novamente os registos.
9. Explicar limitações e escolhas, distinguindo os resultados realmente medidos.

Os resultados destes passos só devem ser apresentados como verificados depois de executados. Usar os [registos de sessão](../memory/sessions/TEMPLATE.md) e os [registos de decisão](../decisions/TEMPLATE.md) para preservar evidências e contribuições.

## 13. Riscos de integração e resposta prevista

| Risco | Sinal observável | Resposta e responsável |
| --- | --- | --- |
| Formatos incompatíveis entre módulos | B não consegue guardar a saída de A ou C não consegue invocar a análise | Confirmar contrato em M0; revisão conjunta A/B/C |
| Motivo inventado pela IA | Texto do motivo sem fonte que o suporte | A assinala como desconhecido e melhora validação/avaliação; B mantém revisão humana |
| Perda de revisão aprovada | Nova importação substitui edições ou aprovação anterior | B/C corrigem identidade, restrições e operação de gravação |
| Tarefas duplicadas ou presas | Mesmo lote repetido ou estado Running após reinício | C trata chaves, recuperação e repetição; B garante persistência consistente |
| Resposta historicamente correta mas desatualizada | Novas revisões detetadas/importadas ainda não analisadas/revistas | C/B mantêm cobertura; A/B apresentam avisos explícitos |
| Integração tardia | Módulos funcionam isolados, mas o ciclo completo não | Entregas pequenas e demonstrações desde M1, com coordenação rotativa |
| Sobrecarga num membro | Filas de revisão, esquema ou integração bloqueiam os restantes | Reatribuir subtarefas e registar novo responsável; manter contratos centrais coerentes |
| Fontes contaminadas por saídas do sistema | Uma resposta cita um resumo gerado como se fosse prova histórica original | Seleção explícita de entradas e distinção de proveniência, coordenada por A/B |

## 14. Primeiras ações da equipa

### Trabalho conjunto

- [ ] Atribuir os papéis A/B/C a nomes confirmados.
- [ ] Confirmar disponibilidade e prazos reais.
- [ ] Rever o âmbito, as três vistas e o estado Proposed do ADR-0001.
- [ ] Escolher o repositório/ramo de demonstração e os três tipos de caso.
- [ ] Acordar contratos e invariantes de evidência, candidato, revisão, análise e tarefa.
- [ ] Avaliar as tecnologias mínimas segundo os critérios do pacote de engenharia.
- [ ] Definir o incremento que vai demonstrar M1 e os responsáveis pela sua revisão.

### Primeiro incremento de A

- [ ] Inspecionar o extrator e executar uma aquisição controlada.
- [ ] Registar lacunas de documentos/exportações e comportamento de agrupamento.
- [ ] Produzir exemplos estruturados de evidências e candidatos para B/C, identificando os sintéticos.

### Primeiro incremento de B

- [ ] Especificar o esquema lógico com A/C e a operação de gravação atómica.
- [ ] Preparar persistência e lista/detalhe de candidatos com exemplos acordados.
- [ ] Definir o percurso de edição/aprovação/rejeição e a preservação do original.

### Primeiro incremento de C

- [ ] Definir configuração e os pontos de entrada.
- [ ] Preparar tarefas persistentes e execução serial com analisador simulado identificado.
- [ ] Ligar estados/erros às operações que B vai apresentar e preparar o arranque reproduzível.

## 15. Fontes e decisões ainda necessárias

Este plano utiliza os seguintes registos existentes:

- [Pacote de engenharia](../PL2_Engineering_Package_v2.1.xlsx): requisitos, responsabilidades, vistas e critérios.
- [Vistas de arquitetura](../architecture/ARCHITECTURE.md): organização proposta dos componentes.
- [Plano de aceitação](../validation/ACCEPTANCE.md): AC-01 a AC-19.
- [Guia operacional](../runbooks/LOCAL_RUN.md): capacidades atuais e validação por completar.
- [Regras de colaboração](../../AGENTS.md) e [memória](../MEMORY_RULES.md).
- Histórico Git local em `a8b4d58` e [PR #1](https://github.com/BrunoSuDu/Project-Decision-Traceability-and-Evolution-System/pull/1).

Continuam por confirmar os nomes, a disponibilidade, os prazos, a fonte de demonstração, os produtos tecnológicos, os contratos finais, o mecanismo de identificação dos revisores e a aceitação das decisões arquiteturais. Esta lista não impede começar M0; define o que a equipa deve resolver em conjunto.
