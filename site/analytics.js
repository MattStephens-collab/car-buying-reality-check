// Car-Buying Reality Check: privacy-friendly visit counts with GoatCounter.
// No cookies and no personal data, so no cookie banner is needed.
// Turned on by the <meta name="cbrc-analytics" content="goatcounter:CODE"> tag; remove it to switch off.
// app.js calls track("event", "detail") at a few key moments (car opened, search, compare,
// sort). Add ?debug to the URL to see those calls in the browser console.
(function () {
  const setting = document.querySelector('meta[name="cbrc-analytics"]')?.content.trim() || "";
  const [kind, code] = setting.split(":");
  const debug = /[?&]debug\b/.test(location.search);
  const queue = [];
  const on = kind === "goatcounter" && /^[a-z0-9-]+$/i.test(code || "");

  if (on) {
    const s = document.createElement("script");
    s.async = true;
    s.src = "https://gc.zgo.at/count.js";
    s.dataset.goatcounter = `https://${code}.goatcounter.com/count`;
    document.head.append(s);
  }

  // Send anything that happened before GoatCounter's script finished loading.
  function flush() {
    while (queue.length && window.goatcounter?.count) {
      const [name, detail] = queue.shift();
      window.goatcounter.count({ path: "event/" + name, title: detail || "", event: true });
    }
    if (queue.length) setTimeout(flush, 1000);
  }

  window.track = function (name, detail) {
    if (debug) console.log("[track]", name, detail || "");
    if (!on) return;
    queue.push([name, detail]);
    flush();
  };
})();
