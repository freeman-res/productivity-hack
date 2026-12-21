// Переход из уже собранного интерфейса. После пересборки его заменит Header.tsx.
function connect() {
  const tabs = document.querySelector(".top-header .tabs");
  if (!tabs) return false;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "tab";
  button.textContent = "Калькуляторы";
  button.onclick = () => location.assign("/calculators/" + location.search);
  tabs.append(button);
  return true;
}
if (!connect()) {
  const observer = new MutationObserver(() => { if (connect()) observer.disconnect(); });
  observer.observe(document.getElementById("root"), {childList:true, subtree:true});
  setTimeout(() => observer.disconnect(), 5000);
}
