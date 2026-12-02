async function loadProducts(ids) {
  const results = document.getElementById('results');
  for (const id of ids) {
    const response = await fetch('/products?id=' + id);
    const product = await response.json();
    results.innerHTML += '<p>' + product.name + '</p>';
  }
}

setInterval(() => fetch('/cart'), 1000);
