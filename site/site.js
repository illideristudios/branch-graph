var tabs = document.querySelectorAll(".tabs [role=tab]");
var panels = document.querySelectorAll(".example");
var shown = { shop: true };

function syncNavHeight() {
  var nav = document.querySelector("nav");
  if (nav) document.documentElement.style.setProperty("--nav-h", nav.offsetHeight + "px");
}

function show(id) {
  tabs.forEach(function (t) {
    t.setAttribute("aria-selected", t.dataset.example === id ? "true" : "false");
  });
  panels.forEach(function (panel) {
    panel.hidden = panel.dataset.example !== id;
  });
  if (!shown[id]) {
    var frame = document.querySelector('.example[data-example="' + id + '"] iframe');
    if (frame) frame.src = frame.getAttribute("src");
    shown[id] = true;
  }
}

tabs.forEach(function (tab, index) {
  tab.addEventListener("click", function () {
    show(tab.dataset.example);
    history.replaceState(null, "", "#" + tab.dataset.example);
  });
  tab.addEventListener("keydown", function (event) {
    var next = index;
    if (event.key === "ArrowRight" || event.key === "ArrowDown") next = (index + 1) % tabs.length;
    else if (event.key === "ArrowLeft" || event.key === "ArrowUp") next = (index - 1 + tabs.length) % tabs.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = tabs.length - 1;
    else return;
    event.preventDefault();
    tabs[next].focus();
    show(tabs[next].dataset.example);
    history.replaceState(null, "", "#" + tabs[next].dataset.example);
  });
});

syncNavHeight();
window.addEventListener("resize", syncNavHeight);

var start = location.hash.slice(1);
if (Array.from(tabs).some(function (t) { return t.dataset.example === start; })) {
  show(start);
  document.getElementById("examples").scrollIntoView();
}
