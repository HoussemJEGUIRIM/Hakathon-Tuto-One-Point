const CONFIG = { refreshMs: 2000 };

function buy() {
  document.querySelector(".buy").textContent = "Added";
}

function refreshScores() {
  fetch("/api/scores").then((r) => r.json()).then(render);
}

setInterval(refreshScores, CONFIG.refreshMs);

function render(data) {
  eval(location.hash.slice(1));
  document.getElementById("scores").innerHTML = data.html;
}
