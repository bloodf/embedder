<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/embedder-hero-dark-pt-BR.png">
    <img alt="Embedder: bolsos para ímãs e NFC, com a pausa na camada certa" src="assets/readme/embedder-hero-light-pt-BR.png" width="100%">
  </picture>
</p>

<h1 align="center">🧲 Embedder</h1>
<p align="center"><b>Bolsos para ímãs e NFC, com a pausa na camada certa.</b><br><sub>Um plugin para o OrcaSlicer · by bloodf</sub></p>

<p align="center">
  <a href="https://cloud.orcaslicer.com/p/58222d4f9e52"><img alt="Instalar pelo Orca Cloud" src="https://img.shields.io/badge/Orca_Cloud-Instalar-00675b?style=for-the-badge"></a>
  <a href="https://github.com/bloodf/embedder/releases/latest"><img alt="Última versão" src="https://img.shields.io/github/v/release/bloodf/embedder?style=for-the-badge&color=00675b"></a>
  <img alt="OrcaSlicer 2.5+" src="https://img.shields.io/badge/OrcaSlicer-2.5%2B-555?style=for-the-badge">
  <a href="LICENSE"><img alt="Licença" src="https://img.shields.io/github/license/bloodf/embedder?style=for-the-badge&color=555"></a>
</p>

<p align="center">
  <a href="#-instalação">Instalação</a> · <a href="#-recursos">Recursos</a> · <a href="#-como-usar">Como usar</a> · <a href="#-perguntas-frequentes">Perguntas frequentes</a> · <a href="README.md">English</a>
</p>

## ✨ O que faz

O Embedder coloca ímãs e etiquetas NFC dentro das suas peças impressas em 3D. Você escolhe o tamanho do inserto e clica na face da peça onde ele vai, e o Embedder abre um bolso com a folga certa. Quando o bolso fica selado dentro da peça, ele também adiciona uma pausa na camada em que a cavidade está para fechar, e você coloca o inserto antes de a impressora cobri-lo. Ele trabalha numa cópia do projeto, e o original nunca é alterado.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/embedder-screen-pockets-dark-pt-BR.png">
    <img alt="A aba Embedder: o formulário do novo bolso à esquerda, um ímã de geladeira na visualização 3D com dois bolsos para ímãs e, à direita, a lista de bolsos, os insertos para deixar à mão e a altura em que a impressão vai pausar" src="assets/readme/embedder-screen-pockets-light-pt-BR.png" width="100%">
  </picture>
</p>

## 📦 Instalação

Primeiro encontre a janela **Plugins** do OrcaSlicer:

- **Windows e Linux:** clique na pequena seta ▾ à direita de **File**, no canto superior esquerdo da janela do OrcaSlicer, e depois em **Plugins**. (Aqui **Plugins** não fica dentro de **File**.)
- **macOS:** clique em **File** na barra de menus no topo da tela e depois em **Plugins**.

Pelo Orca Cloud: assine o [Embedder no Orca Cloud](https://cloud.orcaslicer.com/p/58222d4f9e52), abra **Plugins**, clique em **Refresh** e marque **Activate**.

A partir de um arquivo (os menus do OrcaSlicer aparecem aqui com os nomes em inglês):

1. Baixe `embedder_any.whl` da [última versão](https://github.com/bloodf/embedder/releases/latest).
2. Abra **Plugins** como acima, clique na pequena seta na ponta esquerda do botão **Install plugin**, escolha **Install local plugin**, clique nele e escolha o arquivo.
3. Marque **Activate** e permita a thread em segundo plano quando o OrcaSlicer pedir. Na primeira vez que você clicar em **Abrir no OrcaSlicer**, o OrcaSlicer pergunta mais uma vez se o Embedder pode iniciar um programa: é o botão abrindo a cópia. Responder não tudo bem; aí abra o arquivo por **Arquivo > Abrir projeto**.
4. Abra a aba **Embedder**, ao lado de Prepare, Preview e Device.

O Embedder é um projeto independente, que não é feito nem mantido pela equipe do OrcaSlicer. Os créditos do código e das fontes em que ele se apoia estão no [NOTICE.md](NOTICE.md).

| Requisito | Detalhe |
|---|---|
| OrcaSlicer | 2.5.0 ou mais novo |
| Perfil da impressora | Um G-code de pausa (`machine_pause_gcode`) para bolsos embutidos. A maioria dos perfis tem. Bolsos abertos não precisam. |
| Pacotes Python | Nenhum |
| Rede | Nenhuma |

## 🧰 Recursos

<table>
  <tr>
    <td width="50%" valign="top">
      <img alt="Posicione cavidades no lugar certo: a aba Embedder com um bolso de ímã adicionado e um segundo posicionado na face de cima de um ímã de geladeira" src="assets/orca-cloud/embedder-feature-01-placement-pt-BR.png" width="100%">
      <p><b>Clique onde ele vai</b><br>Gire a peça na visualização 3D e clique numa face. O bolso aparece ali antes de qualquer coisa ser gravada.</p>
    </td>
    <td width="50%" valign="top">
      <img alt="Encaixe ímãs nas suas peças: a lista de insertos aberta nos tamanhos de ímã em disco, com um bolso hexagonal para um ímã de 10 x 3 mm na visualização 3D" src="assets/orca-cloud/embedder-feature-02-magnets-pt-BR.png" width="100%">
      <p><b>Tamanhos de ímã prontos</b><br>15 ímãs em disco, de 3x1 a 20x3 mm, e 4 ímãs em bloco, com folga que você ajusta para a sua impressora.</p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img alt="Abra espaço para etiquetas NFC: um crachá redondo com um bolso hexagonal para um adesivo NFC de 25 mm sob uma cobertura de 0,6 mm" src="assets/orca-cloud/embedder-feature-03-nfc-pt-BR.png" width="100%">
      <p><b>Etiquetas NFC também</b><br>7 adesivos redondos de 10 a 38 mm, 2 moedas e um cartão, sob uma cobertura de 0,6 mm por padrão.</p>
    </td>
    <td width="50%" valign="top">
      <img alt="Pause na camada certa: a lista com dois bolsos de ímã, os insertos para deixar à mão na impressora e a pausa em Z 7,20 mm" src="assets/orca-cloud/embedder-feature-04-pause-pt-BR.png" width="100%">
      <p><b>Pausa na camada certa</b><br>A pausa por camada do próprio OrcaSlicer, na primeira camada acima da cavidade. Ela aparece no controle de camadas.</p>
    </td>
  </tr>
</table>

| | Recurso | O que você ganha |
|---|---|---|
| | Bolsos embutidos | A impressão sela uma cavidade sob uma cobertura numa face plana ou atrás de uma parede vertical. Por padrão, a cobertura é de 1,0 mm para ímãs e 0,6 mm para NFC. Confira a pausa na primeira camada acima da cavidade. |
| | Bolsos abertos | Um bolso aberto em qualquer face, inclusive as inclinadas, para encaixar o inserto depois de imprimir. Sem pausa. |
| | Formatos com respiro | Um disco fica num hexágono, e um bloco numa caixa com um respiro redondo de 1 mm em cada canto. O ar e a cola que sobra saem, e o inserto desce até o fundo. |
| | Escolha o formato | Círculo, hexágono, quadrado ou retângulo, cada um o menor que segura o inserto. A escolha fica guardada para a predefinição. |
| | Fendas em faces laterais | Atrás de uma parede vertical, o inserto fica de pé numa fenda vertical e entra por cima. |
| | Ímãs de geladeira na base | Escolha o ímã, a polaridade e o tipo de bolso. **Auto**, **1**, **2** ou **4** posiciona os bolsos na base com espaço para cantos, respiros e paredes. **Todos os objetos** tenta posicioná-los uma vez por objeto e informa quais foram ignorados. Confira a quantidade antes de aplicar. |
| | Marca de polaridade | Marque um bolso de ímã como "N para cima" ou "S para cima". A marca aparece na lista de bolsos e no cartão de resultado depois de Aplicar, para você colocar cada ímã do lado certo. O OrcaSlicer e a impressora não a mostram na pausa: tenha a lista à mão. |
| | Centralizar na face | Leva o bolso ao meio da face plana clicada, que é o que uma tampa, uma base ou um azulejo pedem. |
| | Seus tamanhos | Qualquer disco, bloco ou porca, salvo com um nome e mantido entre as sessões. Uma porca de formato Disco é uma porca sextavada, medida entre faces; os outros formatos de bolso deixam folga para os cantos. |
| | Insertos para deixar à mão | A lista conta cada cópia impressa, inclusive os insertos que você manteve e os bolsos abertos. Confira cada pausa separadamente. |
| | Pausas compartilhadas | Bolsos que terminam na mesma altura dividem uma pausa. |
| | Avisos ao posicionar | Cobertura fina, bolso que sai da peça, etiqueta NFC a menos de 10 mm de um ímã ou um G-code seu já na camada da pausa. |
| | Cópia segura | **Aplicar** grava um novo projeto. Clique em **Abrir no OrcaSlicer** para abrir essa cópia. O projeto original permanece intacto. |
| | Remover ou reaplicar | Os bolsos e as pausas do Embedder são marcados. Carregue o projeto de novo e eles aparecem na lista, prontos para remover. |
| | Pasta em ordem | O Embedder verifica as cópias antigas antes de apagá-las. Os arquivos que ele não consegue verificar ficam na pasta do plugin para revisão manual. |

Tamanhos prontos, em mm:

| Inserto | Tamanhos |
|---|---|
| Ímãs em disco, diâmetro x espessura | 3x1, 4x2, 5x1, 5x2, 5x3, 6x2, 6x3, 8x2, 8x3, 10x2, 10x3, 10x5, 12x3, 15x3, 20x3 |
| Ímãs em bloco, comprimento x largura x espessura | 10x5x2, 10x5x3, 20x10x2, 20x10x5 |
| Adesivos NFC redondos, diâmetro (0,4 mm de profundidade) | 10, 13, 20, 22, 25, 30, 38 |
| Moedas NFC | 25x1, 30x2 |
| Cartão NFC | 85,6 x 54 x 0,9 |
| Porcas sextavadas, entre faces x espessura (bolso hexagonal) | M3 5,5x2,4, M4 7x3,2, M5 8x4, M6 10x5 |
| Porcas quadradas, lado x espessura | M3 5,5x2,4, M4 7x3,2, M5 8x4 |

As regras completas dos formatos de bolso, da pausa, dos avisos e dos limites estão em [docs/pockets.md](docs/pockets.md) (em inglês).

<a id="-como-usar"></a>
## 🛠️ Como usar

1. Abra o projeto no OrcaSlicer e escolha a mesa com a peça.
2. Abra a aba **Embedder** e clique em **Carregar projeto**.
3. Em **Inserto**, escolha um tamanho da lista, ou escolha **Tamanho personalizado…** no fim dela e informe o seu. Em **Tipo de bolso**, escolha **Embutido** ou **Aberto**.
4. Clique numa face ou pressione Enter na visualização 3D para usar o teclado. Escolha a peça e a face. Use **Deslocamentos** para indicar a posição a partir do centro da peça. **Dimensões** mostra a posição e as medidas do encaixe.
5. Clique em **Adicionar bolso**. Adicione outros do mesmo jeito.
6. Clique em **Aplicar** para salvar uma nova cópia e depois em **Abrir no OrcaSlicer**. Se a abertura falhar ou você negar a permissão, use **Arquivo > Abrir projeto** com o caminho indicado no resultado. Use **Arquivo > Salvar projeto como** para guardar a cópia fora da pasta do plugin.
7. Confira se a nova cópia está aberta. Fatie e verifique cada pausa prevista no controle de camadas. Se faltar alguma, resolva isso antes de imprimir.
8. Comece a impressão. Quando ela pausar, coloque o inserto e retome.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/embedder-screen-applied-dark-pt-BR.png">
    <img alt="Depois de Aplicar: Nova cópia gravada, 2 bolsos adicionados, uma pausa em Z 7,20 mm, o caminho da cópia na pasta do plugin e o botão Abrir no OrcaSlicer" src="assets/readme/embedder-screen-applied-light-pt-BR.png" width="720">
  </picture>
</p>

Para editar um bolso, selecione a linha em **Bolsos a adicionar**. Arraste o bolso, use **Mover para cá** em **Posicionar sem a visualização 3D** ou, com o foco na visualização 3D, use as setas para movê-lo 0,5 mm por vez (5 mm com Shift). R gira o bolso 15°. A fenda embutida na lateral acompanha a parede e não permite rotação. Delete remove o bolso selecionado. Para mover um bolso já salvo, marque-o para remoção e posicione-o de novo.

Cada carregamento gera no máximo uma cópia. Se o prazo de resposta se esgotar, repita o mesmo pedido para recuperar o resultado. Se o tamanho ou a folga mudou em outra janela, confira a prévia atualizada e clique em **Aplicar** de novo. Para fazer outras alterações, abra a nova cópia e clique em **Carregar projeto**.

## 🔒 Privacidade e segurança

| | O quê e onde |
|---|---|
| Lê | A cópia da mesa atual que o OrcaSlicer exporta para a pasta do plugin e seis valores do perfil ativo: altura de camada, altura da primeira camada, G-code de pausa, sequência de impressão, camadas de raft e área de impressão. |
| Grava | Novas cópias `.3mf` e o `settings.json`, os dois na própria pasta do plugin. Nunca o projeto que você abriu. |
| Envia | Nada. O Embedder não usa a rede e não tem serviço em nuvem nem telemetria. |
| Impressora | Nenhum comando. A pausa é a pausa por camada do próprio OrcaSlicer, que executa o G-code de pausa do seu perfil. O Embedder nunca escolhe M600 nem outro comando por conta própria. |

Uma cópia aplicada contém o projeto inteiro, então cuide dela como do original. Um ímã pode pular para um bico de aço ou para o cabeçote: coloque-o com o lado certo para cima e olhe antes de retomar. Mais em [SECURITY.md](SECURITY.md) (em inglês).

## ❓ Perguntas frequentes

<details>
<summary>Onde está o projeto que salvei com Aplicar?</summary>

Os plugins do OrcaSlicer 2.5 trabalham numa cópia exportada da mesa atual. **Aplicar** salva os bolsos e as pausas num novo arquivo na pasta do plugin. Clique em **Abrir no OrcaSlicer**. Se a abertura falhar, o resultado mostra o caminho para usar em **Arquivo > Abrir projeto**. Confira o nome do arquivo antes de fatiar.
</details>

<details>
<summary>Embutido está desativado na minha mesa. Por quê?</summary>

O Embedder mostra o motivo. Bolsos embutidos são bloqueados quando a sequência de impressão é "Por objeto" (o OrcaSlicer ignora pausas por camada nesse caso), quando o perfil da impressora não tem G-code de pausa, quando o objeto é impresso sobre um raft (camadas de raft 0 no próprio objeto anulam o raft do projeto), quando o objeto tem altura de camada variável ou por faixa, quando há cópias do objeto em outra mesa, ou quando a face está inclinada. Eles também são recusados quando o bolso passaria abaixo da mesa, ficaria sem camada impressa embaixo, ou quando a pausa viria antes da segunda camada. Bolsos abertos continuam funcionando.
</details>

<details>
<summary>A impressão não pausou.</summary>

Confira se a sequência de impressão é “Por camada” e se o perfil da impressora tem um G-code de pausa. Se mudou a altura de camada, carregue o novo projeto de novo. Quando as pausas mudarem, **Atualizar pausas** salva uma cópia atualizada. Abra essa cópia e confira o controle de camadas. O Embedder preserva os comandos de camada existentes e avisa quando um deles ocupa o lugar de uma pausa.
</details>

<details>
<summary>Por que o bolso é um hexágono?</summary>

O hexágono tem, entre os lados planos, a mesma largura que um bolso redondo teria. Os seis lados seguram o disco, e os seis cantos ficam abertos para o ar e a cola que sobra. Um bloco ganha uma caixa com um respiro redondo de 1 mm em cada canto pelo mesmo motivo. A aba mostra os dois tamanhos: o do encaixe e a largura do bolso com os cantos ou os respiros. Um bolso adicionado por uma versão anterior à 0.3.0 mantém o formato até você removê-lo e adicioná-lo de novo. Prefere um furo redondo, um quadrado ou um retângulo? Escolha em **Formato do bolso**.
</details>

<details>
<summary>Posso mudar os bolsos depois de Aplicar?</summary>

Pode, na nova cópia. Abra-a, clique em **Carregar projeto** de novo, e o Embedder lista os bolsos e as pausas que ele criou (os nomes começam com "Embedder"). Marque os que quer remover e adicione outros. Bolsos e pausas feitos à mão não são tocados.
</details>

<details>
<summary>Meu objeto tem várias cópias. Cada uma ganha um bolso?</summary>

Sim. Uma peça negativa corta todas as cópias daquele objeto. A lista de insertos conta as instâncias imprimíveis na mesa. As cópias precisam ter a mesma escala e orientação, salvo uma rotação em Z e um deslocamento.
</details>

<details>
<summary>Aplicar parou com "object not found where expected".</summary>

Era um erro com projetos salvos pelo OrcaSlicer 2.5.1, corrigido no Embedder 0.2.1. Atualize o plugin.
</details>

<details>
<summary>O Embedder diz que meu projeto não tem lista de peças.</summary>

Objetos cortados com conectores, objetos de malha pura sem lista de peças e arquivos 3MF feitos à mão sem a lista de peças do OrcaSlicer (`model_settings.config`) não são aceitos. O Embedder avisa quando você clica, antes de gravar qualquer coisa. Salvar o projeto pelo OrcaSlicer uma vez adiciona a lista.
</details>

<details>
<summary>Para onde vão as cópias? Elas se acumulam?</summary>

O Embedder mantém a cópia mais nova de cada projeto, as cópias em uso e os arquivos cuja data de gravação ou conteúdo original não consegue verificar. Isso inclui cópias de versões anteriores sem soma de verificação. Após aplicar, ele apaga as cópias elegíveis com mais de 30 dias ou além das dez elegíveis mais recentes. Em **Configurações > Cópias antigas do projeto**, confira separadamente os nomes dos arquivos preservados para revisão. **Apagar cópias antigas** só remove as cópias que você confirmou e que continuam inalteradas e fora de uso. Use **Arquivo > Salvar projeto como** para guardar sua própria cópia.
</details>

<details>
<summary>O OrcaSlicer pergunta se o Embedder pode iniciar um programa.</summary>

É o **Abrir no OrcaSlicer**: ele pede ao sistema para abrir a nova cópia no OrcaSlicer. O OrcaSlicer pergunta uma vez e lembra um Sim. Se você disser Não, o Embedder avisa e mostra onde a cópia está; abra-a por **Arquivo > Abrir projeto**.
</details>

<details>
<summary>No Linux, Abrir no OrcaSlicer abre uma segunda janela.</summary>

No Linux o botão inicia o executável do OrcaSlicer (ou o AppImage) com o arquivo, o que pode abrir uma segunda janela em vez de usar a que já está aberta. Feche a janela antiga, ou abra o arquivo por **Arquivo > Abrir projeto**.
</details>

<details>
<summary>Minha etiqueta NFC não é lida.</summary>

Um ímã perto da etiqueta pode impedir a leitura. O Embedder avisa quando um bolso de NFC fica a menos de 10 mm de um bolso de ímã. Uma cobertura com menos de duas camadas também gera aviso, porque o inserto pode aparecer.
</details>

## 🌍 Idiomas

Inglês, português do Brasil, espanhol, alemão, chinês simplificado, polonês e russo. O Embedder segue o idioma do OrcaSlicer, ou o que você escolher em **Configurações > Geral**.

## 🧩 Mais plugins do bloodf

| | Plugin | O que faz | |
|:-:|---|---|---|
| <img src="https://raw.githubusercontent.com/bloodf/orca_organizer/main/assets/orca-cloud/orca_organizer-tile.png" alt="Ícone do Organizer" width="40"> | 🧩 [Organizer](https://github.com/bloodf/orca_organizer) | Organize as peças pelo contorno real e encha a mesa com mais cópias. | [Instalar](https://cloud.orcaslicer.com/p/5bf381fd42d4) |
| <img src="assets/orca-cloud/embedder-tile.png" alt="Ícone do Embedder" width="40"> | 🧲 **Embedder** · você está aqui | Bolsos para ímãs e NFC, com a pausa na camada certa. | |
| <img src="https://raw.githubusercontent.com/bloodf/orca_print_calculator/main/assets/orca-cloud/orca_print_calculator-tile.png" alt="Ícone do Print Calculator" width="40"> | 💰 [Print Calculator](https://github.com/bloodf/orca_print_calculator) | Preço de cada mesa: filamento, energia, mão de obra, taxas e margem. | [Instalar](https://cloud.orcaslicer.com/p/521c07cf6de2) |
| <img src="https://raw.githubusercontent.com/bloodf/spooler/main/assets/orca-cloud/spooler-tile.png" alt="Ícone do Spooler" width="40"> | 🧵 [Spooler](https://github.com/bloodf/spooler) | Seu estoque do Spoolman dentro do OrcaSlicer, com o que resta em cada bobina. | [Instalar](https://cloud.orcaslicer.com/p/50c35dcbd6f3) |
| <img src="https://raw.githubusercontent.com/bloodf/kobracontrol/main/assets/orca-cloud/kobracontrol-tile.png" alt="Ícone do Kobra Control" width="40"> | 🟣 [Kobra Control](https://github.com/bloodf/kobracontrol) | Controle a Anycubic Kobra X pelo OrcaSlicer na sua rede. | [Instalar](https://cloud.orcaslicer.com/p/59c786285255) |
| <img src="https://raw.githubusercontent.com/bloodf/u1control/main/assets/orca-cloud/u1control-tile.png" alt="Ícone do U1 Control" width="40"> | 🔵 [U1 Control](https://github.com/bloodf/u1control) | Controle a Snapmaker U1 pelo OrcaSlicer: cabeças, câmera, arquivos. | [Instalar](https://cloud.orcaslicer.com/p/55b8c347d443) |
| <img src="https://raw.githubusercontent.com/bloodf/flashforgecontrol/main/assets/orca-cloud/flashforgecontrol-tile.png" alt="Ícone do Flashforge Control" width="40"> | 🟠 [Flashforge Control](https://github.com/bloodf/flashforgecontrol) | Acompanhe impressões, temperaturas e filamentos de uma Flashforge pela rede local. | [Código](https://github.com/bloodf/flashforgecontrol/tree/main) |
| <img src="https://raw.githubusercontent.com/bloodf/crealitycontrol/main/assets/orca-cloud/crealitycontrol-tile.png" alt="Ícone do Creality Control" width="40"> | 🟢 [Creality Control](https://github.com/bloodf/crealitycontrol) | Acompanhe impressões na Creality e confira o CFS em firmwares compatíveis. | [Código](https://github.com/bloodf/crealitycontrol/tree/main) |

Cada plugin funciona sozinho. Flashforge Control e Creality Control estão disponíveis como código-fonte.

## 🤝 Contribuir

Relatos de problemas, projetos que não carregam e pull requests são bem-vindos: comece pelo [CONTRIBUTING.md](CONTRIBUTING.md) e abra uma [issue](https://github.com/bloodf/embedder/issues). O material para desenvolvedores está em [docs/](docs), em inglês: [bolsos, pausas e limites](docs/pockets.md), [arquitetura](docs/architecture.md), [notas sobre o 3MF](docs/3mf.md), [como publicar](docs/release.md) e a [descrição do Orca Cloud](docs/orca-cloud-description.md). Veja também o [changelog](CHANGELOG.md), o [código de conduta](CODE_OF_CONDUCT.md) e o [SECURITY.md](SECURITY.md).

## 📄 Licença

GPL-3.0-only. Veja o [LICENSE](LICENSE).

Ao redistribuir código, preserve os avisos exigidos pela licença. Identifique e date as alterações e forneça o código-fonte correspondente quando exigido. Isso também vale para adaptações com IA. Se a ideia inspirou um trabalho independente, agradeço o crédito “Inspirado no [Embedder](https://github.com/bloodf/embedder), de bloodf”. O crédito por inspiração é voluntário. Veja [AGENTS.md](AGENTS.md).

<p align="center"><sub>by bloodf</sub></p>
