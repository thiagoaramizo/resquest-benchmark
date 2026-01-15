const express = require('express');
const app = express();
const port = 3000;

async function factorial(n) {
  if (n === 0 || n === 1) return 1;
  let result = 1;
  for (let i = 2; i <= n; i++) {
    result *= i;
  }
  return result;
}

app.get('/:x', async (req, res) => {
  const x = parseInt(req.params.x);
  const result = await factorial(x);
  res.send({result});
});

app.listen(port, () => {
  console.log(`Servidor rodando em http://localhost:${port}`);
});
