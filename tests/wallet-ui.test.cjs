const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const vm = require('node:vm');
const program = readFileSync(join(__dirname, '../index.html'), 'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];

function item() {
  return {
    value: '', textContent: '', disabled: false, children: [],
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    addEventListener(type, listener) { this[type] = listener; },
  };
}

function openWallet(fetch) {
  const ids = ['balanceDisplay', 'histList', 'reqMins', 'reqReason', 'requestButton', 'requestStatus', 'requestForm'];
  const elements = Object.fromEntries(ids.map(id => [id, item()]));
  const window = {};
  vm.runInNewContext(program, { document: { getElementById: id => elements[id], createElement: item }, window, fetch });
  return {
    elements,
    load: window.onload,
    submit: () => elements.requestForm.submit({ preventDefault() {} }),
  };
}

test('le journal garde la justification et distingue les crédits et les dépenses', async () => {
  const wallet = { balance_minutes: 45, history: [{ reason: 'Notes <cours>', amount: 20 }, { reason: 'Pause', amount: -10 }] };
  const { elements, load } = openWallet(async () => ({ ok: true, json: async () => wallet }));
  await load();
  assert.equal(elements.balanceDisplay.textContent, '45 min');
  assert.equal(elements.histList.children[0].children[0].children[0].textContent, 'Notes <cours>');
  assert.equal(elements.histList.children[0].children[1].textContent, '+20 min');
  assert.equal(elements.histList.children[1].children[1].textContent, '-10 min');
});

test('une durée hors limites ne déclenche aucune demande', async () => {
  const { elements, submit } = openWallet(async () => assert.fail('Requête inattendue'));
  elements.reqMins.value = '61';
  elements.reqReason.value = 'Justification admissible';
  await submit();
  assert.match(elements.requestStatus.textContent, /5 et 60 minutes/);
});

test('une demande acceptée actualise le solde avec la réponse et réactive le bouton', async () => {
  const { elements, submit } = openWallet(async (url, request) => {
    assert.equal(url, '/api/request_time');
    assert.deepEqual(JSON.parse(request.body), { minutes: 20, reason: 'Préparer un dossier' });
    return { ok: true, json: async () => ({ wallet: { balance_minutes: 65, history: [] } }) };
  });
  elements.reqMins.value = '20';
  elements.reqReason.value = ' Préparer un dossier ';
  await submit();
  assert.equal(elements.balanceDisplay.textContent, '65 min');
  assert.equal(elements.reqReason.value, '');
  assert.equal(elements.requestButton.disabled, false);
});
