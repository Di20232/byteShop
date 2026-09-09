// Ajudas simples de tela. Nada aqui e essencial: o sistema funciona sem JS.
document.addEventListener('DOMContentLoaded', function () {
  // Filtro de produto por digitacao (listas longas no celular).
  document.querySelectorAll('[data-filtro-alvo]').forEach(function (campo) {
    campo.addEventListener('input', function () {
      var termo = campo.value.toLowerCase().trim();
      document.querySelectorAll(campo.dataset.filtroAlvo).forEach(function (item) {
        var texto = (item.dataset.nome || item.textContent).toLowerCase();
        item.classList.toggle('d-none', termo !== '' && texto.indexOf(termo) === -1);
      });
    });
  });

  // Botoes +/- para nao precisar digitar no teclado do celular.
  document.querySelectorAll('[data-passo]').forEach(function (botao) {
    botao.addEventListener('click', function () {
      var campo = document.getElementById(botao.dataset.alvo);
      if (!campo) return;
      var atual = parseFloat((campo.value || '0').replace(',', '.')) || 0;
      var novo = atual + parseFloat(botao.dataset.passo);
      campo.value = novo > 0 ? String(Math.round(novo * 1000) / 1000) : '0';
    });
  });

  // Data de validade so faz sentido para produto que estraga.
  var selecaoProduto = document.getElementById('produto_id');
  var blocoValidade = document.getElementById('bloco-validade');
  if (selecaoProduto && blocoValidade) {
    var atualizar = function () {
      var opcao = selecaoProduto.options[selecaoProduto.selectedIndex];
      var perecivel = opcao && opcao.dataset.perecivel === '1';
      blocoValidade.classList.toggle('d-none', !perecivel);
      var campo = document.getElementById('data_validade');
      if (campo) campo.required = !!perecivel;
    };
    selecaoProduto.addEventListener('change', atualizar);
    atualizar();
  }

  // Evita lancamento duplicado em conexao ruim.
  document.querySelectorAll('form[data-envio-unico]').forEach(function (form) {
    form.addEventListener('submit', function () {
      var botao = form.querySelector('button[type="submit"]');
      if (botao) { botao.disabled = true; botao.textContent = 'Salvando...'; }
    });
  });
});
